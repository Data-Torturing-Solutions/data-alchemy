"""Dates as they appear in the sources (examples copied from the snapshot)."""

from datetime import date

import pytest

from alchemy.albedo.dates import excel_serial_to_date, month_end, parse_date, parse_period, to_date, year_ending


@pytest.mark.parametrize("raw, value, precision", [
    ("2025-07", date(2025, 7, 1), "month"),                 # police.uk "month"
    ("2024-11-05T00:00:00", date(2024, 11, 5), "day"),      # FHRS RatingDate
    ("2024-11-05", date(2024, 11, 5), "day"),
    ("05/11/2024", date(2024, 11, 5), "day"),               # Companies House IncorporationDate (UK order)
    ("Jun 2026", date(2026, 6, 1), "month"),
    ("30 June 2026", date(2026, 6, 30), "day"),
    (2026, date(2026, 1, 1), "year"),                        # MoJ year column is a bare number
    (45839, date(2025, 7, 1), "day"),                        # Excel serial
])
def test_parse_date(raw, value, precision):
    p = parse_date(raw)
    assert (p.value, p.precision) == (value, precision)


@pytest.mark.parametrize("raw", [None, "", "  ", "n/a"])
def test_parse_date_blank(raw):
    assert parse_date(raw).value is None


@pytest.mark.parametrize("raw", ["not a date", "31/02/2024"])
def test_parse_date_is_strict(raw):
    # garbage is an error, not a silent null: albedo must notice a source changing format
    with pytest.raises(ValueError):
        parse_date(raw)


def test_excel_epoch_and_month_end():
    assert excel_serial_to_date(1) == date(1899, 12, 31)
    assert month_end(date(2024, 2, 10)) == date(2024, 2, 29)
    assert to_date("2026-06") == date(2026, 6, 1)


def test_period_labels_from_ons_and_moj():
    # ONS table titles say "year ending June 2026"; P1 columns say "Jul 2025 to\n Jun 2026"
    p = parse_period("year ending June 2026")
    assert (p.start, p.end) == (date(2025, 7, 1), date(2026, 6, 30))
    q = parse_period("Jul 2025 to\n Jun 2026")
    assert (q.start, q.end) == (p.start, p.end)
    # MoJ Table 4: bare year, the title says year ending June
    m = parse_period(2020, year_ending_month=6)
    assert (m.start, m.end) == (date(2019, 7, 1), date(2020, 6, 30))
    assert year_ending(2026, 6) == p


def test_to_date_is_lenient():
    assert to_date("31/02/2024") is None and to_date("not a date") is None


def test_parse_period_ranges_financial_years_and_refusals():
    from datetime import date as _d
    from alchemy.albedo.dates import parse_period
    for lab in ("Jul 2025 - Jun 2026", "Jul 2025 – Jun 2026", "Jul 2025 to Jun 2026"):
        p = parse_period(lab)
        assert (p.start, p.end) == (_d(2025, 7, 1), _d(2026, 6, 30)), lab
    for lab in ("2025/26", "2025-26", "FY 2025/2026"):
        p = parse_period(lab)
        assert (p.start, p.end) == (_d(2025, 4, 1), _d(2026, 3, 31)), lab
    assert parse_period("2016 (p)").start == _d(2016, 1, 1)
    for bad in ("Q2 2026", "2025/27", "Jan 2026 - Mar 2025", "Sales 2025 total"):
        with pytest.raises(ValueError):
            parse_period(bad)
