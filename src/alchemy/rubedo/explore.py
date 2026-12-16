"""``alchemy explore``: poke at the gold tables with DuckDB.

* ``alchemy explore``              interactive: DuckDB CLI if installed, else a tiny SQL prompt;
                                   non-interactive (no TTY): prints the tables and example queries
* ``alchemy explore --sql "..."``  run one query and print the result
* ``alchemy explore --ui``         DuckDB's local web UI (``CALL start_ui()``; the UI extension and
                                   its assets need network the first time)
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys

from alchemy.config import Config

EXAMPLES = [
    "select * from assay_police_vs_ons",
    "select month, sum(crimes) as crimes from fct_crime_monthly where in_ons_total group by 1 order by 1",
    "select company_name, establishments, mean_rating, trading_names from mart_food_hygiene_by_company "
    "order by establishments desc limit 10",
    "select business_name, company_name, match_probability, match_reason from dim_business "
    "where is_linked order by match_probability limit 10",
    "select * from mart_moj_knife_by_pfa where area_key = 'dorset'",
]


def _db(cfg: Config) -> str:
    return str(cfg.path_for("gold") / "alchemy.duckdb")


def run(cfg: Config, argv: list[str]) -> int:
    import duckdb

    ap = argparse.ArgumentParser(prog="alchemy explore")
    ap.add_argument("--sql", help="run one SQL statement against the gold database and print it")
    ap.add_argument("--ui", action="store_true", help="start the DuckDB web UI")
    args = ap.parse_args(argv)
    db = _db(cfg)
    if not os.path.exists(db):
        print(f"[explore] {db} not found; run `make replay` first")
        return 1
    if args.sql:
        con = duckdb.connect(db, read_only=True)
        print(con.sql(args.sql))
        return 0
    if args.ui:
        con = duckdb.connect(db, read_only=True)
        con.execute("call start_ui()").fetchall()
        print("[explore] DuckDB UI started (see the URL above); press Enter to stop")
        input()
        return 0
    if not sys.stdin.isatty():
        con = duckdb.connect(db, read_only=True)
        print(f"[explore] gold database: {db}")
        print(con.sql("select table_schema, table_name, table_type from information_schema.tables "
                      "order by table_schema, table_name"))
        for q in EXAMPLES[:2]:
            print(f"-- {q}")
            print(con.sql(q))
        print("[explore] interactive use: run `make explore` in a terminal, or `alchemy explore --sql '...'`")
        return 0
    cli = shutil.which("duckdb")
    if cli:
        print(f"[explore] opening {db} read-only in the DuckDB CLI. Try:\n  " + ";\n  ".join(EXAMPLES) + ";")
        os.execvp(cli, [cli, "-readonly", db])
    con = duckdb.connect(db, read_only=True)
    print(f"[explore] DuckDB {duckdb.__version__} on {db} (read-only). End statements with ';', "
          "empty line or Ctrl-D to quit. Examples:\n  " + ";\n  ".join(EXAMPLES) + ";")
    buf = ""
    while True:
        try:
            line = input("gold> " if not buf else "  ..> ")
        except EOFError:
            break
        if not line.strip() and not buf:
            break
        buf += line + "\n"
        if buf.strip().endswith(";"):
            try:
                print(con.sql(buf))
            except duckdb.Error as e:
                print(f"error: {e}")
            buf = ""
    return 0
