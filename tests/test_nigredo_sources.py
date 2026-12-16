"""Pure helpers in the source fetchers (offline)."""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest

from alchemy.nigredo.polite import HTTPStatusError
from alchemy.nigredo.sources import companies_house as ch
from alchemy.nigredo.sources import ons_prc, police

SQUARE = [(50.0, -2.0), (50.0, -1.0), (51.0, -1.0), (51.0, -2.0)]


def test_choose_months_last_n_plus_alignment():
    avail = [f"2026-{m:02d}" for m in range(1, 11)] + [f"2025-{m:02d}" for m in range(1, 13)]
    got = police.choose_months(avail, 3, "2025-11", "2026-01")
    assert got == ["2025-11", "2025-12", "2026-01", "2026-08", "2026-09", "2026-10"]
    assert police.choose_months(avail, 2, None, None) == ["2026-09", "2026-10"]


def test_boundary_to_poly_and_param():
    b = [{"latitude": "50.1", "longitude": "-1.5"}, {"latitude": "50.2", "longitude": "-1.4"},
         {"latitude": "50.3", "longitude": "-1.6"}, {"latitude": "50.1", "longitude": "-1.5"}]
    poly = police.boundary_to_poly(b)
    assert len(poly) == 3  # closing point dropped
    assert police.poly_to_param(poly).startswith("50.100000,-1.500000:")


def test_split_quadrants_covers_square():
    quads = police.split_quadrants(SQUARE)
    assert len(quads) == 4
    area = 0.0
    for q in quads:
        # shoelace
        a = sum(q[i][0] * q[(i + 1) % len(q)][1] - q[(i + 1) % len(q)][0] * q[i][1] for i in range(len(q)))
        area += abs(a) / 2
    assert area == pytest.approx(1.0)


def test_clip_concave_polygon_keeps_shape_inside_rect():
    # an L shape; clipping to the top-right quadrant leaves nothing of the missing corner
    L = [(0, 0), (0, 2), (1, 2), (1, 1), (2, 1), (2, 0)]
    assert police.clip_to_rect(L, 1, 1, 2, 2) == []
    assert police.clip_to_rect(L, 0, 0, 1, 1)  # bottom-left quadrant non-empty


class FakePoliceClient:
    """503s when the polygon is wider than 0.3 degrees, like the 10k cap would."""

    def __init__(self):
        self.calls = 0

    def post(self, url, data, retry_statuses):
        self.calls += 1
        pts = [tuple(map(float, p.split(","))) for p in data["poly"].split(":")]
        lat0, lng0, lat1, lng1 = police.bbox(pts)
        if lat1 - lat0 > 0.3:
            raise HTTPStatusError(url, 503)
        return SimpleNamespace(json=lambda: [{"id": self.calls}], content=b"[]")


def test_fetch_poly_splits_on_503():
    c = FakePoliceClient()
    parts = police._fetch_poly(c, "2026-01", SQUARE, "nb", 0, 4, lambda m: None)
    assert len(parts) == 16  # 1 -> 4 -> 16 (each 0.25 deg wide)
    assert all(p["label"].count(".q") == 2 for p in parts)


def test_fetch_poly_gives_up_after_max_depth():
    with pytest.raises(HTTPStatusError):
        police._fetch_poly(FakePoliceClient(), "2026-01", SQUARE, "nb", 0, 1, lambda m: None)


def test_postcode_area():
    assert ch.postcode_area("DT1 1AA") == "DT"
    assert ch.postcode_area(" bh21 7xx") == "BH"
    assert ch.postcode_area("B1 1AA") == "B"
    assert ch.postcode_area("") is None
    assert ch.postcode_area("UNKNOWN") is None


CH_CSV = (
    b'CompanyName, CompanyNumber,RegAddress.AddressLine1,RegAddress.PostCode\n'
    b'"ACME LTD","00000001","1 High St","DT1 1AA"\n'
    b'"FAR AWAY LIMITED","00000002","2 Low Rd","EH1 1AA"\n'
    b'"MULTI\nLINE LTD","00000003","3 ""Quoted"" Lane","bh2 5aa"\n'
    b'"BH NAMED BUT ELSEWHERE","00000004","BH1 not a postcode field","SW1A 1AA"\n'
)


def test_filter_csv_keeps_area_rows_byte_for_byte():
    out = io.BytesIO()
    stats = ch.filter_csv(io.BytesIO(CH_CSV), out, {"DT", "BH"})
    got = out.getvalue()
    assert stats == {"rows_in": 4, "rows_out": 2, "malformed": 0}
    assert got.startswith(b"CompanyName, CompanyNumber")  # header untouched (leading space kept)
    assert b'"ACME LTD"' in got and b'"MULTI\nLINE LTD"' in got and b'""Quoted""' in got
    assert b"FAR AWAY" not in got and b"BH NAMED" not in got


def test_find_parts():
    html = "".join(
        f'<a href="BasicCompanyData-2026-12-16-part{i}_7.zip">x</a>' for i in (3, 1, 2, 4, 5, 6, 7)
    ) + '<a href="BasicCompanyDataAsOneFile-2026-12-16.zip">all</a>'
    parts = ch.find_parts(html, "https://download.companieshouse.gov.uk/en_output.html")
    assert [p[0] for p in parts] == list(range(1, 8))
    assert parts[0][1] == "https://download.companieshouse.gov.uk/BasicCompanyData-2026-12-16-part1_7.zip"


def test_ons_find_editions_newest_first():
    html = ('<a href="/file?uri=/x/yearendingjune2026/pfatablesyejune2026.xlsx">a</a>'
            '<a href="/file?uri=/x/yearendingmarch2026/pfatablesyemarch2026.xlsx">b</a>'
            '<a href="/file?uri=/x/yearendingjune2026/pfatablesyejune2026.xlsx">dup</a>')
    assert ons_prc.find_editions(html) == [
        "/file?uri=/x/yearendingjune2026/pfatablesyejune2026.xlsx",
        "/file?uri=/x/yearendingmarch2026/pfatablesyemarch2026.xlsx",
    ]
