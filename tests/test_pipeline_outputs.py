"""Smoke tests over the outputs of `make replay` (skipped if it has not been run)."""

import json

import duckdb
import pytest

from conftest import need


@pytest.fixture(scope="module")
def con():
    return duckdb.connect()


def test_silver(cfg, con):
    s = cfg.path_for("silver")
    for name in ("police_crimes_landed", "police_crimes", "fsa_establishments", "ch_companies", "ons_prc",
                 "moj_table_4", "entity_links", "entity_clusters", "link_candidates"):
        need(s / f"{name}.parquet")
    q = lambda sql: con.execute(sql.replace("S/", f"{s}/")).fetchall()
    assert q("select count(*) = count(distinct crime_id) from 'S/police_crimes.parquet'") == [(True,)]
    assert q("select count(*) = count(distinct fhrsid) from 'S/fsa_establishments.parquet'") == [(True,)]
    assert q("select count(*) = count(distinct company_number) from 'S/ch_companies.parquet'") == [(True,)]
    # every link: one company per establishment, probability above the threshold, a reason
    meta = json.loads((s / "_citrinitas.json").read_text())
    t = meta["links"]["threshold"]
    assert q(f"""select count(*) = count(distinct left_id), min(match_probability) >= {t},
                 count(*) filter (where match_reason is null) from 'S/entity_links.parquet'""") == [(True, True, 0)]
    # every FSA establishment and every company sits in exactly one cluster
    assert q("""select count(*) = count(distinct (source, record_id)) from 'S/entity_clusters.parquet'""") == [(True,)]
    ev = meta["evaluation"]["holdout"]
    assert ev["precision"] is not None and ev["precision"] >= 0.9
    assert ev["recall"] is not None and ev["recall"] >= 0.6


def test_gold_and_warehouse(cfg, con):
    g = cfg.path_for("gold")
    meta = json.loads(need(g / "_rubedo.json").read_text())
    for mart, info in meta["iceberg"].items():
        n = con.execute(f"select count(*) from '{g}/{mart}.parquet'").fetchone()[0]
        assert n == info["rows"] == info["read_back"]["rows"] and info["read_back"]["ok"], mart
