"""data.police.uk street-level crime for one force, by neighbourhood polygon.

Polygon strategy (the API returns at most 10,000 crimes per call and answers 503 beyond):

1. land ``/api/crimes-street-dates`` and pick the months to fetch;
2. land ``/api/<force>/neighbourhoods`` and every ``/api/<force>/<id>/boundary``;
3. for each month and neighbourhood, POST ``/api/crimes-street/all-crime`` with the
   boundary as ``poly`` (POST because boundaries have hundreds of points and blow URL
   limits);
4. if a call still returns 503 (too many crimes), clip the polygon into four quadrants
   of its bounding box and retry each, recursively (``max_split_depth``);
5. also land ``/api/crimes-no-location`` for the force (crimes with no map point).

Neighbourhood polygons touch, and a crime snapped to a point on a shared edge can be
returned twice; crimes near the force boundary can belong to a neighbouring force.
Nigredo lands what the API says. Deduplication by ``id``/``persistent_id`` and the force
filter happen downstream (Albedo/Citrinitas), never here.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from alchemy.nigredo.polite import HTTPStatusError

BASE = "https://data.police.uk/api"
CAP = 10_000

Point = tuple[float, float]  # (lat, lng)


# -- polygon helpers (pure, unit-tested) -------------------------------------

def boundary_to_poly(boundary: list[dict[str, str]]) -> list[Point]:
    pts = [(float(p["latitude"]), float(p["longitude"])) for p in boundary]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts


def poly_to_param(poly: list[Point]) -> str:
    return ":".join(f"{lat:.6f},{lng:.6f}" for lat, lng in poly)


def bbox(poly: list[Point]) -> tuple[float, float, float, float]:
    lats = [p[0] for p in poly]
    lngs = [p[1] for p in poly]
    return min(lats), min(lngs), max(lats), max(lngs)


def _clip(poly: list[Point], inside, intersect) -> list[Point]:
    out: list[Point] = []
    if not poly:
        return out
    prev = poly[-1]
    for cur in poly:
        if inside(cur):
            if not inside(prev):
                out.append(intersect(prev, cur))
            out.append(cur)
        elif inside(prev):
            out.append(intersect(prev, cur))
        prev = cur
    return out


def clip_to_rect(poly: list[Point], lat0: float, lng0: float, lat1: float, lng1: float) -> list[Point]:
    """Sutherland-Hodgman clip of ``poly`` against an axis-aligned rectangle."""

    def at_lat(v: float):
        def f(a: Point, b: Point) -> Point:
            t = (v - a[0]) / (b[0] - a[0])
            return (v, a[1] + t * (b[1] - a[1]))
        return f

    def at_lng(v: float):
        def f(a: Point, b: Point) -> Point:
            t = (v - a[1]) / (b[1] - a[1])
            return (a[0] + t * (b[0] - a[0]), v)
        return f

    out = poly
    out = _clip(out, lambda p: p[0] >= lat0, at_lat(lat0))
    out = _clip(out, lambda p: p[0] <= lat1, at_lat(lat1))
    out = _clip(out, lambda p: p[1] >= lng0, at_lng(lng0))
    out = _clip(out, lambda p: p[1] <= lng1, at_lng(lng1))
    # drop consecutive duplicates
    dedup: list[Point] = []
    for p in out:
        if not dedup or dedup[-1] != p:
            dedup.append(p)
    if len(dedup) >= 2 and dedup[0] == dedup[-1]:
        dedup.pop()
    return dedup if len(dedup) >= 3 and area(dedup) > 1e-12 else []


def area(poly: list[Point]) -> float:
    """Unsigned shoelace area in degree^2 (only used to drop degenerate slivers)."""
    n = len(poly)
    s = sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1] for i in range(n))
    return abs(s) / 2


def split_quadrants(poly: list[Point]) -> list[list[Point]]:
    lat0, lng0, lat1, lng1 = bbox(poly)
    mlat, mlng = (lat0 + lat1) / 2, (lng0 + lng1) / 2
    quads = [
        (lat0, lng0, mlat, mlng),
        (lat0, mlng, mlat, lng1),
        (mlat, lng0, lat1, mlng),
        (mlat, mlng, lat1, lng1),
    ]
    return [q for q in (clip_to_rect(poly, *r) for r in quads) if q]


def choose_months(available: list[str], last_n: int, align_from: str | None, align_to: str | None) -> list[str]:
    avail = sorted(set(available))
    chosen = set(avail[-last_n:]) if last_n else set()
    if align_from and align_to:
        chosen |= {m for m in avail if align_from <= m <= align_to}
    return sorted(chosen)


# -- fetching ------------------------------------------------------------------

def _fetch_poly(client, month: str, poly: list[Point], label: str, depth: int, max_depth: int, log) -> list[dict[str, Any]]:
    """Return a list of {label, month, poly, fetched} for this polygon (split as needed)."""
    try:
        f = client.post(
            f"{BASE}/crimes-street/all-crime",
            data={"poly": poly_to_param(poly), "date": month},
            # 503 here means 'more than 10k crimes' -> split instead of retrying
            retry_statuses=(429, 500, 502, 504),
        )
    except HTTPStatusError as e:
        if e.status == 503 and depth < max_depth:
            log(f"police {month} {label}: 503 (over {CAP} cap?) -> splitting into quadrants")
            out = []
            for i, q in enumerate(split_quadrants(poly)):
                out += _fetch_poly(client, month, q, f"{label}.q{i}", depth + 1, max_depth, log)
            return out
        raise
    n = len(f.json())
    if n >= CAP:  # defensive: a full page may be truncated
        log(f"police {month} {label}: {n} rows hit the cap -> splitting")
        if depth < max_depth:
            out = []
            for i, q in enumerate(split_quadrants(poly)):
                out += _fetch_poly(client, month, q, f"{label}.q{i}", depth + 1, max_depth, log)
            return out
    return [{"label": label, "month": month, "poly": poly, "fetched": f, "rows": n}]


def fetch(ctx) -> dict[str, Any]:
    s = ctx.settings
    force = s.get("force", "dorset")
    client, land, log = ctx.client, ctx.landing, ctx.log

    def land_json(name: str, f, kind: str, params: dict[str, Any] | None = None, **extra):
        return land.write(
            name, f.content, url=f.url, params=params or {}, status=f.status,
            etag=f.etag, last_modified=f.last_modified, kind=kind,
            from_cache=f.from_cache or None, **extra,
        )

    dates = client.get(f"{BASE}/crimes-street-dates")
    land_json("crimes-street-dates.json", dates, "dates")
    available = [d["date"] for d in dates.json()]
    months = choose_months(available, int(s.get("months", 12)), s.get("align_from"), s.get("align_to"))
    log(f"police: {len(months)} months {months[0]}..{months[-1]}")

    forcef = client.get(f"{BASE}/forces/{force}")
    land_json(f"force_{force}.json", forcef, "force")
    nb = client.get(f"{BASE}/{force}/neighbourhoods")
    land_json(f"neighbourhoods_{force}.json", nb, "neighbourhoods")
    neighbourhoods = nb.json()

    polys: dict[str, list[Point]] = {}
    for n in neighbourhoods:
        b = client.get(f"{BASE}/{force}/{n['id']}/boundary")
        land_json(f"boundary_{n['id']}.json", b, "boundary", {"neighbourhood": n["id"]})
        polys[n["id"]] = boundary_to_poly(b.json())

    max_depth = int(s.get("max_split_depth", 4))
    jobs = [(m, nid) for m in months for nid in polys]
    total_rows = 0
    rows_by_month: dict[str, int] = {m: 0 for m in months}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = {
            pool.submit(_fetch_poly, client, m, polys[nid], nid, 0, max_depth, log): (m, nid)
            for m, nid in jobs
        }
        for fut, (m, nid) in futs.items():  # land in deterministic order
            for part in fut.result():
                f = part["fetched"]
                land.write(
                    f"crimes-street_{m}_{part['label']}.json", f.content, url=f.url,
                    params={"date": m, "neighbourhood": nid, "part": part["label"], "method": "POST",
                            "poly_points": len(part["poly"])},
                    status=f.status, etag=f.etag, last_modified=f.last_modified,
                    kind="crimes_street", rows=part["rows"], from_cache=f.from_cache or None,
                )
                total_rows += part["rows"]
                rows_by_month[m] += part["rows"]

    nl_rows = 0
    if s.get("include_no_location", True):
        for m in months:
            f = client.get(f"{BASE}/crimes-no-location", params={"category": "all-crime", "force": force, "date": m})
            n = len(f.json())
            nl_rows += n
            land_json(f"crimes-no-location_{m}.json", f, "crimes_no_location",
                      {"category": "all-crime", "force": force, "date": m}, rows=n)

    return {
        "months": months,
        "neighbourhoods": len(polys),
        "crimes_street_rows_raw": total_rows,
        "crimes_street_rows_by_month": rows_by_month,
        "crimes_no_location_rows": nl_rows,
        "note": "row counts are raw API rows before dedup by crime id",
    }

