# Data Alchemy: Turning Lead into Gold

Code, data snapshot, slides and audience app for the 30-minute talk **"Data Alchemy: Turning Lead into Gold"**.

Messy UK public data goes in: Food Standards Agency hygiene ratings and the Companies House register for Dorset,
fetched three ways (bulk download, API lookup and a small scrape). It goes through the four stages of the
alchemists' *magnum opus*:

- **Nigredo** lands the raw data.
- **Albedo** cleans it.
- **Citrinitas** links it.
- **Rubedo** models it.

Then the **assay** checks the result against the publishers' own counts and hand-labelled links, and the build
fails if they disagree.
Everything runs on a laptop: Python, DuckDB, dbt, Splink and Iceberg, with no cloud account and no API keys.

## Quickstart

```bash
make setup     # uv sync (Python 3.13 via .python-version)
make replay    # whole pipeline, offline, from the committed snapshot in data/snapshot/ (~44 s on 2 CPUs)
make assay     # checks vs the publishers' own counts -> reports/assay.md; exit 1 if an error check fails
```

You need [uv](https://docs.astral.sh/uv/) and `make`. See [deploy/README.md](deploy/README.md) for macOS, Linux,
WSL, Docker and a small VM. `make help` lists every target. `make explore` opens a DuckDB shell on the gold tables.

## Architecture

```mermaid
flowchart LR
  subgraph sources["Lead: public sources (OGL v3.0)"]
    FA["FSA API<br/>/Authorities/{id}"]
    F[FSA ratings XML<br/>per council]
    CP["CH download page<br/>(scraped for zip names)"]
    C[Companies House<br/>bulk zips]
  end
  subgraph nigredo["Nigredo"]
    N["polite client<br/>robots.txt, rate limits,<br/>cache, manifest"]
    S[("data/snapshot<br/>(committed)")]
    R[("data/raw")]
  end
  subgraph albedo["Albedo"]
    A["normalise names, addresses,<br/>postcodes, dates"]
    SV[("data/silver/*.parquet")]
  end
  subgraph citrinitas["Citrinitas"]
    D["Splink link FSA &harr; CH"]
  end
  subgraph rubedo["Rubedo"]
    DBT["dbt-duckdb<br/>staging &rarr; int &rarr; marts"]
    G[("data/gold<br/>DuckDB + parquet")]
    I[("Iceberg tables<br/>data/warehouse")]
  end
  AS{{"Assay<br/>reports/assay.md"}}
  W["audience worker<br/>(Cloudflare)"]
  DK["deck (Slidev)"]
  FA -- file URL, count --> F
  CP -- part names --> C
  FA & F & CP & C --> N --> R
  N -. make snapshot .-> S -. make replay .-> R
  R --> A --> SV --> D --> SV
  SV --> DBT --> G --> I
  G --> AS
  FA -. publisher counts .-> AS
  AS --> DK
  G --> W
  W --> DK
```

## Stage by stage

| stage | what happens | code |
|---|---|---|
| Nigredo | Polite fetching: generic User-Agent, robots.txt, per-host rate limits, `Retry-After`, conditional GET, cache. Each file lands in `data/raw` with a manifest line (URL, time, sha256, bytes, ETag). `make snapshot` freezes a run (5.7 MB, 15 files) so `make replay` needs no network. Companies House comes from the free bulk product, found by scraping its download page: 5,702,148 rows scanned, 65,906 kept for DT/BH postcodes. FSA: one API call per council gives the XML file's URL, row count and publish date, then the XML is downloaded. Why bulk over API lookups: docs/SOURCES.md. | [src/alchemy/nigredo/](src/alchemy/nigredo/) (`polite.py`, `landing.py`, `sources/*.py`) |
| Albedo | Names, postcodes and addresses normalised, dates parsed from mixed formats. Output is typed Parquet plus a quality summary (`data/silver/_albedo.json`). | [src/alchemy/albedo/](src/alchemy/albedo/) |
| Citrinitas | FSA establishments linked to Companies House with Splink: blocking, Fellegi-Sunter m/u, threshold 0.5, a deliberate precision-first choice (the sweep shows 0.1 would find more true links for a few false ones). That gives 1,006 links (959 companies). On a score-stratified labelled sample: precision 1.000 / recall 0.825 (dev) and 1.000 on 31 predicted links / 0.756 (holdout), with accepted links labelled 'unsure' left out of precision. Re-weighting each score band by its share of the 7,915 candidate pairs gives recall of about 0.55. True links that blocking never proposed are not measured. Details: `evaluation_weighted` and `evaluation_sweep` in `data/silver/_citrinitas.json`. | [src/alchemy/citrinitas/](src/alchemy/citrinitas/) (`link.py`, `evaluate.py`) |
| Rubedo | dbt-duckdb builds 8 models with 33 tests into `data/gold/alchemy.duckdb`, including `mart_registered_offices` (companies and address spellings per postcode). Gold tables are appended as Iceberg snapshots (pyiceberg SQL catalog), so `make history` can time-travel between runs. | [dbt/models/](dbt/models/), [src/alchemy/rubedo/](src/alchemy/rubedo/) |
| Assay | Reconciles silver and gold with the publishers' own counts (FSA API, the Companies House filter), checks the tables add up, measures link precision and recall on hand-labelled holdout pairs and source freshness, with a tolerance per check, and writes `reports/assay.md` + `.json`. | [src/alchemy/assay/](src/alchemy/assay/), tolerances in [alchemy.toml](alchemy.toml) |

## The assay

From the committed snapshot (FSA fetched and Companies House bulk product dated 2026-12-16), the current verdict is
**PASS**: 8 of 8 error checks pass and 0 of 4 warnings are flagged ([reports/assay.md](reports/assay.md)):

| error check | ours | reference |
|---|---:|---:|
| FSA Dorset: establishments in silver vs the API's own count | 5,138 | 5,138 |
| FSA Bournemouth, Christchurch and Poole: same | 3,622 | 3,622 |
| Companies House: companies in silver vs rows the area filter kept | 65,906 | 65,906 |
| `mart_registered_offices` adds up to the silver companies with a valid postcode | 65,901 | 65,901 |
| link precision, holdout labels | 1.000 | &ge; 0.95 |
| link recall, holdout labels | 0.756 | &ge; 0.7 |

Plus: every company is in DT/BH, and no establishment is linked to two companies. For context (not a check),
1,006 of 8,760 food businesses (11.5%) link to a company. `make demo-assay-fail` raises the recall bar to 0.8 in a
throwaway config to show what a failing assay looks like (exit code 1). Read the report before trusting any number
downstream.

The report also shows the long tail of registered offices. 65,901 companies with a valid postcode sit at 11,890
postcodes. One building, BH16 6FA, is the registered office of 3,628 companies, which write its first address line
314 different ways (240 after ignoring case, punctuation and spacing). 78 postcodes with 100 or more companies hold
38% of all companies; 4,942 postcodes hold exactly one.

## Audience worker

[worker/](worker/) is a Cloudflare Worker (Free plan) with one Durable Object per room. It runs polls, the
guessing game (how many ways one building's address is written) and moderated Q&A; the
"same business or not?" match pairs are still in the content but no slide uses them. Its content
(`worker/content/activities.json`) is generated from pipeline output by `make replay`. See
[worker/README.md](worker/README.md). Run it with `make worker-dev` and deploy it with `make worker-deploy`.
For the talk it is hosted at **https://devdottalk.assizedata.co.uk** (join link
`https://devdottalk.assizedata.co.uk/?room=GOLD`).

## Deck

[deck/](deck/) is a Slidev deck with 34 slides and speaker notes on every slide, in Assize Data branding (navy and
gold from the Assize tangram logo, font Jost bundled from npm so it renders offline; slide 2 introduces the
speaker). Every pipeline-derived number on a
slide (counts, rates, precision/recall, run ids, the thresholds of the time-travel runs) is a `%{key}` token filled
from `deck/figures.json`, which `make deck-figures` builds from the pipeline outputs; the build fails on an unknown
key. Numbers still typed into `slides.md` are settings and labels (rate limits, the sweep's threshold column, cited
facts such as the Companies House API rate limit in docs/SOURCES.md). `make deck-figures` needs `make replay` and then
`make demo-time-travel` (which records a threshold-0.9 run for the time-travel slide); if anything is missing it
says so and keeps the previous `deck/figures.json`.
Worker screens are embedded as iframes from https://devdottalk.assizedata.co.uk (the default in
`deck/worker.config.json`), with a join QR code and an offline fallback on each; the PDF and PPTX carry the same QR
and link. `VITE_WORKER_URL` (or `?worker=` on the deck URL) overrides it, e.g. `http://localhost:8787` against
`make worker-dev`; only such a localhost URL makes the exports show a placeholder and print a warning.

