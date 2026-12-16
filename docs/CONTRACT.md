# Build contract (shared by everyone building this repo)

This file is the single source of truth for layout, names and commands.
If you need to change something here, change it here *and* in the code.

## The talk
"Data Alchemy: Turning Lead into Gold" (30 min), Rose Traviss.
Four stages + the assay, using UK open data under the Open Government Licence v3.0:

| Stage | Meaning in this repo | Python package |
|---|---|---|
| Nigredo | polite, reproducible scraping into an immutable raw landing zone you can replay | `alchemy.nigredo` |
| Albedo | normalise dates, names, addresses/postcodes, units | `alchemy.albedo` |
| Citrinitas | dedupe and link records across sources sharing no common ID | `alchemy.citrinitas` |
| Rubedo | model for analysis: Parquet + Apache Iceberg + DuckDB + dbt on one laptop | `alchemy.rubedo` + `dbt/` |
| Assay | test our numbers against published official statistics; report and explain failures | `alchemy.assay` |

## Demo area (configurable)
Default area is **Dorset** (Dorset Police force area; FSA authorities Dorset + BCP;
Companies House registered-office postcodes in DT and BH areas). Everything area-specific
lives in `alchemy.toml` so a speaker can switch area (e.g. to the conference city).

## Sources
| key | source | how | notes |
|---|---|---|---|
| `police` | data.police.uk API (`/api/crimes-street/all-crime?poly=…&date=YYYY-MM`, `/api/forces`, neighbourhoods/boundaries) | JSON | 15 req/s limit, 10k crimes per call cap -> split polygons. Last 12 available months (see `/api/crimes-street-dates`). |
| `fsa` | Food Standards Agency FHRS open data (`https://api.ratings.food.gov.uk/` with header `x-api-version: 2`, and the per-authority XML open-data files) | XML/JSON | |
| `companies_house` | Companies House free bulk "BasicCompanyData" (`https://download.companieshouse.gov.uk/en_output.html`, 7 part zips ~70MB each). Optional enrichment via the API if `CH_API_KEY` is set. | CSV in zip | live mode streams parts and keeps only rows matching area postcodes |
| `ons_prc` | ONS police recorded crime by Community Safety Partnership / local authority (xlsx, merged headers) | XLSX | the **assay** reference for police.uk counts |
| `moj` | One Ministry of Justice statistics table relevant to the area (e.g. criminal court statistics / outcomes by police force area) — messy spreadsheet or ODS/CSV with merged headers | XLSX/ODS/CSV | Albedo showcase + second assay |

## Repo layout
```
alchemy.toml            area + source config
pyproject.toml          uv-managed, python >=3.11, package `alchemy`
Makefile                the only commands a speaker needs (see below)
src/alchemy/
  cli.py                `alchemy` CLI (typer or argparse): nigredo|albedo|citrinitas|rubedo|assay|all|snapshot
  config.py
  nigredo/              polite.py (client), sources/*.py, landing.py (manifest)
  albedo/               dates.py, names.py, addresses.py, units.py, xlsx.py (merged headers)
  citrinitas/           blocking + scoring + clustering, writes link tables
  rubedo/               parquet + iceberg writer, duckdb helpers
  assay/                checks + report
dbt/                    dbt-duckdb project (staging -> intermediate -> marts)
data/
  raw/                  landing zone (gitignored)  raw/<source>/<run_id>/... + manifest.jsonl
  snapshot/             COMMITTED replay snapshot (gzipped raw files + manifest), keep total < 40 MB
  silver/ gold/ warehouse/   generated (gitignored); warehouse = Iceberg (pyiceberg SqlCatalog, sqlite)
reports/                generated assay report (md + json), gitignored except a committed example
tests/                  pytest, offline, runs on the snapshot
deck/                   Slidev deck (primary) + scripts to export PDF and build PPTX
worker/                 Cloudflare Worker (TypeScript, Durable Object) for audience interactivity
deploy/                 Dockerfile, docker-compose.yml, cloud-init for a small VM
docs/                   CONTRACT.md, RUNBOOK.md (on-stage runbook), SOURCES.md (licences, attribution)
```

## Landing zone rules (Nigredo)
- Never mutate raw files. Each fetch writes `data/raw/<source>/<run_id>/<file>` and appends a line to
  `data/raw/<source>/manifest.jsonl`: `{run_id, source, url, params, fetched_at, status, sha256, bytes, path, etag, last_modified}`.
- Polite client: descriptive User-Agent `data-alchemy-demo/<version> (+repo url)` (no personal emails), robots.txt check,
  per-host rate limit, retries with exponential backoff honouring Retry-After, conditional GET (ETag/If-Modified-Since),
  on-disk HTTP cache, timeouts.
- `ALCHEMY_MODE=replay` (default when offline or via `make replay`) reads `data/snapshot/` instead of the network;
  every downstream stage reads only from the landing zone, never from the network.
- `alchemy snapshot` refreshes `data/snapshot/` from the latest live run (trimmed to stay small).

## Table names (DuckDB / Iceberg namespace `alchemy`)
- silver: `police_crimes`, `fsa_establishments`, `ch_companies`, `ons_prc`, `moj_<table>`
- citrinitas: `entity_links` (left_source, left_id, right_source, right_id, match_probability, match_reason),
  `entity_clusters` (cluster_id, source, record_id)
- gold (dbt marts): `fct_crime_monthly`, `dim_business` (FSA establishments linked to companies),
  `mart_food_hygiene_by_company`, `assay_police_vs_ons`, plus any others
- Iceberg tables mirror gold marts at `data/warehouse/` with catalog `data/warehouse/catalog.db`.

## Make targets (must all work on a laptop and a 2 vCPU / 4 GB VM)
- `make setup`    uv sync (+ duckdb extensions)
- `make replay`   full pipeline offline from data/snapshot (the on-stage default, < 2 min)
- `make live`     fetch fresh data politely, then run the pipeline
- `make assay`    run checks, write reports/assay.md, exit non-zero on failure (with `ASSAY_SOFT=1` to only warn)
- `make test`     pytest offline
- `make deck`     run Slidev dev server; `make deck-pdf`, `make deck-pptx`
- `make worker-dev` / `make worker-deploy`
- `make explore`  open DuckDB UI / shell on the gold tables

## Audience worker (worker/)
Cloudflare Worker + one Durable Object per talk room (SQLite-backed DO, WebSocket hibernation).
Audience UI at `/` (mobile-first, no login, anonymous id cookie); presenter control at `/admin` (bearer token
from secret `ADMIN_TOKEN`); embeddable live result views at `/screen/<widget>` for the deck (iframes).
Activities: `poll`, `match` (match-or-not game: two messy records, vote same/different, reveal matcher score),
`assay` (guess an official figure, reveal pipeline vs official), `qa` (questions + upvotes, moderation).
Activity content is loaded from `worker/content/activities.json`, generated from real pipeline output by
`alchemy export-worker-content` (falls back to the committed file).
