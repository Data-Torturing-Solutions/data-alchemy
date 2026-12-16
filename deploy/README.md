# Running data-alchemy: laptop, Docker, small VM

The pipeline is offline by default: `make replay` rebuilds everything from the committed `data/snapshot/`
(about 5.7 MB) without touching the network. It needs Python 3.13 (pinned in `.python-version`, which uv picks up),
[uv](https://docs.astral.sh/uv/), `make` and about 500 MB RAM. A clean replay took 44 s on 2 CPUs (Windows ARM64) with a peak
of 355 MB (`make deck-benchmark`, `deck/data/benchmark.json`).

The deck and the audience worker also need Node.js 22+.

## macOS

```bash
xcode-select --install                 # git + make
curl -LsSf https://astral.sh/uv/install.sh | sh   # or: brew install uv
brew install node                      # only for the deck / worker
make setup && make replay && make assay
```

## Linux (Debian/Ubuntu)

```bash
sudo apt-get install -y git make curl ca-certificates
curl -LsSf https://astral.sh/uv/install.sh | sh
make setup && make replay && make assay
```

## Windows (WSL 2)

Use Ubuntu under WSL 2 and follow the Linux steps **inside the WSL filesystem** (`~/src/data-alchemy`, not
`/mnt/c/...`: the Windows mount is very slow for DuckDB and Parquet). `make deck` serves on
http://localhost:3030, which Windows browsers reach directly.

## Deck tooling (any OS)

`make deck-pdf`, `make deck-build` and `make deck-pptx` drive a headless Chromium via Playwright. On a fresh laptop
run `cd deck && npm install && npx playwright install chromium` once. `make deck-pptx` also needs uv (it pulls
python-pptx and segno for that one command).

## Docker

```bash
make docker-build      # docker build -f deploy/Dockerfile -t data-alchemy .  (runs make replay inside the image)
make docker-run        # read-only explore endpoint on http://localhost:8080
# or
docker compose -f deploy/docker-compose.yml up -d          # refresh data: add --build (replay runs in the image build)
curl 'http://localhost:8080/query?sql=select+*+from+mart_registered_offices+limit+10'
```

Endpoints of `deploy/serve.py`: `/health`, `/assay` (reports/assay.md), `/tables` (the gold marts; the dbt
staging/intermediate views read Parquet files and are not queryable here), `/query?sql=...`. The query
endpoint opens the gold DuckDB file read-only, disables external access (no `read_csv('/etc/passwd')`), accepts
one `SELECT`/`WITH`/`DESCRIBE`/`SHOW`/`SUMMARIZE` statement and returns at most 1000 rows. It binds to 127.0.0.1 in
compose; put a reverse proxy with auth in front of it before exposing it anywhere.

Behind a TLS-intercepting proxy, pass its CA as a build secret:
`docker build --secret id=extra_ca,src=/path/to/ca.crt -f deploy/Dockerfile .`

## Small VM (2 vCPU / 4 GB, Ubuntu 24.04)

Pass `deploy/cloud-init.yaml` as user data (most providers: "user data" / `--user-data-file`). It installs git, make
and uv, creates an `alchemy` user, clones the repo into `/home/alchemy/data-alchemy`, runs
`make setup && make replay && make assay` and starts `alchemy-explore.service` on 127.0.0.1:8080. Follow progress
with `sudo tail -f /var/log/cloud-init-output.log`. Reach the endpoint through an SSH tunnel:

```bash
ssh -L 8080:127.0.0.1:8080 ubuntu@<vm-ip>
open http://localhost:8080/assay
```

Tested: the same steps in an `ubuntu:24.04` container limited to 2 CPUs / 4 GB (setup + replay + assay PASS,
replay 27.5 s). cloud-init itself was not run on a real VM.
