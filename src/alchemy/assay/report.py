"""Write the assay as Markdown (for humans / the deck) and JSON (for machines / the worker)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from alchemy.assay.checks import Check

def documented_differences(prov: dict[str, Any]) -> list[tuple[str, str]]:
    nb = prov.get("neighbourhoods")
    polys = f"the {nb} neighbourhood polygons" if nb else "every neighbourhood polygon"
    return [
        ("Anti-social behaviour",
         "police.uk publishes ASB incidents alongside crimes (category `anti-social-behaviour`); they are not "
         "notifiable offences and are not in police recorded crime. Removed in the aligned comparison."),
        ("Fraud",
         "ONS sub-national figures exclude fraud (workbook note 2: fraud is recorded by Action Fraud, not by forces). "
         "police.uk street-level data has no fraud category either, so both sides exclude it."),
        ("Period",
         f"ONS reports a {prov['ons_label']}; police.uk is monthly. We landed {prov['months_landed']} months "
         f"({prov['first_month']} to {prov['last_month']}) and keep only the ones inside the ONS year."),
        ("Categories",
         "police.uk merges violence against the person and sexual offences into `violent-crime`; ONS reports them "
         "separately. ONS parent groups (e.g. 'Theft offences') would double count. The mapping is the dbt seed "
         "`police_category_map` / `ons_offence_groups`."),
        ("British Transport Police",
         "BTP is its own force on police.uk and its own row in ONS Table P1, so neither side's force figure includes it."),
        ("Location anonymisation",
         "police.uk moves each crime to a nearby anonymous map point. That changes where a crime is, not whether it "
         f"is counted, but a crime snapped outside {polys} we query would be missed. Crimes with "
         "no location are fetched separately (`crimes-no-location`) and included."),
    ]


def hypotheses(prov: dict[str, Any]) -> list[str]:
    nb = prov.get("neighbourhoods")
    polys = f"the {nb} neighbourhood polygons" if nb else "the neighbourhood polygons"
    return [
        "Timing and revisions: police.uk is published monthly from each force's extract, while the ONS figures come "
        "from Home Office data returns compiled later; crimes recorded or reclassified after the police.uk extract "
        "would appear only in ONS. (Plausible, not verified: we have no force-level extract to test it.)",
        _coverage_text(polys, prov.get("coverage_check")),
        "Offences per crime: ONS counts offences; police.uk publishes street-level crime records. Several offences in "
        "one incident could appear as one police.uk record. (Not verified.)",
    ]


def _coverage_text(polys: str, cc: dict[str, Any] | None) -> str:
    if not cc:
        return (f"Polygon coverage: we query {polys}; a crime snapped to a point outside all of them would be missed. "
                "(Testable, not yet tested: `make assay-coverage MONTH=YYYY-MM` re-fetches one month by rectangular "
                "tiles and compares ids.)")
    verdict = ("so gaps between polygons do not explain the difference for that month"
               if cc["inside_union_not_landed"] == 0 else "so polygon gaps explain part of the difference")
    return (f"Polygon coverage: we query {polys}. Tested for {cc['month']} (`make assay-coverage`, "
            f"{cc['checked_at'][:10]}): {cc['tiles']} rectangular tiles over the polygons' bounding box returned "
            f"{cc['tile_crimes']:,} crimes; {cc['inside_polygon_union']:,} lie inside the polygons and "
            f"{cc['inside_union_not_landed']:,} of those were missing from what we landed "
            f"({cc['landed_not_in_tiles']:,} landed crimes were not in the tiles), {verdict}. Crimes snapped "
            f"outside every polygon ({cc['outside_every_polygon']:,} tile crimes, some belonging to neighbouring "
            "forces) are not tested: whether any of them are this force's crimes is unverified. "
            "One month only.")


def sources(cfg_assay: dict[str, Any], prov: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [
        (f"police.uk street-level crime, {prov['force_name']}", "https://data.police.uk/",
         "Contains public sector information licensed under the Open Government Licence v3.0."),
        (f"ONS, Crime in England and Wales: Police Force Area data tables, {prov['ons_label']} (Tables P1, P2, P4, C2)",
         cfg_assay.get("ons_url") or
         "https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables",
         "Source: Office for National Statistics licensed under the Open Government Licence v3.0."),
        (f"Ministry of Justice, {prov['moj_publication']} ({prov['moj_table']})",
         cfg_assay.get("moj_url") or "https://www.gov.uk/government/collections/knife-and-offensive-weapon-sentencing-statistics",
         "Contains public sector information licensed under the Open Government Licence v3.0."),
    ]


WHEN_IT_FAILS = [
    "Do not tune the tolerance until it passes. Read which check failed and whether its severity is error or warn.",
    "Check your own pipeline first: a missing month (`police_months_cover_ons_year`), duplicate ids, a changed "
    "category mapping, a parser that read the wrong ONS table or edition.",
    "Then check the official source against itself (the `ons_*` and `moj_*` checks). Official tables can be "
    "inconsistent too: report it to the publisher, do not silently fix it.",
    "If the gap is real and explained, write the explanation down next to the tolerance in `alchemy.toml` "
    "(in the open, in version control) and keep the check.",
    "Publish the aligned comparison with its caveats, never the naive one.",
]

def _n(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, float) and not x.is_integer():
        return f"{x:,.2f}"
    return f"{int(x):,}"


def _p(x: Any) -> str:
    return "" if x is None else f"{x:+.1f}%"


def verdict(checks: list[Check]) -> dict[str, Any]:
    by = {sev: {"pass": 0, "fail": 0} for sev in ("error", "warn", "info")}
    for c in checks:
        by[c.severity][c.status] += 1
    return {"passed": by["error"]["fail"] == 0, "counts": by,
            "failed_errors": [c.id for c in checks if c.severity == "error" and c.status == "fail"],
            "failed_warnings": [c.id for c in checks if c.severity == "warn" and c.status == "fail"]}


def write(checks: list[Check], ctx: dict[str, Any], out_dir: Path, *, soft: bool,
          cfg_assay: dict[str, Any] | None = None) -> dict[str, Path]:
    prov = ctx["provenance"]
    DOCUMENTED_DIFFERENCES = documented_differences(prov)
    HYPOTHESES = hypotheses(prov)
    SOURCES = sources(cfg_assay or {}, prov)
    out_dir.mkdir(parents=True, exist_ok=True)
    v = verdict(checks)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    total = ctx["total"]
    ons_total = ctx["ons_total"]
    raw, per, al = total["raw_all_rows"], total["period_aligned"], total["police_uk_aligned"]
    waterfall = [
        {"step": f"every police.uk row landed ({prov['months_landed']} months, incl. anti-social behaviour and no-location crimes)", "value": raw},
        {"step": "minus months outside the ONS year", "value": per - raw},
        {"step": "minus anti-social behaviour (not recorded crime)", "value": al - per},
        {"step": "= police.uk, aligned to ONS definitions", "value": al},
        {"step": "ONS police recorded crime (excl. fraud)", "value": ons_total},
        {"step": "remaining gap (police.uk - ONS)", "value": al - ons_total},
    ]
    data = {"version": 1, "generated_at": now, "area": ctx["area"], "pfa_code": ctx["pfa_code"],
            "ons_period": ctx["ons_period"], "provenance": prov, "soft": soft, "verdict": v, "reconciliation": waterfall,
            "groups": ctx["groups"], "persistent_id_groups": ctx["persistent_id_groups"],
            "checks": [c.as_dict() for c in checks],
            "documented_differences": [{"topic": t, "text": x} for t, x in DOCUMENTED_DIFFERENCES],
            "hypotheses": HYPOTHESES, "sources": [{"title": t, "url": u, "attribution": a} for t, u, a in SOURCES]}
    jpath = out_dir / "assay.json"
    jpath.write_text(json.dumps(data, indent=2, default=str))

    L: list[str] = []
    status = "PASS" if v["passed"] else ("FAIL (soft: ASSAY_SOFT=1)" if soft else "FAIL")
    L += [f"# Assay: {ctx['area']} police.uk vs official statistics", "",
          f"Generated {now} by `alchemy assay`. Reference period: {ctx['ons_period'][0]} to {ctx['ons_period'][1]} "
          f"(ONS {prov['ons_label']}).", "",
          f"**Verdict: {status}.** Error checks: {v['counts']['error']['pass']} passed, "
          f"{v['counts']['error']['fail']} failed. Warnings: {v['counts']['warn']['fail']} of "
          f"{sum(v['counts']['warn'].values())} flagged. Info: {sum(v['counts']['info'].values())} shown for context.", ""]
    if v["failed_errors"]:
        L += ["Failed error checks: " + ", ".join(f"`{x}`" for x in v["failed_errors"]), ""]
    L += ["## Reconciliation: from the naive count to a like-for-like comparison", "",
          "| step | crimes |", "|---|---:|"]
    L += [f"| {w['step']} | {_n(w['value'])} |" for w in waterfall]
    L += ["", f"The aligned police.uk figure is {_p(100.0 * (al - ons_total) / ons_total)} against ONS. "
          f"Collapsing police.uk rows that share a `persistent_id` in the same month would remove a further "
          f"{ctx['persistent_id_groups']['would_remove']:,} rows ({ctx['persistent_id_groups']['groups']:,} groups); "
          "we keep them because ONS counts offences.", "",
          "## By offence group (aligned)", "",
          "| group | ONS offence groups | ONS | police.uk | difference | % |", "|---|---|---:|---:|---:|---:|"]
    for r in sorted(ctx["groups"], key=lambda r: -r["ons_count"]):
        L.append(f"| {r['comparison_group']} | {r['ons_offence_groups']} | {_n(r['ons_count'])} | "
                 f"{_n(r['police_uk_aligned'])} | {_n(r['difference'])} | {_p(r['pct_difference'])} |")
    L += ["", "## Checks", "", "| | check | severity | ours | official | diff | tolerance | |",
          "|---|---|---|---:|---:|---:|---|---|"]
    for c in checks:
        mark = "PASS" if c.status == "pass" else "FAIL"
        L.append(f"| {mark} | `{c.id}` {c.title} | {c.severity} | {_n(c.ours)} | {_n(c.official)} | "
                 f"{_p(c.pct_difference) if c.pct_difference is not None else _n(c.difference)} | "
                 f"{c.tolerance or ''} | {c.explanation} |")
    L += ["", "## Known definitional differences (documented)", ""]
    L += [f"- **{t}.** {x}" for t, x in DOCUMENTED_DIFFERENCES]
    L += ["", "## Hypotheses for the remaining gap", ""]
    L += [f"- {h}" for h in HYPOTHESES]
    L += ["", "## What to do when the assay fails", ""]
    L += [f"{i}. {x}" for i, x in enumerate(WHEN_IT_FAILS, 1)]
    L += ["", "## Sources and licence", ""]
    L += [f"- {t}. <{u}>. {a}" for t, u, a in SOURCES]
    L += ["", "Every number above is computed by the pipeline from the files landed in `data/raw` "
          "(replayable from `data/snapshot`) or read from the cited official tables.", ""]
    mpath = out_dir / "assay.md"
    mpath.write_text("\n".join(L))
    return {"md": mpath, "json": jpath}
