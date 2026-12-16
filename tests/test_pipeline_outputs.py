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
    for name in ("fsa_establishments", "ch_companies", "entity_links", "entity_clusters", "link_candidates"):
        need(s / f"{name}.parquet")
    q = lambda sql: con.execute(sql.replace("S/", f"{s}/")).fetchall()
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


def test_registered_offices_head_and_tail(cfg, con):
    g, s = cfg.path_for("gold"), cfg.path_for("silver")
    need(g / "mart_registered_offices.parquet")
    rows = con.execute(f"""select postcode, companies, line1_spellings, office_rank, cumulative_share
        from '{g}/mart_registered_offices.parquet' order by office_rank""").fetchall()
    assert rows[0][3] == 1 and abs(rows[-1][4] - 1.0) < 1e-9          # ranks start at 1, shares reach 100%
    assert all(a[1] >= b[1] for a, b in zip(rows, rows[1:]))          # busiest first
    assert all(1 <= r[2] <= r[1] for r in rows)                      # spellings never exceed companies
    valid = con.execute(f"select count(*) from '{s}/ch_companies.parquet' where postcode_valid").fetchone()[0]
    assert sum(r[1] for r in rows) == valid
