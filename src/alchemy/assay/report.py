"""Write the assay as Markdown (for humans / the deck) and JSON (for machines / the worker)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from alchemy.assay.checks import Check

DOCUMENTED_DIFFERENCES = [
    ("FSA establishments are not companies",
     "An establishment is a premises a council inspects; many are run by sole traders, partnerships, charities or "
     "public bodies that have no Companies House record. A low link rate is expected, not a failure."),
    ("Registered office is not trading address",
     "Companies House holds the registered office, often an accountant's or formation agent's address. A company "
     "can trade in Dorset from an office elsewhere (and the reverse), so some true links have different postcodes."),
    ("Postcode area is not a county",
     "BH also covers parts of Hampshire (Ringwood, New Milton); DT is all Dorset. Companies with a blank or "
     "malformed postcode in the bulk product are not landed at all."),
    ("Snapshots, not live",
     "The FSA files are republished as councils inspect; the Companies House bulk product is rebuilt monthly. "
     "Every number here is as of the fetch dates above."),
]

WHEN_IT_FAILS = [
    "Do not tune the tolerance until it passes. Read which check failed and whether its severity is error or warn.",
    "Check your own pipeline first: a parser that dropped rows, a filter that let other areas in, duplicate ids, "
    "a mart that loses rows in a join.",
    "Then check the source against itself: the FSA API count against its own XML file, the bulk product's parts.",
    "If the gap is real and explained, write the explanation down next to the tolerance in `alchemy.toml` "
    "(in the open, in version control) and keep the check.",
    "For link quality, label more pairs before you move the threshold: the holdout is small.",
]


def sources(prov: dict[str, Any]) -> list[tuple[str, str, str]]:
    auths = ", ".join(a["name"] for a in prov.get("fsa_authorities", [])) or "configured authorities"
    return [
        (f"Food Standards Agency, Food Hygiene Rating Scheme open data ({auths})", "https://ratings.food.gov.uk/open-data",
         "Contains public sector information licensed under the Open Government Licence v3.0."),
        (f"Companies House, Free Company Data Product (BasicCompanyData, {prov.get('ch_product_date')})",
         "https://download.companieshouse.gov.uk/en_output.html",
         "Contains public sector information licensed under the Open Government Licence v3.0."),
    ]


def _n(x: Any) -> str:
    if x is None:
        return ""
    if isinstance(x, float) and not x.is_integer():
        return f"{x:,.3f}"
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
    srcs = sources(prov)
    out_dir.mkdir(parents=True, exist_ok=True)
    v = verdict(checks)
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    off = ctx["offices"]
    data = {"version": 2, "generated_at": now, "area": ctx["area"], "provenance": prov, "soft": soft, "verdict": v,
            "offices": off, "checks": [c.as_dict() for c in checks],
            "documented_differences": [{"topic": t, "text": x} for t, x in DOCUMENTED_DIFFERENCES],
            "sources": [{"title": t, "url": u, "attribution": a} for t, u, a in srcs]}
    jpath = out_dir / "assay.json"
    jpath.write_text(json.dumps(data, indent=2, default=str))

    L: list[str] = []
    status = "PASS" if v["passed"] else ("FAIL (soft: ASSAY_SOFT=1)" if soft else "FAIL")
    L += [f"# Assay: {ctx['area']} food businesses and companies", "",
          f"Generated {now} by `alchemy assay`. FSA fetched {str(prov.get('fsa_fetched_at'))[:10]}; Companies House "
          f"bulk product {prov.get('ch_product_date')}.", "",
          f"**Verdict: {status}.** Error checks: {v['counts']['error']['pass']} passed, "
          f"{v['counts']['error']['fail']} failed. Warnings: {v['counts']['warn']['fail']} of "
          f"{sum(v['counts']['warn'].values())} flagged. Info: {sum(v['counts']['info'].values())} shown for context.", ""]
    if v["failed_errors"]:
        L += ["Failed error checks: " + ", ".join(f"`{x}`" for x in v["failed_errors"]), ""]
    L += ["## Checks", "", "| | check | severity | ours | reference | diff | tolerance | |",
          "|---|---|---|---:|---:|---:|---|---|"]
    for c in checks:
        mark = "PASS" if c.status == "pass" else "FAIL"
        L.append(f"| {mark} | `{c.id}` {c.title} | {c.severity} | {_n(c.ours)} | {_n(c.official)} | "
                 f"{_p(c.pct_difference) if c.pct_difference is not None else _n(c.difference)} | "
                 f"{c.tolerance or ''} | {c.explanation} |")
    L += ["", "## Where the companies are: the head and the long tail", "",
          f"{off['companies']:,} companies with a valid postcode sit at {off['postcodes']:,} postcodes. "
          f"{off['postcodes_100_plus']:,} postcodes hold 100 or more companies each ({off['companies_at_100_plus']:,} "
          f"companies between them); {off['single_company_postcodes']:,} postcodes hold exactly one. "
          f"The median postcode holds {_n(off['median_companies'])}.", "",
          "| postcode | companies | ways line 1 is written | most common line 1 | cumulative share |",
          "|---|---:|---:|---|---:|"]
    for h in off["head"]:
        L.append(f"| {h['postcode']} | {h['companies']:,} | {h['line1_spellings']:,} | {h['most_common_line1']} | "
                 f"{100 * h['cumulative_share']:.1f}% |")
    L += ["", "## Known differences (documented)", ""]
    L += [f"- **{t}.** {x}" for t, x in DOCUMENTED_DIFFERENCES]
    L += ["", "## What to do when the assay fails", ""]
    L += [f"{i}. {x}" for i, x in enumerate(WHEN_IT_FAILS, 1)]
    L += ["", "## Sources and licence", ""]
    L += [f"- {t}. <{u}>. {a}" for t, u, a in srcs]
    L += ["", "Every number above is computed by the pipeline from the files landed in `data/raw` "
          "(replayable from `data/snapshot`) or read from what the publishers reported when we fetched.", ""]
    mpath = out_dir / "assay.md"
    mpath.write_text("\n".join(L), encoding="utf-8")
    return {"md": mpath, "json": jpath}
