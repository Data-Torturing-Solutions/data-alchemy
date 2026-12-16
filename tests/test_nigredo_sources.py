"""Pure helpers in the source fetchers (offline)."""

from __future__ import annotations

import io


from alchemy.nigredo.sources import companies_house as ch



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

