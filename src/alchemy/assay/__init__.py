"""Assay: test the pipeline's numbers against what the publishers report, and the links against hand labels.

``alchemy assay`` writes ``reports/assay.md`` and ``reports/assay.json`` and exits 1 if any
*error*-severity check fails, unless ``ASSAY_SOFT=1`` (then it only warns). Tolerances live in
``alchemy.toml`` ``[assay]``.
"""

from __future__ import annotations

import argparse
import os

from alchemy.config import Config


def run(cfg: Config, argv: list[str]) -> int:
    from alchemy.assay import checks as checks_mod
    from alchemy.assay import report

    ap = argparse.ArgumentParser(prog="alchemy assay")
    ap.add_argument("--out", default=None, help="output directory (default: reports/)")
    args = ap.parse_args(argv)
    soft = os.environ.get("ASSAY_SOFT", "").strip() not in ("", "0", "false", "no")
    out = cfg.root / args.out if args.out else cfg.path_for("reports")
    assay = checks_mod.Assay(cfg)
    missing = assay.missing_inputs()
    if missing:
        print(f"[assay] pipeline output not found ({', '.join(missing)}); run `make replay` first")
        return 2
    checks, ctx = assay.run()
    paths = report.write(checks, ctx, out, soft=soft, cfg_assay=cfg.get("assay", {}) or {})
    v = report.verdict(checks)
    for c in checks:
        flag = "PASS" if c.status == "pass" else "FAIL"
        extra = f" ({c.pct_difference:+.1f}%)" if c.pct_difference is not None else ""
        ours = f"{c.ours:,.0f}" if isinstance(c.ours, (int, float)) and float(c.ours).is_integer() else c.ours
        off = f"{c.official:,.0f}" if isinstance(c.official, (int, float)) and float(c.official).is_integer() else c.official
        print(f"[assay] {flag:4} {c.severity:5} {c.id}: ours={ours} official={off}{extra}")
    print(f"[assay] wrote {paths['md']} and {paths['json']}")
    if v["passed"]:
        print("[assay] PASS: no error-severity check failed"
              + (f"; {len(v['failed_warnings'])} warning(s): {', '.join(v['failed_warnings'])}" if v["failed_warnings"] else ""))
        return 0
    print(f"[assay] FAIL: {', '.join(v['failed_errors'])}")
    if soft:
        print("[assay] ASSAY_SOFT=1: reporting only, exit 0")
        return 0
    return 1
