"""Assay exit codes and the worker content export. These read data/silver + data/gold from `make replay`
and skip if those are missing."""

import json
import re

import pytest

from alchemy import assay, export_worker_content
from alchemy.assay.checks import _within, pct

from conftest import cfg_with, need


def test_tolerance_helpers():
    assert pct(5138, 5163) == pytest.approx(-0.48, abs=1e-9)
    assert _within(5138, 5163, 0.5)
    assert not _within(5138, 5163, 0.4)


@pytest.fixture()
def built(cfg):
    need(cfg.path_for("gold") / "mart_registered_offices.parquet")
    need(cfg.path_for("silver") / "link_candidates.parquet")
    return cfg


def test_assay_passes_and_writes_reports(built, tmp_path, monkeypatch):
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    c = cfg_with(built, **{"paths.reports": str(tmp_path)})
    assert assay.run(c, []) == 0
    data = json.loads((tmp_path / "assay.json").read_text())
    assert data["verdict"]["passed"] is True
    ids = {ch["id"]: ch for ch in data["checks"]}
    for cid in ("ch_rows_match_filter", "registered_offices_add_up", "link_precision_holdout", "link_recall_holdout"):
        assert ids[cid]["status"] == "pass" and ids[cid]["severity"] == "error", cid
    assert any(k.startswith("fsa_count_") for k in ids)
    off = data["offices"]
    assert off["head"][0]["companies"] >= off["head"][1]["companies"] and off["single_company_postcodes"] > 0
    md = (tmp_path / "assay.md").read_text(encoding="utf-8")
    assert "Open Government Licence v3.0" in md and "## Where the companies are" in md


def test_assay_fails_hard_then_soft(built, tmp_path, monkeypatch):
    c = cfg_with(built, **{"paths.reports": str(tmp_path), "assay.min_link_recall": 0.99})
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    assert assay.run(c, []) == 1
    assert json.loads((tmp_path / "assay.json").read_text())["verdict"]["failed_errors"] == ["link_recall_holdout"]
    monkeypatch.setenv("ASSAY_SOFT", "1")
    assert assay.run(c, []) == 0


ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def test_export_schema(built):
    d = export_worker_content.build(built)
    assert d["version"] == 1 and d.get("sample", False) is False
    assert re.match(r"\d{4}-\d\d-\d\dT", d["generated_at"]) and d["area"] == built.get("area.name")
    assert len(d["polls"]) == 5
    for p in d["polls"]:
        assert ID.match(p["id"]) and p["question"] and 2 <= len(p["options"]) <= 8
    assert d["match"] == []  # the talk no longer plays the match game
    # each activity says which deck slide shows it (admin console); the rest are spares
    slides = {f"{k}:{x['id']}": x["slide"] for k, key in (("poll", "polls"), ("assay", "assay")) for x in d[key]}
    assert slides["poll:messy-format"] and slides["assay:a2"] and slides["assay:a1"] is None
    assert len(d["assay"]) == 2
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
    """Counts and dates come from what was landed, so they follow a new snapshot or area."""
    monkeypatch.delenv("ASSAY_SOFT", raising=False)
    c = cfg_with(built, **{"paths.reports": str(tmp_path)})
    assert assay.run(c, []) == 0
    data = json.loads((tmp_path / "assay.json").read_text())
    prov = data["provenance"]
    snap = json.loads((built.snapshot_dir / "SNAPSHOT.json").read_text())["sources"]
    assert prov["ch_product_date"] == snap["companies_house"]["summary"]["product_date"]
    assert prov["ch_rows_kept"] == snap["companies_house"]["summary"]["rows_kept"]
    names = {a["name"] for a in snap["fsa"]["summary"]["authorities"]}
    assert {a["name"] for a in prov["fsa_authorities"]} == names
    md = (tmp_path / "assay.md").read_text(encoding="utf-8")
    assert all(n in md for n in names) and prov["ch_product_date"] in md


def test_export_does_not_rewrite_when_only_timestamp_would_change(built, tmp_path):
    out = tmp_path / "act.json"
    assert export_worker_content.run(built, ["--out", str(out)]) == 0
    first = out.read_bytes()
    assert export_worker_content.run(built, ["--out", str(out)]) == 0
    assert out.read_bytes() == first


def test_deck_slides_counts_like_slidev():
    """Headmatter is slide 1; an empty `---`/`---` frontmatter is not a slide; `---` inside code fences is ignored."""
    from alchemy.export_worker_content import deck_slides
    md = "\n".join(["---", "theme: x", "---", "# one", "---", "layout: a", "---", "# two", "```", "---", "```",
                     "---", "---", "# three", '<PollFallback id="p" />', "---", "# four", '<AssayFallback id="a" />'])
    assert deck_slides(md) == {"poll:p": 3, "assay:a": 4}
