"""Citrinitas: dedupe and link records across sources that share no common identifier.

``alchemy citrinitas [--threshold P]`` reads silver Parquet and writes to ``data/silver/``:

* ``police_crimes``       one row per police.uk crime id (deduplicated from ``police_crimes_landed``)
* ``link_candidates``     every scored FSA x Companies House pair (p >= 0.001) with names, for review
* ``entity_links``        accepted links ``(left_source, left_id, right_source, right_id,
                          match_probability, match_weight, match_reason)``
* ``entity_clusters``     ``(cluster_id, source, record_id, cluster_size)`` for every FSA and CH record
* ``_citrinitas.json``    dedupe stats, model parameters, precision/recall on the labelled pairs
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import duckdb
import pyarrow as pa

from alchemy.config import Config


def _threshold(cfg: Config) -> float:
    return float(cfg.get("citrinitas.threshold", 0.9))


def run(cfg: Config, argv: list[str]) -> int:
    from alchemy.albedo import write_table
    from alchemy.citrinitas import cluster, evaluate, link, police

    ap = argparse.ArgumentParser(prog="alchemy citrinitas")
    ap.add_argument("--threshold", type=float, default=None, help="link threshold (default alchemy.toml)")
    args = ap.parse_args(argv)
    threshold = args.threshold if args.threshold is not None else _threshold(cfg)

    silver = cfg.path_for("silver")
    t0 = time.time()
    con = duckdb.connect()
    con.execute(f"set threads = {int(cfg.get('citrinitas.threads', 2))}")
    report: dict[str, Any] = {}

    # 1. police dedupe
    report["police_dedupe"] = police.dedupe(con, str(silver / "police_crimes_landed.parquet"))
    copy_to_parquet(con, "select * from police_crimes order by month, crime_id", silver / "police_crimes.parquet")
    pd_ = report["police_dedupe"]
    print(f"[citrinitas] police: {pd_['landed_rows']:,} landed rows -> {pd_['unique_crimes']:,} unique crimes "
          f"({pd_['duplicate_rows_removed']:,} duplicate rows from overlapping polygons removed; "
          f"{pd_['rows_sharing_persistent_id_same_month']:,} rows share a persistent_id in the same month: kept, flagged)")

    # 2. FSA <-> Companies House
    t1 = time.time()
    link.prepare(con, str(silver / "fsa_establishments.parquet"), str(silver / "ch_companies.parquet"))
    report["model"] = link.score(con, u_max_pairs=float(cfg.get("citrinitas.u_max_pairs", 2e6)))
    report["links"] = link.select_links(con, threshold)
    report["links"]["seconds"] = round(time.time() - t1, 1)
    print(f"[citrinitas] fsa->companies_house: {report['model']['scored_pairs']:,} scored pairs, "
          f"{report['links']['links']:,} links at p >= {threshold} "
          f"({report['links']['companies_linked']:,} companies; {time.time() - t1:.1f}s)")

    con.execute(f"""
        create or replace table link_candidates as
        select s.fhrsid, s.company_number, s.match_probability, s.match_weight,
               {link._reason_sql()} as match_reason,
               s.fsa_name_candidate, s.ch_name_norm,
               f.business_name as fsa_business_name, f.address as fsa_address, f.postcode as fsa_postcode,
               f.business_type as fsa_business_type,
               c.company_name as ch_company_name, c.address as ch_address, c.postcode as ch_postcode,
               c.company_status as ch_company_status,
               (l.fhrsid is not null) as accepted
        from link_scored s
        join read_parquet('{silver / "fsa_establishments.parquet"}') f on f.fhrsid::varchar = s.fhrsid
        join read_parquet('{silver / "ch_companies.parquet"}') c on c.company_number = s.company_number
        left join links l on l.fhrsid = s.fhrsid and l.company_number = s.company_number
        order by s.match_probability desc, s.fhrsid, s.company_number
    """)
    _write(con, "link_candidates", silver)
    con.execute("""
        create or replace table entity_links as
        select 'fsa' as left_source, fhrsid as left_id, 'companies_house' as right_source,
               company_number as right_id, match_probability, match_weight, match_reason
        from links order by left_id
    """)
    _write(con, "entity_links", silver)

    # 3. clusters
    records = [("fsa", str(r[0])) for r in con.execute(
        f"select fhrsid from read_parquet('{silver / 'fsa_establishments.parquet'}')").fetchall()]
    records += [("companies_house", r[0]) for r in con.execute(
        f"select company_number from read_parquet('{silver / 'ch_companies.parquet'}')").fetchall()]
    lk = con.execute("select left_source, left_id, right_source, right_id from entity_links").fetchall()
    rows = cluster.clusters(records, lk)
    write_table(pa.Table.from_pylist(rows, schema=pa.schema([
        ("cluster_id", pa.string()), ("source", pa.string()), ("record_id", pa.string()),
        ("cluster_size", pa.int64())])), silver / "entity_clusters.parquet")
    multi = {r["cluster_id"] for r in rows if r["cluster_size"] > 1}
    report["clusters"] = {"records": len(rows), "clusters": len({r["cluster_id"] for r in rows}),
                          "multi_record_clusters": len(multi),
                          "largest_cluster": max((r["cluster_size"] for r in rows), default=0)}

    # 4. evaluation against hand-labelled pairs (see evaluate.py for how to read these numbers)
    labels = evaluate.load_labels(include_unsure=True)
    predicted = {(r[0], r[1]) for r in con.execute("select fhrsid, company_number from links").fetchall()}
    scored = {(r[0], r[1]): r[2] for r in con.execute(
        "select fhrsid, company_number, match_probability from link_scored").fetchall()}
    # best company per establishment; ties at the top are left unlinked (as in select_links)
    best = {r[0]: r[1] for r in con.execute("""
        select fhrsid, company_number from (
          select fhrsid, company_number, count(*) over (partition by fhrsid, match_weight) as ties,
                 row_number() over (partition by fhrsid order by match_weight desc, company_number) as rk
          from link_scored) where rk = 1 and ties = 1""").fetchall()}
    if labels:
        report["evaluation"] = {}
        for split in ("holdout", "dev", "all"):
            sub = [r for r in labels if split == "all" or r.get("split") == split]
            report["evaluation"][split] = evaluate.metrics(sub, predicted) | {"threshold": threshold}
        report["evaluation_weighted"] = evaluate.band_estimate(labels, scored, predicted) | {"threshold": threshold}
        report["evaluation_sweep"] = evaluate.sweep(
            [r for r in labels if r.get("split") == "holdout"], scored, best, weight_labels=labels)
        report["evaluation_sweep_dev"] = evaluate.sweep(
            [r for r in labels if r.get("split") == "dev"], scored, best)
        fmt = lambda x: "n/a" if x is None else f"{x:.3f}"  # noqa: E731
        for split in ("holdout", "dev"):
            ev = report["evaluation"][split]
            print(f"[citrinitas] {split} labels ({ev['labelled_pairs']} pairs, {ev['unsure']} 'unsure' excluded) "
                  f"at p >= {threshold}: precision {fmt(ev['precision'])} "
                  f"({fmt(ev['precision_unsure_as_wrong'])} if the {ev['predicted_unsure']} accepted 'unsure' "
                  f"are wrong), recall {fmt(ev['recall'])} (tp {ev['tp']}, fp {ev['fp']}, fn {ev['fn']}, tn {ev['tn']})")
        w = report["evaluation_weighted"]
        print(f"[citrinitas] labels are score-stratified; re-weighted by candidate population per band: "
              f"recall ~{fmt(w['weighted_recall'])}, precision ~{fmt(w['weighted_precision'])} "
              f"(blocking recall not measured)")
    else:
        print("[citrinitas] no labelled pairs found (tests/fixtures/link_labels.csv); skipping evaluation")
    report["seconds"] = round(time.time() - t0, 1)
    (silver / "_citrinitas.json").write_text(json.dumps(report, indent=2, default=str))
    print(f"[citrinitas] done in {report['seconds']}s")
    return 0


def copy_to_parquet(con: duckdb.DuckDBPyConnection, query: str, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    con.execute(f"copy ({query}) to '{tmp}' (format parquet, compression zstd)").fetchall()
    tmp.replace(path)


def _write(con: duckdb.DuckDBPyConnection, table: str, silver: Path) -> None:
    copy_to_parquet(con, f"select * from {table}", silver / f"{table}.parquet")
