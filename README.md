# Data Alchemy: Turning Lead into Gold

Code, data snapshot, slides and audience app for the 30-minute talk **"Data Alchemy: Turning Lead into Gold"**.

Messy UK public data goes in: police.uk street crime for Dorset, Food Standards Agency hygiene ratings, the
Companies House bulk file, ONS police recorded crime and MoJ knife sentencing tables. It goes through the four
stages of the alchemists' *magnum opus*:

- **Nigredo** lands the raw data.
- **Albedo** cleans it.
- **Citrinitas** links and dedupes it.
- **Rubedo** models it.

Then the **assay** checks the result against the official statistics, and the build fails if they disagree.
Everything runs on a laptop: Python, DuckDB, dbt, Splink and Iceberg, with no cloud account and no API keys.

## Quickstart

```bash
make setup     # uv sync (Python 3.13 via .python-version)
make replay    # whole pipeline, offline, from the committed snapshot in data/snapshot/ (~23 s)
make assay     # checks vs official statistics -> reports/assay.md; exit 1 if an error check fails
```

You need [uv](https://docs.astral.sh/uv/) and `make`. See [deploy/README.md](deploy/README.md) for macOS, Linux,
WSL, Docker and a small VM. `make help` lists every target. `make explore` opens a DuckDB shell on the gold tables.

## Architecture

```mermaid
flowchart LR
  subgraph sources["Lead: public sources (OGL v3.0)"]
    P[data.police.uk API]
    F[FSA ratings XML]
    C[Companies House<br/>bulk CSV]
    O[ONS recorded crime<br/>xlsx]
    M[MoJ knife<br/>sentencing xlsx]
  end
  subgraph nigredo["Nigredo"]
    N["polite client<br/>robots.txt, rate limits,<br/>cache, manifest"]
    S[("data/snapshot<br/>(committed)")]
    R[("data/raw")]
  end
  subgraph albedo["Albedo"]
    A["normalise names, addresses,<br/>dates, units; unpivot xlsx"]
    SV[("data/silver/*.parquet")]
  end
  subgraph citrinitas["Citrinitas"]
    D["dedupe crimes;<br/>Splink link FSA &harr; CH"]
  end
  subgraph rubedo["Rubedo"]
    DBT["dbt-duckdb<br/>staging &rarr; int &rarr; marts"]
    G[("data/gold<br/>DuckDB + parquet")]
    I[("Iceberg tables<br/>data/warehouse")]
  end
  AS{{"Assay<br/>reports/assay.md"}}
  W["audience worker<br/>(Cloudflare)"]
  DK["deck (Slidev)"]
  P & F & C & O & M --> N --> R
  N -. make snapshot .-> S -. make replay .-> R
  R --> A --> SV --> D --> SV
  SV --> DBT --> G --> I
  G --> AS
  O --> AS
  AS --> DK
  G --> W
  W --> DK
```

## Stage by stage

| stage | what happens | code |
|---|---|---|
| Nigredo | Polite fetching: generic User-Agent, robots.txt, per-host rate limits, `Retry-After`, conditional GET, cache. Each file lands in `data/raw` with a manifest line (URL, time, sha256, bytes, ETag). `make snapshot` freezes a run (10.8 MB, 399 files) so `make replay` needs no network. Companies House comes from the free bulk product (the search API needs a key): 5,702,148 rows scanned, 65,906 kept for Dorset postcodes. | [src/alchemy/nigredo/](src/alchemy/nigredo/) (`polite.py`, `landing.py`, `sources/*.py`) |
| Albedo | Names, postcodes and addresses normalised. Dates parsed from mixed formats, units made explicit, spreadsheets for humans unpivoted. Output is typed Parquet plus a quality summary (`data/silver/_albedo.json`). | [src/alchemy/albedo/](src/alchemy/albedo/) |
| Citrinitas | Police crimes deduplicated. FSA establishments linked to Companies House with Splink: blocking, Fellegi-Sunter m/u, threshold 0.5, a deliberate precision-first choice (the sweep shows 0.1 would find more true links for a few false ones). That gives 1,006 links (959 companies). On a score-stratified labelled sample: precision 1.000 / recall 0.825 (dev) and 1.000 on 31 predicted links / 0.756 (holdout), with 3 accepted links labelled 'unsure' left out of precision. Re-weighting each score band by its share of the 7,915 candidate pairs gives recall of about 0.55. True links that blocking never proposed are not measured. Details: `evaluation_weighted` and `evaluation_sweep` in `data/silver/_citrinitas.json`. | [src/alchemy/citrinitas/](src/alchemy/citrinitas/) (`link.py`, `evaluate.py`, `police.py`) |
| Rubedo | dbt-duckdb builds 15 models with 53 tests and 2 seeds into `data/gold/alchemy.duckdb`. Gold tables are appended as Iceberg snapshots (pyiceberg SQL catalog), so `make history` can time-travel between runs. | [dbt/models/](dbt/models/), [src/alchemy/rubedo/](src/alchemy/rubedo/) |
| Assay | Checks the gold tables against ONS police recorded crime and the MoJ tables, with a tolerance per check, and writes `reports/assay.md` + `.json`. | [src/alchemy/assay/](src/alchemy/assay/), tolerances in [alchemy.toml](alchemy.toml) |

## The assay

From the committed snapshot (police.uk 2025-07 to 2026-10; ONS year ending June 2026), the current verdict is
**PASS**: 6 of 6 error checks pass and 3 of 15 warnings are flagged ([reports/assay.md](reports/assay.md)):

| step | crimes |
|---|---:|
| every police.uk row landed (16 months, incl. anti-social behaviour) | 78,352 |
| minus months outside the ONS year | -22,429 |
| minus anti-social behaviour (not recorded crime) | -14,479 |
| = police.uk aligned to ONS definitions | 41,444 |
| ONS police recorded crime, Dorset (excl. fraud) | 46,919 |

The aligned count is -11.7% against ONS, inside the ±15% tolerance. The naive comparison (every row landed vs ONS)
would have been +67.0%. All 13 offence groups come out below ONS. `make demo-assay-fail` tightens the tolerance to
10% in a throwaway config to show what a failing assay looks like (exit code 1). Read the report before trusting
any number downstream.

## Audience worker

[worker/](worker/) is a Cloudflare Worker (Free plan) with one Durable Object per room. It runs polls, the
"same business or not?" match game, the assay guessing game and moderated Q&A. Its content
(`worker/content/activities.json`) is generated from pipeline output by `make replay`. See
[worker/README.md](worker/README.md). Run it with `make worker-dev` and deploy it with `make worker-deploy`.
For the talk it is hosted at **https://devdottalk.assizedata.co.uk** (join link
`https://devdottalk.assizedata.co.uk/?room=GOLD`).

## Deck

[deck/](deck/) is a Slidev deck with 30 slides and speaker notes on every slide, in Assize Data branding (navy and
gold from the Assize tangram logo, font Jost bundled from npm so it renders offline; slide 2 introduces the
speaker). Every pipeline-derived number on a
slide (counts, rates, precision/recall, run ids, the thresholds of the time-travel runs) is a `%{key}` token filled
from `deck/figures.json`, which `make deck-figures` builds from the pipeline outputs; the build fails on an unknown
key. Numbers still typed into `slides.md` are settings and labels (rate limits, the sweep's threshold column, cited
facts such as the two 429s in docs/SOURCES.md). `make deck-figures` needs `make replay` and then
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

- data.police.uk (Home Office / Dorset Police)
- Food Standards Agency, Food Hygiene Rating Scheme
- Companies House, Free Company Data Product
- Office for National Statistics, police recorded crime by Police Force Area
- Ministry of Justice, Knife and Offensive Weapon Sentencing Statistics

URLs, fetch dates and known quirks for each source are in [docs/SOURCES.md](docs/SOURCES.md).
