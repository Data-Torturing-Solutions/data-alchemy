# Data Alchemy - the only commands a speaker needs. See docs/CONTRACT.md and docs/RUNBOOK.md.
# Works on a laptop and on a 2 vCPU / 4 GB VM. Requires uv (Python) and, for deck/worker, Node 22.
#
# `make replay` = nigredo (snapshot -> raw) -> albedo -> citrinitas -> rubedo -> assay -> export-worker-content.
# The assay fails the run if an error-severity check fails; ASSAY_SOFT=1 makes it report only.

SHELL := /bin/bash
UV    ?= uv
RUN   := $(UV) run --frozen
NPM   ?= npm

.DEFAULT_GOAL := help
.PHONY: help setup replay live nigredo-live nigredo-replay snapshot albedo citrinitas rubedo history assay deck-figures deck-benchmark deck-build deck-refresh demo-time-travel demo-assay-fail deck-demos docker-build docker-run \
        test explore export-worker-content deck deck-pdf deck-pptx worker-dev worker-deploy deck-deploy clean

help: ## list targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-22s %s\n", $$1, $$2}'

setup: ## uv sync (+ DuckDB extensions, best effort)
	$(UV) sync --frozen
	-$(RUN) python -c "import duckdb; c=duckdb.connect(); [c.install_extension(e) for e in ('iceberg','httpfs')]; print('duckdb extensions ok')"

# ---- whole pipeline -------------------------------------------------------------
replay: ## full pipeline offline from data/snapshot (on-stage default)
	ALCHEMY_MODE=replay $(RUN) alchemy all --mode replay

live: ## polite live fetch, then the full pipeline
	ALCHEMY_MODE=live $(RUN) alchemy all --mode live

# ---- Nigredo ---------------------------------------------------------------------
nigredo-live: ## fetch all sources politely into data/raw (network)
	ALCHEMY_MODE=live $(RUN) alchemy nigredo --mode live

nigredo-replay: ## materialise data/snapshot into data/raw (no network)
	ALCHEMY_MODE=replay $(RUN) alchemy nigredo --mode replay

snapshot: ## refresh committed data/snapshot from the latest live run (< 40 MB)
	$(RUN) alchemy snapshot

# ---- stages ----------------------------------------------------------------------
albedo: ## normalise raw -> data/silver/*.parquet
	$(RUN) alchemy albedo

citrinitas: ## link FSA<->Companies House (Splink) -> silver
	$(RUN) alchemy citrinitas

rubedo: ## dbt-duckdb build -> data/gold/*.parquet + Iceberg tables in data/warehouse
	$(RUN) alchemy rubedo

HISTORY_ARGS ?= --table mart_food_hygiene_by_company --last 3
history: ## Iceberg snapshots (last 3 runs of the food-hygiene mart) + time travel; HISTORY_ARGS= for every table/run
	$(RUN) alchemy rubedo --history $(HISTORY_ARGS)

assay: ## checks vs the publishers' own counts + link quality -> reports/assay.md (ASSAY_SOFT=1 to only warn; run make replay first)
	$(RUN) alchemy assay

explore: ## DuckDB shell on the gold tables (SQL=... for one query, UI=1 for the DuckDB UI)
	$(RUN) alchemy explore $(if $(SQL),--sql "$(SQL)") $(if $(UI),--ui)

export-worker-content: ## regenerate worker/content/activities.json from pipeline output
	$(RUN) alchemy export-worker-content

# ---- tests -----------------------------------------------------------------------
test: ## pytest, offline (pipeline-output tests skip until `make replay` has run)
	@[ -f data/gold/mart_registered_offices.parquet ] || echo "[test] no pipeline output yet: pipeline-output tests will SKIP; run \`make replay\` first for full coverage"
	$(RUN) pytest

# ---- deck (Slidev) -----------------------------------------------------------------
# Every figure on the slides comes from deck/figures.json, built from pipeline output.
DECK_NPM = cd deck && ( [ -d node_modules ] || $(NPM) install ) &&

deck: ## Slidev dev server (http://localhost:3030); worker devdottalk.assizedata.co.uk (VITE_WORKER_URL= to override)
	$(DECK_NPM) $(NPM) run dev

deck-figures: ## rebuild deck/figures.json from reports/ + data/ (run after make replay AND make demo-time-travel)
	$(RUN) python deck/scripts/figures.py

