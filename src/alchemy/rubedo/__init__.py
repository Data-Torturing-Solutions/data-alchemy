"""Rubedo: gold tables on one laptop - dbt-duckdb models, Parquet, Apache Iceberg, DuckDB.

``alchemy rubedo [--skip-dbt] [--history]``:

1. ``dbt build`` (seed + run + test) in ``dbt/`` against ``data/gold/alchemy.duckdb``; sources are
   the silver Parquet files. A failing dbt test fails the stage.
2. Export each mart to ``data/gold/<mart>.parquet``.
3. Overwrite each mart in the Iceberg catalog ``data/warehouse/catalog.db`` (namespace ``alchemy``):
   every run is a new snapshot, so you can time-travel to the previous run.
4. Read every table back through DuckDB's ``iceberg`` extension (falls back to a pyiceberg scan
   when the extension cannot be loaded offline) and check row counts.

``--history`` prints the Iceberg snapshots and compares the current and previous snapshot.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from alchemy.config import Config

MARTS = ["fct_crime_monthly", "dim_business", "mart_food_hygiene_by_company", "assay_police_vs_ons",
         "mart_moj_knife_by_pfa"]


def gold_dir(cfg: Config) -> Path:
    return cfg.path_for("gold")


def warehouse_dir(cfg: Config) -> Path:
    return cfg.path_for("warehouse")


def run_dbt(cfg: Config, command: list[str]) -> bool:
    """Run dbt in a subprocess (dbt keeps its DuckDB connection open in-process)."""
    import subprocess
    import sys

    project = cfg.root / "dbt"
    env = dict(os.environ, ALCHEMY_ROOT=str(cfg.root), DBT_SEND_ANONYMOUS_USAGE_STATS="false")
    gold = gold_dir(cfg)
    gold.mkdir(parents=True, exist_ok=True)
    args = [*command, "--project-dir", str(project), "--profiles-dir", str(project),
            "--target-path", str(gold / "dbt_target"), "--log-path", str(gold / "dbt_logs"),
            "--no-use-colors", *(["--quiet"] if os.environ.get("ALCHEMY_DBT_QUIET") else [])]
    code = "import sys; from dbt.cli.main import cli; sys.exit(cli())"
    return subprocess.run([sys.executable, "-c", code, *args], env=env).returncode == 0


def export_marts(cfg: Config) -> dict[str, int]:
    import duckdb

    gold = gold_dir(cfg)
    con = duckdb.connect(str(gold / "alchemy.duckdb"), read_only=True)
    counts = {}
    for m in MARTS:
        tmp = gold / f"{m}.parquet.tmp"
        con.execute(f"copy (select * from main.{m}) to '{tmp}' (format parquet, compression zstd)").fetchall()
        tmp.replace(gold / f"{m}.parquet")
        counts[m] = con.execute(f"select count(*) from main.{m}").fetchone()[0]
    con.close()
    return counts


def _link_threshold(cfg: Config) -> str | None:
    """The threshold Citrinitas used for the links in this build (recorded on every Iceberg snapshot)."""
    try:
        return str(json.loads((cfg.path_for("silver") / "_citrinitas.json").read_text())["links"]["threshold"])
    except (OSError, KeyError, ValueError):
        return None


def write_iceberg(cfg: Config, run_label: str) -> dict[str, Any]:
    import duckdb
    import pyarrow.parquet as pq

    from alchemy.rubedo import iceberg

    cat = iceberg.catalog(warehouse_dir(cfg))
    out: dict[str, Any] = {}
    th = _link_threshold(cfg)
    props = {"alchemy.threshold": th} if th is not None else {}
    con = duckdb.connect()
    for m in MARTS:
        t = pq.read_table(gold_dir(cfg) / f"{m}.parquet")
        info = iceberg.write(cat, m, t, run_label, props)
        try:
            engine, n = iceberg.duckdb_read(con, info["metadata_location"])
        except Exception as e:  # extension missing offline -> pyiceberg scan
            engine, n = f"pyiceberg-scan (duckdb iceberg unavailable: {type(e).__name__})", \
                iceberg.read_snapshot(cat, m).num_rows
        info["read_back"] = {"engine": engine, "rows": n, "ok": n == t.num_rows}
        out[m] = info
    con.close()
    return out


def print_history(cfg: Config, tables: list[str] | None = None, last: int | None = None) -> dict[str, Any]:
    """Iceberg snapshots per gold table, and time travel: the previous pipeline run's version
    read with DuckDB (``iceberg_scan(..., snapshot_from_id=...)``) or pyiceberg as a fallback.
    ``last`` limits the printed runs to the newest N (all are still returned)."""
    import duckdb

    from alchemy.rubedo import iceberg

    cat = iceberg.catalog(warehouse_dir(cfg))
    con = duckdb.connect()
    res: dict[str, Any] = {}
    for m in tables or MARTS:
        try:
            tbl = cat.load_table(f"{iceberg.NAMESPACE}.{m}")
        except Exception as e:
            print(f"[rubedo] {m}: no Iceberg table yet ({type(e).__name__})")
            continue
        h = iceberg.history(cat, m)
        # an overwrite commits "delete" then "append": the run's version is its last snapshot
        runs: dict[str, dict[str, Any]] = {}
        for snap in h:
            runs[snap["run"] or str(snap["snapshot_id"])] = snap
        versions = list(runs.values())
        res[m] = {"snapshots": h, "runs": versions}
        shown = versions[-last:] if last else versions
        more = f", showing the last {len(shown)}" if len(shown) < len(versions) else ""
        print(f"[rubedo] alchemy.{m}: {len(h)} snapshot(s), {len(versions)} pipeline run(s){more}")
        for v in shown:
            th = f" threshold={v['threshold']}" if v.get("threshold") else ""
            print(f"    run {v['run']}: snapshot {v['snapshot_id']}{th} rows={v['total_records']:,}")
        if len(versions) >= 2:
            prev, cur = versions[-2], versions[-1]
            loc = tbl.metadata_location.removeprefix("file://")
            try:
                con.execute("load iceberg").fetchall()
                n_prev = con.execute(f"select count(*) from iceberg_scan('{loc}', "
                                     f"snapshot_from_id={prev['snapshot_id']})").fetchone()[0]
                n_cur = con.execute(f"select count(*) from iceberg_scan('{loc}')").fetchone()[0]
                engine = "duckdb iceberg_scan(snapshot_from_id=...)"
            except Exception:
                n_prev = iceberg.read_snapshot(cat, m, prev["snapshot_id"]).num_rows
                n_cur = iceberg.read_snapshot(cat, m).num_rows
                engine = "pyiceberg scan(snapshot_id=...)"
            res[m]["time_travel"] = {"previous_run": prev["run"], "previous_rows": n_prev,
                                     "current_run": cur["run"], "current_rows": n_cur, "engine": engine}
            print(f"    time travel ({engine}): previous run {n_prev:,} rows -> current run {n_cur:,} rows "
                  f"({n_cur - n_prev:+,})")
    con.close()
    return res


def run(cfg: Config, argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="alchemy rubedo")
    ap.add_argument("--skip-dbt", action="store_true", help="only export + Iceberg (dbt already built)")
    ap.add_argument("--history", action="store_true", help="show Iceberg snapshots / time travel and exit")
    ap.add_argument("--table", action="append", default=None, help="with --history: only this mart (repeatable)")
    ap.add_argument("--last", type=int, default=None, help="with --history: only print the newest N runs")
    args = ap.parse_args(argv)
    if args.history:
        bad = [t for t in (args.table or []) if t not in MARTS]
        if bad:
            print(f"[rubedo] unknown table(s) {bad}; choose from {list(MARTS)}")
            return 2
        print_history(cfg, args.table, args.last)
        return 0

    t0 = time.time()
    report: dict[str, Any] = {}
    if not args.skip_dbt:
        ok = run_dbt(cfg, ["build"])
        report["dbt_build"] = "pass" if ok else "fail"
        print(f"[rubedo] dbt build: {'PASS' if ok else 'FAIL'} ({time.time() - t0:.1f}s)")
        if not ok:
            print("[rubedo] dbt build failed (a model or a dbt test); see data/gold/dbt_logs/dbt.log")
            return 1
    report["gold_rows"] = export_marts(cfg)
    for m, n in report["gold_rows"].items():
        print(f"[rubedo] gold {m}: {n:,} rows -> {gold_dir(cfg) / (m + '.parquet')}")
    run_label = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + f"-{cfg.mode}"
    report["iceberg"] = write_iceberg(cfg, run_label)
    bad = [m for m, i in report["iceberg"].items() if not i["read_back"]["ok"]]
    for m, i in report["iceberg"].items():
        print(f"[rubedo] iceberg alchemy.{m}: snapshot {i['snapshot_id']} ({i['snapshots']} total); "
              f"read back {i['read_back']['rows']:,} rows via {i['read_back']['engine']}")
    report["seconds"] = round(time.time() - t0, 1)
    (gold_dir(cfg) / "_rubedo.json").write_text(json.dumps(report, indent=2, default=str))
    if bad:
        print(f"[rubedo] Iceberg read-back mismatch: {bad}")
        return 1
    print(f"[rubedo] done in {report['seconds']}s")
    return 0
