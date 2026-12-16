"""Assay checks: our numbers against published official statistics.

Every check returns a :class:`Check` with an explicit tolerance and severity. The point of the
assay is not to make the numbers agree: police.uk and ONS police recorded crime measure different
things. The point is to know *how much* they differ, *why*, and to fail loudly when the gap moves
outside what we can explain.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from statistics import median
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


class Assay:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.silver = cfg.path_for("silver")
        self.gold = cfg.path_for("gold")
        self.con = duckdb.connect()
        self.pfa_code = cfg.source("ons_prc").get("pfa_code", "E23000039")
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
    def ons(self, table: str, group: str, level: str = "pfa") -> float | None:
        return self.one(f"""select value from {self.s('ons_prc')} where table_id = '{table}'
            and measure in ('count', 'pct_change') and pfa_code = '{self.pfa_code}' and area_level = '{level}'
            and offence_group = '{group}'""")

    def ons_period(self, table: str = "P1") -> tuple[Any, Any]:
        return self.q(f"select min(period_start), max(period_end) from {self.s('ons_prc')} where table_id = '{table}'")[0]

    def _run_summary(self, source: str) -> dict[str, Any]:
        """The ``_run`` summary line Nigredo wrote for the run this pipeline read (empty if unknown)."""
        try:
            from alchemy import nigredo
            from alchemy.nigredo.landing import read_manifest
            run = nigredo.current_run(self.cfg, source)
            if run is None:
                return {}
            for rec in read_manifest(self.cfg.raw_dir, source):
                if rec.get("run_id") == run.run_id and rec.get("kind") == "_run":
                    return rec.get("summary") or {}
            return {}
        except Exception:  # provenance is descriptive only; never fail the assay on it
            return {}

    def _force_name(self) -> str:
        try:
            import json
            from alchemy import nigredo
            run = nigredo.current_run(self.cfg, "police")
            for rec, path in run.files() if run else []:
                if rec.get("kind") == "force":
                    return json.loads(path.read_text())["name"]
        except Exception:
            pass
        return f"{self.area} police force area"

    def provenance(self) -> dict[str, Any]:
        """Facts the report quotes, all read from what was landed (never typed into the code)."""
        m = self.q(f"select count(distinct month), min(month), max(month) from {self.s('police_crimes_landed')}")[0]
        p_start, p_end = self.ons_period("P1")
        q_start, q_end = self.ons_period("P4")
        police = self._run_summary("police")
        moj = self._run_summary("moj")
        return {"months_landed": m[0], "first_month": f"{m[1]:%Y-%m}" if m[1] else None,
                "last_month": f"{m[2]:%Y-%m}" if m[2] else None,
                "ons_label": f"year ending {p_end:%B %Y}" if p_end else "the ONS reference year",
                "ons_prev_label": f"year ending {q_end:%B %Y}" if q_end else "the previous year",
                "neighbourhoods": police.get("neighbourhoods"),
                "force_name": self._force_name(),
                "moj_publication": moj.get("publication") or "Knife and Offensive Weapon Sentencing Statistics",
                "coverage_check": self._coverage(),
                "moj_table": (moj.get("table") or self.cfg.source("moj").get("table", "")).replace("_", " ")}

    def _coverage(self) -> dict[str, Any] | None:
        from alchemy.assay.coverage import load_result
        try:
            return load_result(self.cfg)
        except Exception:
            return None

    def missing_inputs(self) -> list[str]:
        need = [self.silver / f"{n}.parquet" for n in ("ons_prc", "police_crimes", "police_crimes_landed")]
        need += [self.gold / f"{n}.parquet" for n in ("assay_police_vs_ons", "mart_moj_knife_by_pfa")]
        return [str(p) for p in need if not p.exists()]

    # ------------------------------------------------------------------ checks
    def run(self) -> tuple[list[Check], dict[str, Any]]:
        checks: list[Check] = []
        start, end = self.ons_period()
        ons_total = self.ons("P1", "Total recorded crime (excluding fraud)")
        assay = self.q(f"select * from {self.g('assay_police_vs_ons')}")
        cols = [d[0] for d in self.con.execute(f"select * from {self.g('assay_police_vs_ons')} limit 0").description]
        rows = [dict(zip(cols, r)) for r in assay]
        total = next(r for r in rows if r["comparison_group"] == "total")
        groups = [r for r in rows if r["comparison_group"] != "total"]
        prov = self.provenance()
        ctx: dict[str, Any] = {"area": self.area, "pfa_code": self.pfa_code, "ons_period": [str(start), str(end)],
                               "ons_total": ons_total, "groups": groups, "total": total, "provenance": prov}

        # 1. data coverage
        months = [r[0] for r in self.q(f"""select distinct month from {self.s('police_crimes')}
            where month between '{start}' and '{end}' order by 1""")]
        n_months = (end.year - start.year) * 12 + end.month - start.month + 1
        checks.append(Check(
            "police_months_cover_ons_year", "police.uk has every month of the ONS reference year",
            "error", "pass" if len(months) == n_months else "fail", ours=len(months), official=n_months,
            tolerance="all months present",
            explanation=f"ONS figures are for {start:%b %Y} to {end:%b %Y}; we landed police.uk months "
                        f"{months[0]:%Y-%m}..{months[-1]:%Y-%m}" if months else "no police.uk months in range"))
        dup = self.one(f"select count(*) - count(distinct crime_id) from {self.s('police_crimes')}")
        checks.append(Check(
            "police_crime_ids_unique", "each police.uk crime counted once (after Citrinitas dedupe)",
            "error", "pass" if dup == 0 else "fail", ours=dup, official=0, tolerance="0 duplicate ids",
            explanation="overlapping neighbourhood polygons can return the same crime twice"))

        # 2. is the official source internally consistent?
        csp = self.q(f"""select sum(value) filter (where area_level = 'csp'), max(value) filter (where area_level = 'pfa'),
                list(area_name || ' ' || value::bigint order by area_name) filter (where area_level = 'csp')
            from {self.s('ons_prc')} where table_id = 'C2' and pfa_code = '{self.pfa_code}' and measure = 'count'
              and offence_group = 'Total recorded crime (excluding fraud)'""")[0]
        checks.append(Check(
            "ons_csp_sum_equals_force_total", "ONS: community safety partnerships add up to the force total",
            "error", "pass" if csp[0] == csp[1] else "fail", ours=csp[0], official=csp[1],
            difference=(csp[0] or 0) - (csp[1] or 0), tolerance="exact",
            explanation="Table C2: " + ", ".join(csp[2] or []) + " (incl. 'Unassigned', offences without a CSP)"))
        c2_total = csp[1]
        checks.append(Check(
            "ons_p1_equals_c2", "ONS: force total in Table P1 equals the force row of Table C2",
            "error", "pass" if c2_total == ons_total else "fail", ours=c2_total, official=ons_total,
            tolerance="exact", explanation="two tables in the same workbook must agree"))
        prev = self.ons("P4", "Total recorded crime (excluding fraud)")
        published_change = self.ons("P2", "Total recorded crime (excluding fraud)")
        implied = round(100.0 * (ons_total - prev) / prev, 4) if prev else None
        tol_pp = float(self.t.get("ons_pct_change_tolerance_pp", 0.05))
        ok = implied is not None and published_change is not None and abs(implied - published_change) <= tol_pp
        checks.append(Check(
            "ons_pct_change_consistent", "ONS: published % change equals (this year - last year) / last year",
            "error", "pass" if ok else "fail", ours=implied, official=round(published_change, 4) if published_change else None,
            tolerance=f"±{tol_pp} percentage points",
            explanation=f"P1 {ons_total:,.0f} ({prov['ons_label']}) vs P4 {prev:,.0f} ({prov['ons_prev_label']})"))

        # 3. the naive comparison and the aligned one
        naive_tol = float(self.t.get("naive_total_tolerance_pct", 5.0))
        raw = total["raw_all_rows"]
        checks.append(Check(
            "naive_total", "naive: every police.uk row we landed vs the ONS total",
            "info", "pass" if _within(raw, ons_total, naive_tol) else "fail", ours=raw, official=ons_total,
            difference=raw - ons_total, pct_difference=pct(raw, ons_total), tolerance=f"±{naive_tol}%",
            explanation=f"mixes {prov['months_landed']} months with a {n_months}-month figure and counts anti-social "
                        "behaviour, which is not recorded crime: this is the comparison you should NOT publish"))
        per = total["period_aligned"]
        checks.append(Check(
            "period_aligned_total", f"same {n_months} months as ONS, still including anti-social behaviour",
            "info", "pass" if _within(per, ons_total, naive_tol) else "fail", ours=per, official=ons_total,
            difference=per - ons_total, pct_difference=pct(per, ons_total), tolerance=f"±{naive_tol}%",
            explanation="right period, wrong definition"))
        tol = float(self.t.get("aligned_total_tolerance_pct", 15.0))
        al = total["police_uk_aligned"]
        checks.append(Check(
            "aligned_total", "aligned: police.uk crimes in the ONS year, ASB excluded, vs ONS total (excl. fraud)",
            "error", "pass" if _within(al, ons_total, tol) else "fail", ours=al, official=ons_total,
            difference=al - ons_total, pct_difference=pct(al, ons_total), tolerance=f"±{tol}%",
            explanation="the reconciled comparison; see the gap analysis for what remains"))
        gtol = float(self.t.get("group_tolerance_pct", 20.0))
        for r in sorted(groups, key=lambda r: -r["ons_count"]):
            ours, off = r["police_uk_aligned"], r["ons_count"]
            checks.append(Check(
                f"group_{r['comparison_group']}", f"offence group: {r['comparison_group'].replace('_', ' ')}",
                "warn", "pass" if _within(ours, off, gtol) else "fail", ours=ours, official=off,
                difference=ours - off, pct_difference=pct(ours, off), tolerance=f"±{gtol}%",
                explanation=f"ONS: {r['ons_offence_groups']}"))
        signs = {(r["police_uk_aligned"] > r["ons_count"]) - (r["police_uk_aligned"] < r["ons_count"]) for r in groups}
        below = sum(1 for r in groups if r["police_uk_aligned"] < r["ons_count"])
        checks.append(Check(
            "gaps_not_all_one_direction", "differences point both ways (no systematic bias)",
            "warn", "pass" if len(signs - {0}) > 1 else "fail", ours=below, official=len(groups),
            tolerance="some groups above and some below ONS",
            explanation=f"police.uk is below ONS in {below} of {len(groups)} offence groups: the remaining gap "
                        "is systematic (coverage or timing), not noise in one category"))

        # 4. MoJ: consistency of the table itself + a deliberately non-comparable cross-check
        moj = self.q(f"""select year_label, offences, rate_per_100k, implied_population, period_end
            from {self.g('mart_moj_knife_by_pfa')} where area_key = '{self.cfg.source('moj').get('pfa_name', self.area).lower()}'
            order by period_end""")
        if moj:
            pops = [r[3] for r in moj if r[3]]
            med = median(pops)
            mtol = float(self.t.get("moj_implied_population_tolerance_pct", 15.0))
            outliers = [{"year_ending_june": r[0], "offences": r[1], "rate_per_100k": r[2], "implied_population": r[3],
                         "pct_from_median": pct(r[3], med)} for r in moj if r[3] and abs(pct(r[3], med)) > mtol]
            checks.append(Check(
                "moj_rate_consistent_with_count",
                "MoJ Table_4: count / rate implies a stable population for the force area",
                "warn", "fail" if outliers else "pass", ours=len(outliers), official=0,
                tolerance=f"each year within ±{mtol}% of the median implied population ({med:,.0f})",
                explanation=("years whose published rate does not fit the published count: " + "; ".join(
                    f"{o['year_ending_june']}: {o['offences']:.0f} offences at {o['rate_per_100k']:.0f} per 100,000 "
                    f"implies {o['implied_population']:,.0f} people" for o in outliers)) if outliers
                    else "rates and counts agree", details={"years": [list(r[:4]) for r in moj], "outliers": outliers}))
            last = moj[-1]
            pw = next((r for r in groups if r["comparison_group"] == "possession_of_weapons"), None)
            if pw:
                checks.append(Check(
                    "moj_vs_recorded_weapons", "context only: MoJ cautions/sentences vs recorded weapons offences",
                    "info", "pass", ours=pw["police_uk_aligned"], official=last[1],
                    explanation=f"MoJ: {last[1]:.0f} knife/offensive weapon offences resulting in a caution or sentence "
                                f"(year ending {last[4]:%B %Y}); ONS recorded possession of weapons offences "
                                f"{pw['ons_count']:,.0f}; police.uk {pw['police_uk_aligned']:,}. Not comparable: "
                                "sentencing outcomes (incl. threatening offences, dealt with months later) vs offences recorded"))

        # 5. how much would collapsing police.uk persistent_id groups change things? (info)
        pg = self.q(f"""select count(*), count(distinct (persistent_id, month))
            from {self.s('police_crimes')} where persistent_id_rows > 1 and month between '{start}' and '{end}'
              and category <> 'anti-social-behaviour'""")[0]
        ctx["persistent_id_groups"] = {"rows": pg[0], "groups": pg[1], "would_remove": pg[0] - pg[1]}
        return checks, ctx
