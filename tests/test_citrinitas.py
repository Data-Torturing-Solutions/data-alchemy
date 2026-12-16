"""Dedupe, clustering, match reasons and the evaluation maths."""

import csv
import gzip
import json
from collections import Counter
from itertools import product

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from alchemy.albedo.dates import to_date
from alchemy.albedo.readers import POLICE_SCHEMA
from alchemy.citrinitas import police
from alchemy.citrinitas.cluster import clusters
from alchemy.citrinitas.evaluate import SWEEP_THRESHOLDS, LABELS, band_estimate, load_labels, metrics, sweep
from alchemy.citrinitas.link import NAME_REASON, POSTCODE_REASON, _reason_sql, reason

from conftest import snapshot_file


def _rows(path, neighbourhood):
    out = []
    for c in json.loads(gzip.open(path).read()):
        loc = c.get("location") or {}
        out.append({"crime_id": int(c["id"]), "persistent_id": c.get("persistent_id") or None,
                    "month": to_date(c["month"]), "category": c["category"],
                    "has_location": True, "neighbourhood": neighbourhood, "source_file": path.name,
                    "latitude": float(loc["latitude"]) if loc.get("latitude") else None})
    return out


def test_police_dedupe_on_real_rows(tmp_path):
    """Real police.uk rows; the same file landed twice simulates two overlapping neighbourhood polygons."""
    f = snapshot_file("police/*/crimes-street_2026-02_55.DU3003.json.gz")
    a = _rows(f, "DU3003")
    b = _rows(f, "DU3003-overlap")[:5]
    landed = a + b
    t = pa.Table.from_pylist(landed, schema=pa.schema([POLICE_SCHEMA.field(n) for n in landed[0]]))
    p = tmp_path / "landed.parquet"
    pq.write_table(t, p)
    con = duckdb.connect()
    s = police.dedupe(con, str(p))
    assert s["landed_rows"] == len(a) + 5
    assert s["unique_crimes"] == len({r["crime_id"] for r in a})
    assert s["duplicate_rows_removed"] == 5
    assert s["crimes_seen_in_more_than_one_call"] == 5
    n = con.execute("select max(n_landed), count(*) - count(distinct crime_id) from police_crimes").fetchone()
    assert n == (2, 0)
    # rows with a shared persistent_id in a month are flagged, not removed
    shared = Counter((r["persistent_id"], r["month"]) for r in a if r["persistent_id"])
    expected = sum(v for v in shared.values() if v > 1)
    assert s["rows_sharing_persistent_id_same_month"] == expected


def test_clusters_transitive():
    recs = [("fsa", "1"), ("fsa", "2"), ("fsa", "3"), ("companies_house", "C1")]
    links = [("fsa", "1", "companies_house", "C1"), ("fsa", "2", "companies_house", "C1")]
    out = clusters(recs, links)
    by = {(r["source"], r["record_id"]): r for r in out}
    assert by[("fsa", "1")]["cluster_id"] == by[("fsa", "2")]["cluster_id"] == "CH-C1"
    assert by[("fsa", "1")]["cluster_size"] == 3
    assert by[("fsa", "3")] == {"cluster_id": "FSA-3", "source": "fsa", "record_id": "3", "cluster_size": 1}


def test_reason_sql_matches_python():
    con = duckdb.connect()
    combos = list(product([-1, *range(len(NAME_REASON))], [-1, *range(len(POSTCODE_REASON))], [-1, 0, 1]))
    con.execute("create table g (gamma_name int, gamma_postcode int, gamma_house_number int)")
    con.executemany("insert into g values (?, ?, ?)", combos)
    got = con.execute(f"select gamma_name, gamma_postcode, gamma_house_number, {_reason_sql()} from g").fetchall()
    for gn, gp, gh, text in got:
        assert text == reason(gn, gp, gh)


def test_metrics_and_sweep():
    labels = [{"fhrsid": "1", "company_number": "A", "label": "same"},
              {"fhrsid": "2", "company_number": "B", "label": "same"},
              {"fhrsid": "3", "company_number": "C", "label": "different"},
              {"fhrsid": "4", "company_number": "D", "label": "different"}]
    m = metrics(labels, {("1", "A"), ("3", "C")})
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5
    scored = {("1", "A"): 0.95, ("2", "B"): 0.6, ("3", "C"): 0.7}
    best = {"1": "A", "2": "B", "3": "C"}
    sw = {r["threshold"]: r for r in sweep(labels, scored, best, thresholds=(0.5, 0.9))}
    assert sw[0.5]["recall"] == 1.0 and sw[0.5]["precision"] == 2 / 3
    assert sw[0.9]["recall"] == 0.5 and sw[0.9]["precision"] == 1.0


def test_unsure_labels_counted_not_hidden():
    labels = [{"fhrsid": "1", "company_number": "A", "label": "same"},
              {"fhrsid": "2", "company_number": "B", "label": "unsure"},
              {"fhrsid": "3", "company_number": "C", "label": "unsure"}]
    m = metrics(labels, {("1", "A"), ("2", "B")})
    assert m["precision"] == 1.0 and m["labelled_pairs"] == 1
    assert (m["unsure"], m["predicted_unsure"]) == (2, 1)
    assert m["precision_unsure_as_wrong"] == 0.5


def test_sweep_covers_thresholds_below_the_default():
    assert min(SWEEP_THRESHOLDS) < 0.5 < max(SWEEP_THRESHOLDS)


def test_band_estimate_reweights_by_population():
    # band [0,0.5): 8 pairs, 2 labelled (1 same, 1 different), none predicted
    # band [0.5,1]: 2 pairs, both labelled same and predicted
    scored = {(str(i), "X"): 0.1 for i in range(8)} | {("a", "Y"): 0.9, ("b", "Y"): 0.95}
    labels = [{"fhrsid": "0", "company_number": "X", "label": "same"},
              {"fhrsid": "1", "company_number": "X", "label": "different"},
              {"fhrsid": "a", "company_number": "Y", "label": "same"},
              {"fhrsid": "b", "company_number": "Y", "label": "same"}]
    pred = {("a", "Y"), ("b", "Y")}
    plain = metrics(labels, pred)
    assert plain["recall"] == 2 / 3
    be = band_estimate(labels, scored, pred, bands=((0, 0.5), (0.5, 1.01)))
    assert be["estimated_true_pairs"] == 6.0          # 8 * 1/2 + 2 * 2/2
    assert be["weighted_recall"] == 2 / 6
    assert be["weighted_precision"] == 1.0


def test_label_file_is_well_formed():
    with open(LABELS, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert {"fhrsid", "company_number", "label", "split", "fsa_text", "ch_text"} <= set(rows[0])
    assert {r["label"] for r in rows} <= {"same", "different", "unsure"}
    assert {r["split"] for r in rows} <= {"dev", "holdout"}
    keys = [(r["fhrsid"], r["company_number"]) for r in rows]
    assert len(keys) == len(set(keys)), "duplicate labelled pair"
    labelled = load_labels()
    hold = [r for r in labelled if r["split"] == "holdout"]
    assert len(hold) >= 40 and {r["label"] for r in hold} == {"same", "different"}