```bash
make deck                    # http://localhost:3030, audience worker https://devdottalk.assizedata.co.uk
VITE_WORKER_URL=http://localhost:8787 make deck   # rehearse against `make worker-dev`
make deck-pdf                # deck/dist/data-alchemy.pdf
make deck-pptx               # deck/dist/data-alchemy.pptx: editable text + speaker notes, from the same slides.md
make deck-refresh            # replay, benchmark, time-travel demo, figures, PDF, PPTX
```

The PPTX names the font Jost but does not embed it; install `deck/public/fonts/*.ttf` (SIL OFL) where it is opened,
or PowerPoint falls back to its default sans font. Logos for the PPTX are rendered from the SVGs in `deck/public/` by
`deck/scripts/brand_assets.mjs` (Playwright, run by `make deck-pptx`).

Running the talk, including live demo commands and fallbacks: [docs/RUNBOOK.md](docs/RUNBOOK.md). Interfaces
between the parts: [docs/CONTRACT.md](docs/CONTRACT.md).

## Licence and attribution

- **Code** (pipeline, dbt project, tests, Worker, deploy and build scripts): [MIT](LICENSE).
- **The talk** (slide text, speaker notes, photographs, exported PDF and PPTX): © 2026 Rose Traviss,
  [CC BY-NC 4.0](deck/LICENSE). Reuse and adapt it for non-commercial purposes with attribution:
  "Data Alchemy: Turning Lead into Gold" by Rose Traviss, Assize Data, licensed under CC BY-NC 4.0.
- **The Assize Data name and logo** are trade marks of Assize Data Ltd and are not licensed for reuse.
- **Fonts:** Jost, SIL Open Font License 1.1.

[LICENSING.md](LICENSING.md) has the full map. The data is covered by neither licence above. It is public sector information:

> Contains public sector information licensed under the Open Government Licence v3.0.
> https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

Sources:

- Food Standards Agency, Food Hygiene Rating Scheme
- Companies House, Free Company Data Product

URLs, fetch dates and known quirks for each source are in [docs/SOURCES.md](docs/SOURCES.md).
