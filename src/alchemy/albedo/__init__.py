"""Albedo: normalise dates, names, addresses/postcodes and units -> silver Parquet.

``alchemy albedo [-s SOURCE ...]`` reads the current landed run of each source and writes
``data/silver/<table>.parquet``:

* ``fsa_establishments`` (Food Standards Agency hygiene ratings)
* ``ch_companies`` (Companies House register, filtered to the demo area)
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from alchemy.config import Config


def silver_dir(cfg: Config) -> Path:
    return cfg.path_for("silver")


def write_table(table: pa.Table, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp, compression="zstd")
    tmp.replace(path)


def run(cfg: Config, argv: list[str]) -> int:
    from alchemy.albedo import readers

    ap = argparse.ArgumentParser(prog="alchemy albedo")
    ap.add_argument("-s", "--source", action="append", choices=["fsa", "companies_house"])
    args = ap.parse_args(argv)
    todo = args.source or ["fsa", "companies_house"]
    out = silver_dir(cfg)
    summary: dict[str, dict] = {}
    for src in todo:
        t0 = time.time()
        if src == "fsa":
            tables = {"fsa_establishments": readers.read_fsa(cfg)}
        else:
            tables = {"ch_companies": readers.read_companies_house(cfg)}
        for name, t in tables.items():
            write_table(t, out / f"{name}.parquet")
            summary[name] = {"rows": t.num_rows, "seconds": round(time.time() - t0, 2)}
            print(f"[albedo] {name}: {t.num_rows:,} rows -> {out / (name + '.parquet')} "
                  f"({time.time() - t0:.1f}s)")
    (out / "_albedo.json").write_text(json.dumps(summary, indent=2))
    return 0