deck-benchmark: ## clean `make replay` on 2 CPUs -> deck/data/benchmark.json (cost slide)
	$(RUN) python deck/scripts/benchmark.py

deck-build: ## static deck in deck/dist/site + 1x screenshots/overflow check in deck/dist/screens
	$(DECK_NPM) $(NPM) run check

# The audience worker defaults to https://devdottalk.assizedata.co.uk (deck/worker.config.json), so the join QR in
# the PDF/PPTX is the real one. VITE_WORKER_URL overrides it (e.g. http://localhost:8787 with `make worker-dev`);
# only an explicit localhost URL gets this warning, because no phone in the audience can open it.
WORKER_URL_WARNING = @if printf '%s' "$${VITE_WORKER_URL:-$$WORKER_URL}" | grep -Eq '^https?://(localhost|127\.0\.0\.1|\[::1\]|[^/]*\.localhost)([:/]|$$)'; then \
  echo "*** WARNING: worker URL is $${VITE_WORKER_URL:-$$WORKER_URL}: the exported join slide shows a placeholder, not a QR. Unset VITE_WORKER_URL to use the public worker ***" >&2; fi

deck-pdf: ## export deck/dist/data-alchemy.pdf (join QR: devdottalk.assizedata.co.uk unless VITE_WORKER_URL is set)
	$(WORKER_URL_WARNING)
	$(DECK_NPM) $(NPM) run export:pdf

deck-pptx: ## build deck/dist/data-alchemy.pptx (editable text, speaker notes, Assize branding, font Jost)
	$(WORKER_URL_WARNING)
	$(DECK_NPM) $(NPM) run export:pptx

deck-refresh: ## before the talk: replay, benchmark, time-travel demo, figures, PDF + PPTX
	$(WORKER_URL_WARNING)
	$(MAKE) replay
	$(MAKE) deck-benchmark
	$(MAKE) demo-time-travel
	$(MAKE) deck-figures
	$(MAKE) deck-pdf deck-pptx

# ---- on-stage demo helpers (see docs/RUNBOOK.md) -------------------------------------------
demo-time-travel: ## Iceberg runs at threshold 0.9 then the default, then `make history`
	ALCHEMY_DBT_QUIET=1 $(RUN) alchemy citrinitas --threshold 0.9
	ALCHEMY_DBT_QUIET=1 $(RUN) alchemy rubedo
	ALCHEMY_DBT_QUIET=1 $(RUN) alchemy citrinitas
	ALCHEMY_DBT_QUIET=1 $(RUN) alchemy rubedo
	$(RUN) alchemy rubedo --history $(HISTORY_ARGS)

deck-demos: ## record every live demo as a real run (deck/public/demos/*.cast) and render MP4s (deck/dist/demos/), the on-stage fallback
	$(RUN) python deck/scripts/record_demos.py
	cd deck && node scripts/render_demos.mjs

demo-assay-fail: ## assay demanding 0.8 link recall in a throwaway config: shows exit 1
	@sed 's/^min_link_recall = .*/min_link_recall = 0.80  # demo-assay-fail/' alchemy.toml > .alchemy.demo-fail.toml
	@ALCHEMY_CONFIG=.alchemy.demo-fail.toml $(RUN) alchemy assay --out deck/dist/assay-demo-fail; rc=$$?; \
	  rm -f .alchemy.demo-fail.toml; echo "alchemy assay exit code: $$rc (expected 1)"; test $$rc -eq 1

# ---- deploy ----------------------------------------------------------------------
docker-build: ## build the deploy/Dockerfile image (runs make replay inside)
	docker build -f deploy/Dockerfile -t data-alchemy .

docker-run: ## serve the gold tables read-only on http://localhost:8080
	docker run --rm -p 127.0.0.1:8080:8080 data-alchemy

# ---- worker ----------------------------------------------------------------------
worker-dev: ## run the audience worker locally
	cd worker && $(NPM) install && npx wrangler dev

worker-deploy: ## deploy the audience worker
	cd worker && $(NPM) install && npx wrangler deploy

deck-deploy: ## build the deck (installable PWA, works offline) and deploy it as a static-assets Worker (deck/wrangler.jsonc)
	( cd worker && ( [ -d node_modules ] || $(NPM) install ) )
	$(DECK_NPM) $(NPM) run deploy

clean: ## remove generated data (keeps data/snapshot)
	rm -rf data/raw data/silver data/gold data/warehouse data/cache
