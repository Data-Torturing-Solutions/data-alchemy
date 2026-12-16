"""``alchemy export-worker-content``: write ``worker/content/activities.json`` from real pipeline output.

* match: none any more (the talk dropped the "same business?" game); ``match_items`` still builds them from
  real FSA / Companies House candidate pairs from ``data/silver/link_candidates.parquet``, with the
  hand label from ``tests/fixtures/link_labels.csv`` as the truth and the Splink probability as the matcher's
  answer. A curated list picks pairs that teach something (spelling drift, trading names, a company at a
  different address, a sister company at the same address); missing pairs are filled from the labels.
* assay: crowd guesses about the busiest registered office (Companies House), from ``data/gold``.
* polls: audience questions (no statistics in them).
* slide: the deck slide that shows each activity (from ``deck/slides.md``), or null for spares, so the admin
  console can say where each one is used.

Nothing is invented: if an input is missing the command fails instead of writing placeholders.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import re

import duckdb

from alchemy.config import Config

LABELS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "link_labels.csv"
DECK = Path(__file__).resolve().parents[2] / "deck" / "slides.md"


def deck_slides(md: str) -> dict[str, int]:
    """``"poll:<id>"`` / ``"assay:<id>"`` -> slide number, from the ``<PollFallback id=...>`` style tags in the deck.

    Slidev rules: the headmatter belongs to slide 1; every later ``---`` line starts a slide, unless it closes the
    frontmatter block that the previous ``---`` opened (YAML lines only, possibly none)."""
    lines = md.splitlines()
    seps, fence = [], False
    for i, line in enumerate(lines):
        if line.startswith("```"):
            fence = not fence
        elif not fence and line.strip() == "---":
            seps.append(i)

    def frontmatter(block: list[str]) -> bool:
        return all(not x.strip() or re.match(r"^[A-Za-z_][\w-]*:|^\s", x) for x in block)

    starts, k = [0], 2
    while k < len(seps):
        starts.append(seps[k])
        k += 2 if k + 1 < len(seps) and frontmatter(lines[seps[k] + 1:seps[k + 1]]) else 1
    out: dict[str, int] = {}
    for n, (a, b) in enumerate(zip(starts, starts[1:] + [len(lines)]), 1):
        for m in re.finditer(r'<(Poll|Assay|Match)Fallback id="([^"]+)"', "\n".join(lines[a:b])):
            out.setdefault(f"{m.group(1).lower()}:{m.group(2)}", n)
    return out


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
    {"id": "acquire", "question": "How do you usually get open data into your pipeline?",
     "options": ["Bulk download files", "Call an API per record", "Scrape web pages", "Someone emails a spreadsheet",
                 "We don't use open data"]},
    {"id": "assay-fails", "question": "Your link recall drops below the bar you set. What do you do?",
     "options": ["Lower the bar until it passes", "Label more pairs and find out why",
                 "Lower the match threshold and ship", "Ship anyway with a caveat"]},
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
    """Crowd guesses about the busiest registered office in the area, from ``mart_registered_offices``."""
    gold, silver = cfg.path_for("gold"), cfg.path_for("silver")
    area = cfg.get("area.name")
    top = con.execute(f"""select postcode, companies, active_companies, line1_spellings, most_common_line1
        from read_parquet('{gold / "mart_registered_offices.parquet"}') order by office_rank limit 1""").fetchall()
    if not top:
        raise RuntimeError("mart_registered_offices is empty; run `make replay`")
    pc, n, active, spellings, line1 = top[0]
    town = con.execute(f"""select mode(post_town) from read_parquet('{silver / "ch_companies.parquet"}')
        where postcode = ?""", [pc]).fetchone()[0]
    # how many distinct first lines remain once case, punctuation and spacing are ignored
    squashed = con.execute(f"""select count(distinct trim(regexp_replace(upper(address_line1), '[^A-Z0-9]+', ' ', 'g')))
        from read_parquet('{silver / "ch_companies.parquet"}') where postcode = ?""", [pc]).fetchone()[0]
    try:
        product = json.loads((cfg.snapshot_dir / "SNAPSHOT.json").read_text())["sources"]["companies_house"]["summary"]["product_date"]
    except (OSError, KeyError, ValueError, TypeError):
        product = None
    src = "Companies House, Free Company Data Product (BasicCompanyData" + (f", {product})" if product else ")")
    url = "https://download.companieshouse.gov.uk/en_output.html"
    where = f"{line1.title()}, {(town or '').title()} {pc}".replace(" ,", ",")
    return [{
        "id": "a1",
        "question": f"The busiest registered office in {area} is one building: {where}. "
                    "How many companies give it as their registered address?",
        "unit": "companies",
        "official": {"value": int(n), "source": f"{src}, registered office postcode {pc}", "url": url},
        "pipeline": {"value": int(active), "note": "of which still Active; the rest are being struck off, in liquidation "
                     "or similar"},
        "min": 0, "max": int(round(n * 2, -3)),
    }, {
        "id": "a2",
        "question": f"Those {n:,} companies all mean the same building. In how many different ways is the first "
                    "line of its address written?",
        "unit": "spellings",
        "official": {"value": int(spellings), "source": f"{src}: distinct RegAddress.AddressLine1 at {pc}", "url": url},
        "pipeline": {"value": int(squashed), "note": "still distinct after ignoring case, punctuation and spacing: "
                     "unit numbers, house names and typos survive. Match on postcode + building, not on text"},
        "min": 0, "max": 1000,
    }]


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
                  "licensed under the Open Government Licence v3.0 (FSA, Companies House).",
        "polls": POLLS,
        "match": [],  # the deck no longer plays the match game; match_items(con, silver, threshold) builds them
        "assay": assay_items(con, cfg),
    }
    slides = deck_slides(DECK.read_text(encoding="utf-8")) if DECK.exists() else {}
    for kind, key in (("poll", "polls"), ("match", "match"), ("assay", "assay")):
        doc[key] = [{**item, "slide": slides.get(f"{kind}:{item['id']}")} for item in doc[key]]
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
