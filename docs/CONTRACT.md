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
.python-version         3.13: pins uv's interpreter (without it a fresh machine picks the newest CPython, which pyiceberg has no wheels for)
Makefile                the only commands a speaker needs (see below)
src/alchemy/
  cli.py                `alchemy` CLI (typer or argparse): nigredo|albedo|citrinitas|rubedo|assay|explore|export-worker-content|all|snapshot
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
deploy/                 Dockerfile (+ Dockerfile.dockerignore), docker-compose.yml, cloud-init.yaml, serve.py (read-only explore endpoint), README.md (laptop notes)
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

### How downstream stages read raw data (implemented)
- `alchemy nigredo --mode replay` (or `make nigredo-replay`) decompresses `data/snapshot/<source>/<run_id>/<file>.gz`
  into `data/raw/<source>/<run_id>/<file>` (sha256-verified, idempotent) and appends the manifest lines.
  So **every stage reads `data/raw` in both modes**; replay just guarantees which run is there.
- Use the API, not globbing:
  ```python
  from alchemy import config, nigredo
  cfg = config.load()                       # cfg.mode from $ALCHEMY_MODE (default "replay")
  run = nigredo.current_run(cfg, "police")  # replay -> the snapshot's run; live -> newest complete run
  for rec, path in run.files():             # rec = manifest line; rec["kind"] says what the file is
      ...
  ```
- A run is complete when its manifest has a final `{"kind": "_run", "summary": {...}}` line.
- Manifest lines carry a `kind` (plus `rows` where meaningful). Kinds per source:
  - `police`: `dates`, `force`, `neighbourhoods`, `boundary`, `crimes_street` (JSON array per month x neighbourhood
    polygon; params `date`, `neighbourhood`, `part`), `crimes_no_location` (per month). Not deduplicated here.
  - `fsa`: `authority` (API JSON), `establishments_xml` (FHRS open-data XML per authority).
  - `companies_house`: `index` (HTML), `companies_csv` (one CSV per bulk part, header + only DT/BH rows, bytes as published).
  - `ons_prc`: `dataset_page` (HTML), `xlsx` (PFA data tables; CSP figures in sheets `Table C1`..`Table C5`, PFA in `Table P1`..).
  - `moj`: `search`, `publication` (GOV.UK API JSON), `table_file` (xlsx; the table to use is `rec["table"]`, = `Table_4`).
- `data/snapshot/SNAPSHOT.json` summarises the committed snapshot (run ids, file counts, raw/gz bytes, fetch summaries).

## CLI dispatch (implemented in `src/alchemy/cli.py`)
- `alchemy nigredo --mode live|replay [-s SOURCE ...]`, `alchemy snapshot [-s SOURCE ...]`, `alchemy all --mode ...`.
- Later stages are dispatched by convention: `alchemy <cmd> [args...]` imports a module and calls
  `run(cfg, argv: list[str]) -> int | None` (non-zero = failure; parse your own `argv`):
  `albedo` -> `alchemy.albedo`, `citrinitas` -> `alchemy.citrinitas`, `rubedo` -> `alchemy.rubedo` (also runs dbt),
  `assay` -> `alchemy.assay` (reads `ASSAY_SOFT` itself), `explore` -> `alchemy.rubedo.explore`,
  `export-worker-content` -> `alchemy.export_worker_content`. Put `run` in the package `__init__.py` (or module).
- `alchemy all` = nigredo (mode) -> albedo -> citrinitas -> rubedo -> assay -> export-worker-content, stopping at
  the first non-zero exit (so a failing assay stops `make replay` unless `ASSAY_SOFT=1`).
- Stage options: `alchemy albedo [-s SOURCE]`, `alchemy citrinitas [--threshold P]` (default `citrinitas.threshold`),
  `alchemy rubedo [--skip-dbt] [--history]` (`--history` prints Iceberg snapshots per run + time travel; also
  `make history`), `alchemy assay [--out DIR]`, `alchemy explore [--sql "..."] [--ui]`,
  `alchemy export-worker-content [--out PATH]`. `ALCHEMY_DBT_QUIET=1` makes dbt quiet.
- Makefile deck targets expect `deck/package.json` scripts `dev`, `export:pdf`, `export:pptx`;
  worker targets run `npx wrangler dev` / `npx wrangler deploy` in `worker/`.
- Police months: last 12 published months **plus** the ONS reference year (`align_from`/`align_to` in
  `alchemy.toml`, currently 2025-07..2026-06 = ONS "year ending June 2026"), so the assay can compare like with like.

## Table names (DuckDB / Iceberg namespace `alchemy`)
All silver/gold tables are Parquet files `data/<layer>/<name>.parquet`; each stage also writes `_<stage>.json` metrics.
- silver (albedo): `police_crimes_landed` (every row as landed, one per crime per polygon call), `fsa_establishments`,
  `ch_companies`, `ons_prc` (long: table_id, area_level, area_code, area_key, measure, offence_group, period, value,
  marker), `moj_table_4` (long: area_key, measure `offences|rate_per_100k`, year_label, period, value, marker)
