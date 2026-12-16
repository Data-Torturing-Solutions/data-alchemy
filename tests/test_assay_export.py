"""Assay exit codes and the worker content export. These read data/silver + data/gold from `make replay`
and skip if those are missing."""

import json
import re

import pytest

from alchemy import assay, export_worker_content
from alchemy.assay.checks import _within, pct

from conftest import cfg_with, need


def test_tolerance_helpers():
    assert pct(41444, 46919) == pytest.approx(-11.669, abs=1e-3)
    assert _within(41444, 46919, 15.0)
    assert not _within(41444, 46919, 10.0)


@pytest.fixture()
def built(cfg):
    need(cfg.path_for("gold") / "assay_police_vs_ons.parquet")
    need(cfg.path_for("silver") / "link_candidates.parquet")
    return cfg


def test_assay_passes_and_writes_reports(built, tmp_path, monkeypatch):
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    c = cfg_with(built, **{"paths.reports": str(tmp_path)})
    assert assay.run(c, []) == 0
    data = json.loads((tmp_path / "assay.json").read_text())
    assert data["verdict"]["passed"] is True
    ids = {ch["id"]: ch for ch in data["checks"]}
    assert ids["aligned_total"]["status"] == "pass"
    assert ids["naive_total"]["status"] == "fail" and ids["naive_total"]["severity"] == "info"
    steps = [s["value"] for s in data["reconciliation"]]
    assert steps[0] + steps[1] + steps[2] == steps[3]          # the waterfall adds up
    assert steps[3] - steps[4] == steps[5]
    md = (tmp_path / "assay.md").read_text()
    assert "Open Government Licence v3.0" in md and "## Reconciliation" in md


def test_assay_fails_hard_then_soft(built, tmp_path, monkeypatch):
    c = cfg_with(built, **{"paths.reports": str(tmp_path), "assay.aligned_total_tolerance_pct": 1.0})
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    assert assay.run(c, []) == 1
    assert json.loads((tmp_path / "assay.json").read_text())["verdict"]["failed_errors"] == ["aligned_total"]
    monkeypatch.setenv("ASSAY_SOFT", "1")
    assert assay.run(c, []) == 0


ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def test_export_schema(built):
    d = export_worker_content.build(built)
    assert d["version"] == 1 and d.get("sample", False) is False
    assert re.match(r"\d{4}-\d\d-\d\dT", d["generated_at"]) and d["area"] == built.get("area.name")
    assert len(d["polls"]) == 4
    for p in d["polls"]:
        assert ID.match(p["id"]) and p["question"] and 2 <= len(p["options"]) <= 8
    assert 6 <= len(d["match"]) <= 10
    truths = {m["truth"] for m in d["match"]}
    assert truths == {"same", "different"}
    for m in d["match"]:
        assert ID.match(m["id"]) and m["left"]["text"] and m["right"]["text"] and m["explanation"]
        assert 0.0 <= m["matcher_probability"] <= 1.0
    assert len(d["assay"]) == 3
    for a in d["assay"]:
        assert ID.match(a["id"]) and a["unit"] and a["official"]["url"].startswith("https://")
        assert a["min"] < a["official"]["value"] < a["max"] and a["min"] < a["pipeline"]["value"] < a["max"]
        assert a["official"]["source"] and a["pipeline"]["note"]


def test_assay_without_pipeline_output_says_run_replay(cfg, tmp_path, capsys):
    c = cfg_with(cfg, **{"paths.silver": str(tmp_path / "silver"), "paths.gold": str(tmp_path / "gold"),
                         "paths.reports": str(tmp_path / "reports")})
    assert assay.run(c, []) == 2
    assert "run `make replay` first" in capsys.readouterr().out


def test_assay_report_quotes_landed_facts_not_literals(built, tmp_path, monkeypatch):
    """Months, periods and the force name come from the landed data, so they follow a new snapshot or area."""
    import duckdb
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    c = cfg_with(built, **{"paths.reports": str(tmp_path)})
    assert assay.run(c, []) == 0
    data = json.loads((tmp_path / "assay.json").read_text())
    prov = data["provenance"]
    months = duckdb.sql(f"select count(distinct month) from "
                        f"'{built.path_for('silver') / 'police_crimes_landed.parquet'}'").fetchall()[0][0]
    assert prov["months_landed"] == months
    assert f"({months} months" in data["reconciliation"][0]["step"]
    end = data["ons_period"][1]
    assert prov["ons_label"].startswith("year ending ") and end[:4] in prov["ons_label"]
    naive = next(ch for ch in data["checks"] if ch["id"] == "naive_total")
    assert f"mixes {months} months" in naive["explanation"]


def test_coverage_geometry():
    from alchemy.assay.coverage import point_in_poly, tiles
    sq = [(0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0)]
    assert point_in_poly(0.5, 0.5, sq) and not point_in_poly(1.5, 0.5, sq) and not point_in_poly(0.5, -0.1, sq)
    t = tiles([sq, [(2.0, 2.0), (2.0, 3.0), (3.0, 3.0)]], 3)
    assert len(t) == 9 and t[0][0] == (0.0, 0.0) and t[-1][2] == (3.0, 3.0)


def test_export_does_not_rewrite_when_only_timestamp_would_change(built, tmp_path):
    out = tmp_path / "act.json"
    assert export_worker_content.run(built, ["--out", str(out)]) == 0
    first = out.read_bytes()
    assert export_worker_content.run(built, ["--out", str(out)]) == 0
    assert out.read_bytes() == first
