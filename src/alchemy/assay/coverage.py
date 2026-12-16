"""Optional live check of one assay hypothesis: do the neighbourhood polygons miss crimes?

The pipeline fetches police.uk crimes neighbourhood by neighbourhood. A crime snapped to a point
in a gap between polygons would never be landed. This check re-fetches one month with plain
rectangular tiles covering the bounding box of all the force's neighbourhood boundaries, then asks:

* how many crimes inside the union of the polygons are missing from what we landed?
* how many landed crimes did the tiles not return?

It uses the network (polite client, generic User-Agent, rate limits from ``alchemy.toml``), so it
is never part of ``make replay``. Run it on purpose:

    uv run python -m alchemy.assay.coverage --month 2026-03     (or: make assay-coverage MONTH=2026-03)

It writes ``reports/coverage_check.json``; ``alchemy assay`` quotes it (or the committed copy in
``reports/example/``) in the hypotheses section. Crimes snapped outside *every* polygon (e.g. at
sea) are inside the tiles but outside the union, so they are counted separately, not as misses.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

from alchemy import config, nigredo
from alchemy.nigredo.polite import PoliteClient
from alchemy.nigredo.sources.police import BASE, bbox, boundary_to_poly, poly_to_param

Point = tuple[float, float]


def point_in_poly(lat: float, lng: float, poly: list[Point]) -> bool:
    """Ray casting (even-odd rule) on (lat, lng) vertices."""
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        yi, xi = poly[i]
        yj, xj = poly[j]
        if (xi > lng) != (xj > lng):
            t = yi + (lng - xi) * (yj - yi) / (xj - xi)
            if lat < t:
                inside = not inside
        j = i
    return inside


def tiles(polys: list[list[Point]], n: int) -> list[list[Point]]:
    boxes = [bbox(p) for p in polys]
    lat0, lng0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    lat1, lng1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    dlat, dlng = (lat1 - lat0) / n, (lng1 - lng0) / n
    out = []
    for i in range(n):
        for j in range(n):
            a, b = lat0 + i * dlat, lng0 + j * dlng
            c, d = a + dlat, b + dlng
            out.append([(a, b), (a, d), (c, d), (c, b)])
    return out


def run_check(cfg: config.Config, month: str, grid: int = 4, client: PoliteClient | None = None) -> dict[str, Any]:
    run = nigredo.current_run(cfg, "police")
    if run is None:
        raise SystemExit("[coverage] no police run landed; run `make replay` first")
    polys = [boundary_to_poly(json.loads(p.read_text())) for rec, p in run.files() if rec.get("kind") == "boundary"]
    silver = cfg.path_for("silver") / "police_crimes_landed.parquet"
    if not silver.exists():
        raise SystemExit(f"[coverage] {silver} not found; run `make replay` first")
    landed = {r[0] for r in duckdb.sql(
        f"select distinct crime_id from read_parquet('{silver}') where has_location and strftime(month, '%Y-%m') = '{month}'"
    ).fetchall()}
    own = client is None
    client = client or PoliteClient.from_config(cfg)
    found: dict[int, tuple[float, float]] = {}
    try:
        for t in tiles(polys, grid):
            f = client.post(f"{BASE}/crimes-street/all-crime", data={"poly": poly_to_param(t), "date": month},
                            retry_statuses=(429, 500, 502, 504))
            rows = f.json()
            if len(rows) >= 10_000:
                raise SystemExit("[coverage] a tile hit the 10k cap; use a finer --grid")
            for c in rows:
                loc = c.get("location") or {}
                if loc.get("latitude"):
                    found[int(c["id"])] = (float(loc["latitude"]), float(loc["longitude"]))
    finally:
        if own:
            client.close()
    inside = {i for i, (la, ln) in found.items() if any(point_in_poly(la, ln, p) for p in polys)}
    return {
        "month": month, "checked_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "police_run": run.run_id, "neighbourhood_polygons": len(polys), "tiles": grid * grid,
        "tile_crimes": len(found), "inside_polygon_union": len(inside),
        "inside_union_not_landed": len(inside - landed), "landed": len(landed),
        "landed_not_in_tiles": len(landed - set(found)),
        "outside_every_polygon": len(set(found) - inside),
        "note": "crimes outside every polygon are in the force's bounding box but not in any neighbourhood: some "
                "belong to neighbouring forces, so they are not counted as misses",
    }


def load_result(cfg: config.Config) -> dict[str, Any] | None:
    """The newest coverage check: reports/coverage_check.json, else the committed example."""
    for p in (cfg.path_for("reports") / "coverage_check.json", cfg.root / "reports" / "example" / "coverage_check.json"):
        if p.exists():
            return json.loads(p.read_text())
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m alchemy.assay.coverage")
    ap.add_argument("--month", required=True, help="YYYY-MM, one of the landed police.uk months")
    ap.add_argument("--grid", type=int, default=4, help="tiles per side (default 4 -> 16 requests)")
    args = ap.parse_args(argv)
    cfg = config.load()
    res = run_check(cfg, args.month, args.grid)
    out = cfg.path_for("reports") / "coverage_check.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=2) + "\n")
    print(f"[coverage] {args.month}: {res['tile_crimes']:,} crimes in {res['tiles']} tiles, "
          f"{res['inside_polygon_union']:,} inside the {res['neighbourhood_polygons']} polygons, "
          f"{res['inside_union_not_landed']:,} of those not landed; {res['landed_not_in_tiles']:,} landed crimes "
          f"not returned by the tiles -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
