"""Tiny read-only explore endpoint for the gold tables (stdlib HTTP + DuckDB).

    GET /            index: tables, links
    GET /assay       reports/assay.md (text/markdown)
    GET /tables      JSON list of the queryable tables in data/gold/alchemy.duckdb (gold marts in main, seeds in ref;
                     the dbt staging/intermediate views read silver Parquet, which this endpoint cannot open)
    GET /query?sql=  JSON result of ONE read-only SELECT (max 1000 rows)

Read-only by construction: the DuckDB file is opened read_only, external file/network access is
disabled and the configuration locked before any user SQL runs, and only statements starting with
SELECT / WITH / DESCRIBE / SHOW / SUMMARIZE are accepted. Meant for a demo VM, not the open internet:
put it behind your own auth if you expose it.

    uv run python deploy/serve.py [--port 8080] [--host 0.0.0.0]
"""
from __future__ import annotations

import argparse
import json
import re
import threading
from datetime import date, datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "gold" / "alchemy.duckdb"
ASSAY = ROOT / "reports" / "assay.md"
ALLOWED = re.compile(r"^\s*(select|with|describe|show|summarize)\b", re.I)
MAX_ROWS = 1000
_lock = threading.Lock()
_con: duckdb.DuckDBPyConnection | None = None


def con() -> duckdb.DuckDBPyConnection:
    global _con
    if _con is None:
        c = duckdb.connect(str(DB), read_only=True)
        c.execute("SET enable_external_access = false")
        c.execute("SET lock_configuration = true")
        _con = c
    return _con


def default(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, Decimal):
        return float(o)
    return str(o)


INDEX = """<!doctype html><meta charset=utf-8><title>Data Alchemy: gold tables</title>
<style>body{font:16px system-ui;max-width:52rem;margin:2rem auto;background:#16181b;color:#eceae4}
a{color:#e8b931}code,textarea{font-family:monospace}textarea{width:100%;height:6rem;background:#0f1113;color:#ffe08a}</style>
<h1>Data Alchemy: gold tables (read-only)</h1>
<p><a href="/assay">assay report</a> &middot; <a href="/tables">tables (JSON)</a></p>
<form action="/query"><textarea name="sql">select postcode, companies, line1_spellings, most_common_line1
from mart_registered_offices order by office_rank limit 20</textarea><button>run</button></form>
<p>Contains public sector information licensed under the Open Government Licence v3.0.</p>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "data-alchemy-explore/0.1"

    def send(self, code: int, body: str | bytes, ctype: str) -> None:
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:  # noqa: N802
        u = urlsplit(self.path)
        if u.path == "/":
            return self.send(200, INDEX, "text/html; charset=utf-8")
        if u.path == "/health":
            return self.send(200, json.dumps({"ok": DB.exists()}), "application/json")
        if u.path == "/assay":
            if not ASSAY.exists():
                return self.send(404, "run `make assay` first\n", "text/plain")
            return self.send(200, ASSAY.read_bytes(), "text/markdown; charset=utf-8")
        if u.path in ("/tables", "/query"):
            # Only tables stored in the DuckDB file: the staging/intermediate dbt views read data/silver/*.parquet,
            # which external access = false blocks, so listing them would only invite Permission Errors.
            sql = ("select table_schema, table_name, table_type from information_schema.tables "
                   "where table_type = 'BASE TABLE' order by 1, 2"
                   if u.path == "/tables" else parse_qs(u.query).get("sql", [""])[0])
            if not ALLOWED.match(sql) or ";" in sql.strip().rstrip(";"):
                return self.send(400, json.dumps({"error": "one SELECT/WITH/DESCRIBE/SHOW statement only"}),
                                 "application/json")
            try:
                with _lock:
                    cur = con().execute(sql)
                    cols = [d[0] for d in cur.description]
                    rows = cur.fetchmany(MAX_ROWS)
            except duckdb.Error as e:
                return self.send(400, json.dumps({"error": str(e).splitlines()[0]}), "application/json")
            return self.send(200, json.dumps({"columns": cols, "rows": rows, "truncated": len(rows) == MAX_ROWS},
                                             default=default), "application/json")
        self.send(404, "not found\n", "text/plain")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    a = ap.parse_args()
    if not DB.exists():
        raise SystemExit(f"{DB} not found: run `make replay` first")
    print(f"explore: http://{a.host}:{a.port}/  (read-only {DB.relative_to(ROOT)})")
    ThreadingHTTPServer((a.host, a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