- silver (citrinitas): `police_crimes` (deduplicated: one row per `crime_id`, + `n_landed`, `landed_in`,
  `persistent_id_rows`), `link_candidates` (every scored FSA x company pair with both records' text and `accepted`),
  `entity_links` (left_source=`fsa`, left_id=fhrsid, right_source=`companies_house`, right_id=company_number,
  match_probability, match_weight, match_reason), `entity_clusters` (cluster_id `CH-<number>`|`FSA-<fhrsid>`, source,
  record_id, cluster_size). Threshold: `citrinitas.threshold` in `alchemy.toml`. Labels for precision/recall:
  `tests/fixtures/link_labels.csv` (dev + holdout split). The labels are a score-stratified sample of
  `link_candidates`, so `_citrinitas.json` reports plain metrics (`evaluation`, with `unsure` counts and
  `precision_unsure_as_wrong`), a population-weighted estimate per probability band (`evaluation_weighted`), and
  sweeps over thresholds 0.05..0.99 (`evaluation_sweep` holdout, `evaluation_sweep_dev`).
- gold (dbt marts): `fct_crime_monthly`, `dim_business` (FSA establishments linked to companies),
  `mart_food_hygiene_by_company`, `assay_police_vs_ons`, `mart_moj_knife_by_pfa`; plus the DuckDB file
  `data/gold/alchemy.duckdb` (schemas `staging`, `intermediate`, `main`, `ref` for seeds).
- Iceberg tables mirror gold marts at `data/warehouse/` with catalog `data/warehouse/catalog.db`; each pipeline run
  adds snapshots tagged with the snapshot properties `alchemy.run` and `alchemy.threshold` (the Citrinitas link
  threshold of that build; the deck's time-travel slide picks its runs by it).
- Assay output: `reports/assay.md`, `reports/assay.json` (checks with severity `error` = fails the run, `warn` =
  flagged, `info` = shown for context; tolerances in `alchemy.toml` `[assay]`). `reports/example/` is a committed copy.
  Periods, month counts, force name, neighbourhood count and publication titles in the report are read from the landed
  data (`assay.json` `provenance`), never typed into code. `alchemy assay` exits 2 with "run `make replay` first" if
  its inputs are missing. Optional network check `make assay-coverage MONTH=YYYY-MM`
  (`python -m alchemy.assay.coverage`) writes `reports/coverage_check.json` (committed copy in `reports/example/`),
  which the report quotes under the polygon-coverage hypothesis.

## Make targets (must all work on a laptop and a 2 vCPU / 4 GB VM)
- `make setup`    uv sync (+ duckdb extensions)
- `make replay`   full pipeline offline from data/snapshot (the on-stage default, < 2 min)
- `make live`     fetch fresh data politely, then run the pipeline
- `make assay`    run checks, write reports/assay.md, exit non-zero on failure (with `ASSAY_SOFT=1` to only warn)
- `make test`     pytest offline
- `make deck`     run Slidev dev server; `make deck-pdf`, `make deck-pptx`; `make deck-figures` (deck/figures.json from
  pipeline output: slides.md uses `%{key}` tokens), `make deck-benchmark`, `make deck-build` (build + screenshots +
  overflow check), `make deck-refresh` (everything before a talk)
- `make demo-time-travel`, `make demo-assay-fail` on-stage demo helpers; `make docker-build` / `make docker-run`
- `make worker-dev` / `make worker-deploy`
- `make explore`  open DuckDB UI / shell on the gold tables (`SQL="..."` for one query, `UI=1` for the web UI)
- `make history`  Iceberg snapshots per run + time travel (`HISTORY_ARGS`, default: last 3 runs of
  `mart_food_hygiene_by_company`; `alchemy rubedo --history [--table T] [--last N]`)
- `make assay-coverage MONTH=YYYY-MM`  optional, NETWORK: tests the polygon-coverage hypothesis for one month

## Audience worker (worker/)
Cloudflare Worker + one Durable Object per talk room (SQLite-backed DO, WebSocket hibernation).
Audience UI at `/` (mobile-first, no login, anonymous id cookie); presenter control at `/admin` (bearer token
from secret `ADMIN_TOKEN`); embeddable live result views at `/screen/<widget>` for the deck (iframes).
Activities: `poll`, `match` (match-or-not game: two messy records, vote same/different, reveal matcher score),
`assay` (guess an official figure, reveal pipeline vs official), `qa` (questions + upvotes, moderation).
Activity content is loaded from `worker/content/activities.json`, generated from real pipeline output by
`alchemy export-worker-content` (falls back to the committed file).
Room code via `?room=CODE` (default `GOLD`, var `DEFAULT_ROOM`). Screens: `/screen/{join,poll,match,assay,qa}?room=CODE[&theme=dark|light|transparent][&brand=0]` (`brand=0` hides the corner Assize mark; the deck always sends it because its slide footer carries the logo).
`worker/content/activities.json` schema (details in worker/README.md):
`{"version":1,"generated_at","area","sample"?:bool,"notice"?:str,"polls":[{"id","question","options"}],"match":[{"id","left":{"source","text"},"right":{"source","text"},"truth":"same"|"different","matcher_probability","explanation"}],"assay":[{"id","question","unit","official":{"value","source","url"},"pipeline":{"value","note"},"min","max"}]}`.
The committed `worker/content/activities.json` is the exporter's real output for the committed snapshot (no `sample` key;
`make replay` leaves it byte-identical unless the content changed). `"sample": true` (shown as a "sample content"
banner) is only for a hand-made placeholder; the exporter omits it.
Worker vars: `DEFAULT_ROOM`, `ROOM_TTL_DAYS`, `PUBLIC_URL`, `ROOM_CODES` (optional room allow-list),
`IP_WRITES_PER_MINUTE` (per-IP write limit per room). Audience writes without an issued `da_pid` cookie get `428`.
Worker commands (run in `worker/`): `npm test`, `npx wrangler dev`, `npm run check` (deploy dry-run), `npx wrangler deploy`.
