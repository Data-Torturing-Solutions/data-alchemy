"""Clustering, match reasons and the evaluation maths."""

import csv
from itertools import product

import duckdb

from alchemy.citrinitas.cluster import clusters
from alchemy.citrinitas.evaluate import SWEEP_THRESHOLDS, LABELS, band_estimate, load_labels, metrics, sweep
from alchemy.citrinitas.link import NAME_REASON, POSTCODE_REASON, _reason_sql, reason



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
