"""``alchemy export-worker-content``: write ``worker/content/activities.json`` from real pipeline output.

* match: real FSA / Companies House candidate pairs from ``data/silver/link_candidates.parquet``, with the
  hand label from ``tests/fixtures/link_labels.csv`` as the truth and the Splink probability as the matcher's
  answer. A curated list picks pairs that teach something (spelling drift, trading names, a company at a
  different address, a sister company at the same address); missing pairs are filled from the labels.
* assay: official figures (ONS, MoJ) next to the pipeline's own numbers, from ``data/gold``.
* polls: audience questions (no statistics in them).

Nothing is invented: if an input is missing the command fails instead of writing placeholders.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from alchemy.config import Config

LABELS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "link_labels.csv"

# (fhrsid, company_number, why it is in the game)
CURATED = [
    ("918753", "13832480", "spacing and 'The' differ, same address"),
    ("976549", "01820911", "Companies House writes the name as 'GRAND HOTEL SWANAGE LIMITED(THE)'"),
    ("1352186", "07766909", "same shop address, but this is the group's distribution company"),
    ("1844714", "04049890", "'Wine and' vs 'WINES &', and the company is registered at a home address"),
    ("583427", "08187743", "trading name vs company name at the same address"),
    ("995483", "02853012", "a charity and its trading subsidiary share a name and address"),
    ("342542", "12237439", "exact name, but registered office in another town"),
    ("342264", "16037841", "same address, a related company, not the one that runs the takeaway"),
]

POLLS = [
    {"id": "messy-format", "question": "Which messy source format costs you the most time?",
     "options": ["Spreadsheets with merged headers", "HTML tables that change shape", "PDFs",
                 "Free-text names and addresses", "APIs that paginate and rate-limit"]},
    {"id": "stack", "question": "Where does your team's analytical data live today?",
     "options": ["Cloud warehouse", "Spreadsheets", "Files + DuckDB / pandas", "A database we run ourselves",
                 "Not sure"]},
    {"id": "threshold", "question": "A matcher links food businesses to companies. Which do you ship?",
     "options": ["Precision first: only near-certain links", "Recall first: catch most links, accept some errors",
                 "Every link reviewed by a person", "Don't link at all"]},
    {"id": "assay-fails", "question": "Your numbers disagree with the official statistics by 12%. What do you do?",
     "options": ["Widen the tolerance until it passes", "Find and explain the definitional gap",
                 "Publish anyway with a caveat", "Assume the official figure is wrong"]},
]


def _labels() -> dict[tuple[str, str], dict[str, str]]:
    with LABELS.open(newline="", encoding="utf-8") as f:
        return {(r["fhrsid"], r["company_number"]): r for r in csv.DictReader(f) if r["label"] in ("same", "different")}


def _text(name: str | None, address: str | None, postcode: str | None) -> str:
    parts = [p.strip() for p in (name, address, postcode) if p and p.strip()]
    return ", ".join(parts)


def match_items(con: duckdb.DuckDBPyConnection, silver: Path, threshold: float, n: int = 8) -> list[dict[str, Any]]:
    labels = _labels()
    rows = con.execute(f"""select fhrsid, company_number, match_probability, match_reason, accepted,
            fsa_business_name, fsa_address, fsa_postcode, ch_company_name, ch_address, ch_postcode, ch_company_status
        from read_parquet('{silver / "link_candidates.parquet"}')""").fetchall()
    cand = {(r[0], r[1]): r for r in rows}
    chosen: list[tuple[tuple[str, str], str]] = [((f, c), why) for f, c, why in CURATED if (f, c) in cand and (f, c) in labels]
    if len(chosen) < n:  # snapshot changed: fill with the most instructive labelled pairs
        have = {k for k, _ in chosen}
        extra = sorted((k for k in labels if k in cand and k not in have),
                       key=lambda k: -abs((cand[k][2] or 0) - (1.0 if labels[k]["label"] == "different" else 0.0)))
        chosen += [(k, "") for k in extra[: n - len(chosen)]]
    out = []
    for i, (k, why) in enumerate(chosen[:n], 1):
        r, lab = cand[k], labels[k]
        p = round(float(r[2] or 0.0), 3)
        truth = lab["label"]
        verdict = "linked" if r[4] else "not linked"
        right_or_wrong = ("got it right" if (p >= threshold) == (truth == "same") else "got it wrong")
        expl = (f"{why[0].upper() + why[1:] if why else 'Labelled pair'}. Matcher evidence: {r[3]}. "
                f"Probability {p:.3f} against a threshold of {threshold}: the matcher {right_or_wrong}"
                + (" (" + verdict + " in the pipeline, which keeps one best company per establishment and drops ties)"
                   if (p >= threshold) != bool(r[4]) else "")
                + f". Hand label: {truth}" + (f" ({lab['note']})" if lab.get("note") else "") + ".")
        out.append({
            "id": f"m{i}",
            "left": {"source": "Food Standards Agency (FHRS)", "text": _text(r[5], r[6], r[7])},
            "right": {"source": "Companies House", "text": _text(r[8], r[9], r[10])},
            "truth": truth,
            "matcher_probability": p,
            "explanation": expl,
        })
    return out


def assay_items(con: duckdb.DuckDBPyConnection, cfg: Config) -> list[dict[str, Any]]:
    gold = cfg.path_for("gold")
    ons_url = cfg.get("assay.ons_url")
    moj_url = cfg.get("assay.moj_url")
    rows = {r[0]: r for r in con.execute(f"""select comparison_group, ons_count, police_uk_aligned, period_start, period_end
        from read_parquet('{gold / "assay_police_vs_ons.parquet"}')""").fetchall()}
    ons_total, pipe_total, start, end = rows["total"][1:5]
    period = f"year ending {end:%B %Y}"
    area = cfg.get("area.name")
    items = [{
        "id": "a1",
        "question": f"How many crimes did police record in {area} in the {period} (excluding fraud)?",
        "unit": "crimes",
        "official": {"value": int(ons_total), "source": f"ONS police recorded crime, Police Force Area tables, Table P1, {period}",
                     "url": ons_url},
        "pipeline": {"value": int(pipe_total), "note": f"police.uk street-level crimes {start:%b %Y} to {end:%b %Y}, "
                     "anti-social behaviour removed, categories mapped to ONS groups"},
        "min": 0, "max": int(round(ons_total * 2, -4)),
    }]
    if "shoplifting" in rows:
        r = rows["shoplifting"]
        items.append({
            "id": "a2",
            "question": f"How many shoplifting offences did police record in {area} in the {period}?",
            "unit": "offences",
            "official": {"value": int(r[1]), "source": f"ONS police recorded crime, Police Force Area tables, Table P1, {period}",
                         "url": ons_url},
            "pipeline": {"value": int(r[2]), "note": "police.uk crimes in category 'shoplifting' over the same 12 months"},
            "min": 0, "max": int(round(r[1] * 2, -3)),
        })
    moj = con.execute(f"""select offences, year_label, period_end from read_parquet('{gold / "mart_moj_knife_by_pfa.parquet"}')
        where area_key = lower('{cfg.source("moj").get("pfa_name", area)}') and offences is not null
        order by period_end desc limit 1""").fetchall()
    if moj and "possession_of_weapons" in rows:
        off, _, pend = moj[0]
        items.append({
            "id": "a3",
            "question": f"How many knife or offensive weapon offences in {area} ended in a caution or sentence "
                        f"in the year ending {pend:%B %Y}?",
            "unit": "offences",
            "official": {"value": int(off), "source": "Ministry of Justice, Knife and Offensive Weapon Sentencing "
                         f"Statistics, Table 4, year ending {pend:%B %Y}", "url": moj_url},
            "pipeline": {"value": int(rows["possession_of_weapons"][2]),
                         "note": "police.uk 'possession-of-weapons' crimes recorded in the ONS year. A different measure: "
                                 "recorded crimes, not cautions and sentences, and it covers all weapons"},
            "min": 0, "max": 1000,
        })
    return items


def build(cfg: Config) -> dict[str, Any]:
    silver = cfg.path_for("silver")
    con = duckdb.connect()
    try:
        threshold = float(json.loads((silver / "_citrinitas.json").read_text())["links"]["threshold"])
    except (OSError, KeyError, ValueError):
        threshold = float(cfg.get("citrinitas.threshold", 0.5))
    doc = {
        "version": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "area": cfg.get("area.name"),
        "notice": "Generated by `alchemy export-worker-content` from the pipeline. Contains public sector information "
                  "licensed under the Open Government Licence v3.0 (FSA, Companies House, police.uk, ONS, MoJ).",
        "polls": POLLS,
        "match": match_items(con, silver, threshold),
        "assay": assay_items(con, cfg),
    }
    con.close()
    return doc


def run(cfg: Config, argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="alchemy export-worker-content")
    ap.add_argument("--out", default="worker/content/activities.json")
    args = ap.parse_args(argv)
    doc = build(cfg)
    out = cfg.root / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    # Keep the file byte-identical when only the timestamp would change, so a rehearsal
    # `make replay` does not leave a timestamp-only diff in the committed content.
    try:
        old = json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = None
    if isinstance(old, dict) and {k: v for k, v in old.items() if k != "generated_at"} == \
            {k: v for k, v in doc.items() if k != "generated_at"}:
        print(f"[export] {out}: unchanged ({len(doc['polls'])} polls, {len(doc['match'])} match pairs, "
              f"{len(doc['assay'])} assay items); not rewritten")
        return 0
    tmp = out.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"[export] {out}: {len(doc['polls'])} polls, {len(doc['match'])} match pairs, {len(doc['assay'])} assay items")
    return 0
