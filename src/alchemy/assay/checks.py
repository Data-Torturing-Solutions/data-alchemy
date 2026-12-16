"""Assay checks: our numbers against what the publishers themselves say, and our links against hand labels.

Every check returns a :class:`Check` with an explicit tolerance and severity. Three families:

* **reconcile**: rows in silver against the counts the publisher reported when we fetched (the FSA API's
  ``EstablishmentCount`` per authority, the rows the Companies House filter kept from the bulk product);
* **consistency**: the gold tables add up to silver, the area filter held, postcodes are valid;
* **quality**: precision and recall of the FSA -> Companies House links on hand-labelled holdout pairs,
  and how fresh each source was when we landed it.

The point is not to make numbers agree: it is to know how far they are apart, why, and to fail loudly when
the gap moves outside what we can explain.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any

import duckdb

from alchemy.config import Config


@dataclass
class Check:
    id: str
    title: str
    severity: str            # error | warn | info
    status: str              # pass | fail
    ours: float | None = None
    official: float | None = None
    difference: float | None = None
    pct_difference: float | None = None
    tolerance: str | None = None
    explanation: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def pct(a: float, b: float) -> float | None:
    return None if not b else round(100.0 * (a - b) / b, 2)


def _within(ours: float, official: float, tol_pct: float) -> bool:
    p = pct(ours, official)
    return p is not None and abs(p) <= tol_pct


def _day(s: Any) -> date | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s)[:10]).date()
    except ValueError:
        return None


class Assay:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.silver = cfg.path_for("silver")
        self.gold = cfg.path_for("gold")
        self.con = duckdb.connect()
        self.area = cfg.get("area.name", "Dorset")
        self.t = cfg.get("assay", {}) or {}

    def q(self, sql: str) -> list[tuple]:
        return self.con.execute(sql).fetchall()

    def one(self, sql: str) -> Any:
        return self.con.execute(sql).fetchone()[0]

    def s(self, name: str) -> str:
        return f"read_parquet('{self.silver / (name + '.parquet')}')"

    def g(self, name: str) -> str:
        return f"read_parquet('{self.gold / (name + '.parquet')}')"

    # ------------------------------------------------------------------ inputs
    def _run(self, source: str) -> tuple[dict[str, Any], str | None]:
        """The ``_run`` summary Nigredo wrote for the run this pipeline read, and when it was fetched."""
        try:
            from alchemy import nigredo
            from alchemy.nigredo.landing import read_manifest
            run = nigredo.current_run(self.cfg, source)
            if run is None:
                return {}, None
            fetched = max((r.get("fetched_at") or "" for r in run.records), default="") or None
            for rec in read_manifest(self.cfg.raw_dir, source):
                if rec.get("run_id") == run.run_id and rec.get("kind") == "_run":
                    return rec.get("summary") or {}, fetched
            return {}, fetched
        except Exception:  # provenance is descriptive only; never fail the assay on it
            return {}, None

    def citrinitas(self) -> dict[str, Any]:
        return json.loads((self.silver / "_citrinitas.json").read_text())

    def provenance(self) -> dict[str, Any]:
        """Facts the report quotes, all read from what was landed (never typed into the code)."""
        fsa, fsa_at = self._run("fsa")
        ch, ch_at = self._run("companies_house")
        return {"fsa_authorities": fsa.get("authorities", []), "fsa_fetched_at": fsa_at,
                "ch_product_date": ch.get("product_date"), "ch_rows_scanned": ch.get("rows_scanned"),
                "ch_rows_kept": ch.get("rows_kept"), "ch_parts": len(ch.get("parts", [])),
                "ch_areas": ch.get("areas") or self.cfg.source("companies_house").get("postcode_areas", []),
                "ch_fetched_at": ch_at}

    def missing_inputs(self) -> list[str]:
        need = [self.silver / f"{n}.parquet" for n in ("fsa_establishments", "ch_companies", "entity_links")]
        need += [self.silver / "_citrinitas.json"]
        need += [self.gold / f"{n}.parquet" for n in ("dim_business", "mart_registered_offices")]
        return [str(p) for p in need if not p.exists()]

    # ------------------------------------------------------------------ checks
    def run(self) -> tuple[list[Check], dict[str, Any]]:
        checks: list[Check] = []
        prov = self.provenance()
        fsa, ch = self.s("fsa_establishments"), self.s("ch_companies")

        # 1. reconcile with the publishers' own counts
        rtol = float(self.t.get("fsa_count_tolerance_pct", 0.5))
        for a in prov["fsa_authorities"]:
            ours = self.one(f"select count(*) from {fsa} where local_authority_name = '{a['name'].replace(chr(39), chr(39) * 2)}'")
            off = a.get("api_establishment_count")
            checks.append(Check(
                f"fsa_count_{a['id']}", f"FSA {a['name']}: establishments in silver vs the API's own count",
                "error", "pass" if off is not None and _within(ours, off, rtol) else "fail", ours=ours, official=off,
                difference=None if off is None else ours - off, pct_difference=None if off is None else pct(ours, off),
                tolerance=f"±{rtol}%",
                explanation="the authority record (/Authorities/{id}) says how many establishments its XML file holds"))
        kept = prov.get("ch_rows_kept")
        n_ch = self.one(f"select count(*) from {ch}")
        checks.append(Check(
            "ch_rows_match_filter", "Companies House: companies in silver vs rows the area filter kept from the bulk product",
            "error", "pass" if kept is not None and n_ch == kept else "fail", ours=n_ch, official=kept,
            difference=None if kept is None else n_ch - kept, tolerance="exact",
            explanation=(f"{prov['ch_rows_scanned']:,} rows scanned in {prov['ch_parts']} parts of BasicCompanyData "
                         f"({prov['ch_product_date']}); a lower silver count means duplicate company numbers or a parse "
                         "error" if prov.get("ch_rows_scanned") else "no Companies House run summary found")))

        # 2. consistency of our own tables
        areas = [a.upper() for a in prov["ch_areas"]]
        area_list = ", ".join(f"'{a}'" for a in areas) or "''"
        outside = self.one(f"select count(*) from {ch} where postcode_valid and postcode_area not in ({area_list})")
        checks.append(Check(
            "ch_area_filter_held", f"every company with a valid postcode is in {' / '.join(areas)}",
            "error", "pass" if outside == 0 else "fail", ours=outside, official=0, tolerance="0 rows",
            explanation="Nigredo filters the 5.7M-row bulk product by postcode area before landing"))
        inv_tol = float(self.t.get("ch_invalid_postcode_tolerance_pct", 0.5))
        inv = self.one(f"select count(*) filter (where not postcode_valid) from {ch}")
        inv_pct = round(100.0 * inv / n_ch, 3) if n_ch else None
        checks.append(Check(
            "ch_postcodes_valid", "Companies House: share of registered offices without a valid postcode",
            "warn", "pass" if inv_pct is not None and inv_pct <= inv_tol else "fail", ours=inv, official=n_ch,
            pct_difference=None, tolerance=f"≤ {inv_tol}% of companies",
            explanation=f"{inv:,} of {n_ch:,} ({inv_pct}%) after Albedo's postcode repair; they cannot be placed"))
        offices = self.one(f"select sum(companies) from {self.g('mart_registered_offices')}")
        valid = self.one(f"select count(*) from {ch} where postcode_valid")
        checks.append(Check(
            "registered_offices_add_up", "mart_registered_offices: companies per postcode add up to silver",
            "error", "pass" if offices == valid else "fail", ours=offices, official=valid,
            difference=(offices or 0) - valid, tolerance="exact",
            explanation="a mart that loses or double counts rows is wrong however good it looks"))
        multi = self.one(f"""select count(*) from (select fhrsid from {self.g('dim_business')}
            where company_number is not null group by 1 having count(*) > 1)""")
        checks.append(Check(
            "one_company_per_establishment", "dim_business: no establishment linked to two companies",
            "error", "pass" if multi == 0 else "fail", ours=multi, official=0, tolerance="0 establishments",
            explanation="Citrinitas keeps one best company per establishment and leaves ties unlinked"))

        # 3. link quality on hand-labelled pairs the model never saw
        cit = self.citrinitas()
        ev = (cit.get("evaluation") or {}).get("holdout") or {}
        p_min = float(self.t.get("min_link_precision", 0.95))
        r_min = float(self.t.get("min_link_recall", 0.70))
        prec, rec = ev.get("precision"), ev.get("recall")
        checks.append(Check(
            "link_precision_holdout", "links: precision on hand-labelled holdout pairs",
            "error", "pass" if prec is not None and prec >= p_min else "fail", ours=prec, official=p_min,
            tolerance=f"≥ {p_min}",
            explanation=f"{ev.get('tp', 0)} right links, {ev.get('fp', 0)} wrong, out of {ev.get('labelled_pairs', 0)} "
                        f"labelled pairs at threshold {ev.get('threshold')}: a wrong link puts one company's "
                        "hygiene ratings on another"))
        checks.append(Check(
            "link_recall_holdout", "links: recall on hand-labelled holdout pairs",
            "error", "pass" if rec is not None and rec >= r_min else "fail", ours=round(rec, 4) if rec is not None else None,
            official=r_min, tolerance=f"≥ {r_min}",
            explanation=f"{ev.get('fn', 0)} of {ev.get('positives', 0)} true links missed: the price of precision first"))
        links = cit.get("links") or {}
        n_fsa = self.one(f"select count(*) from {fsa}")
        n_links = links.get("links")
        checks.append(Check(
            "fsa_link_rate", "context: share of food businesses linked to a company",
            "info", "pass", ours=n_links, official=n_fsa,
            pct_difference=None, tolerance=None,
            explanation=(f"{n_links:,} of {n_fsa:,} establishments ({100.0 * n_links / n_fsa:.1f}%): many food "
                         "businesses are sole traders, partnerships, charities or councils, with no company to find"
                         if n_links and n_fsa else "no link summary")))

        # 4. freshness: how old was each source when we landed it?
        max_age = int(self.t.get("max_source_age_days", 45))
        landed = _day(prov.get("fsa_fetched_at"))
        for a in prov["fsa_authorities"]:
            pub = _day(a.get("last_published"))
            age = (landed - pub).days if landed and pub else None
            checks.append(Check(
                f"fsa_fresh_{a['id']}", f"FSA {a['name']}: days between publication and our fetch",
                "warn", "pass" if age is not None and 0 <= age <= max_age else "fail", ours=age, official=max_age,
                tolerance=f"≤ {max_age} days", explanation=f"LastPublishedDate {a.get('last_published')}"))
        ch_pub, ch_landed = _day(prov.get("ch_product_date")), _day(prov.get("ch_fetched_at"))
        age = (ch_landed - ch_pub).days if ch_pub and ch_landed else None
        checks.append(Check(
            "ch_product_fresh", "Companies House: days between the bulk product date and our fetch",
            "warn", "pass" if age is not None and 0 <= age <= max_age else "fail", ours=age, official=max_age,
            tolerance=f"≤ {max_age} days", explanation=f"BasicCompanyData product dated {prov.get('ch_product_date')} "
                                                       "(rebuilt monthly)"))

        # context the report and the deck quote: the head and the long tail of registered offices
        head = self.q(f"""select postcode, companies, line1_spellings, most_common_line1, cumulative_share
            from {self.g('mart_registered_offices')} order by office_rank limit 5""")
        tail = self.q(f"""select count(*) filter (where companies = 1), count(*),
                count(*) filter (where companies >= 100), sum(companies) filter (where companies >= 100),
                median(companies)
            from {self.g('mart_registered_offices')}""")[0]
        ctx: dict[str, Any] = {
            "area": self.area, "provenance": prov, "evaluation": ev,
            "offices": {"head": [dict(zip(("postcode", "companies", "line1_spellings", "most_common_line1",
                                           "cumulative_share"), r)) for r in head],
                        "postcodes": tail[1], "single_company_postcodes": tail[0],
                        "postcodes_100_plus": tail[2], "companies_at_100_plus": tail[3],
                        "median_companies": tail[4], "companies": valid}}
        return checks, ctx
