# Data Alchemy pipeline image: Python 3.13 + uv, runs `make replay` from the committed snapshot at
# build time (no network needed for the data), then serves the gold tables read-only on :8080.
#   docker build -f deploy/Dockerfile -t data-alchemy .      (from the repo root; or: make docker-build)
#   docker run --rm -p 8080:8080 data-alchemy                 (or: docker compose -f deploy/docker-compose.yml up)
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv \
    ALCHEMY_MODE=replay ALCHEMY_DBT_QUIET=1
RUN apt-get update && apt-get install -y --no-install-recommends make ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app
# dependencies first (cached layer)
COPY pyproject.toml uv.lock README.md ./
# Behind a TLS-intercepting proxy? pass its CA bundle as a build secret (not stored in the image):
#   docker build --secret id=extra_ca,src=/path/to/ca-bundle.crt -f deploy/Dockerfile -t data-alchemy .
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --frozen --no-dev --no-install-project
# then the code, the committed snapshot and the dbt project
COPY Makefile alchemy.toml ./
COPY src ./src
COPY dbt ./dbt
COPY data/snapshot ./data/snapshot
COPY tests ./tests
COPY reports/example ./reports/example
COPY worker/content ./worker/content
COPY deploy/serve.py ./deploy/serve.py
RUN --mount=type=secret,id=extra_ca,required=false \
    if [ -s /run/secrets/extra_ca ]; then export SSL_CERT_FILE=/run/secrets/extra_ca; fi; \
    uv sync --frozen --no-dev \
    && (uv run --frozen python -c "import duckdb; c=duckdb.connect(); [c.install_extension(e) for e in ('iceberg','httpfs')]" || echo "duckdb extensions not installed (offline build): Iceberg read-back falls back to pyiceberg") \
    && make replay UV=uv RUN="uv run --frozen --no-dev"

# the server only reads /app, so a non-root user with no write access is enough
RUN useradd --create-home --uid 10001 alchemy
USER alchemy
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/health')"
# the venv python directly: `uv run` would try to re-sync the project at start-up
CMD ["/app/.venv/bin/python", "deploy/serve.py", "--host", "0.0.0.0", "--port", "8080"]
