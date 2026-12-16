"""Date normalisation.

The sources disagree about dates (from the snapshot):

* police.uk: ``"2025-07"`` (a month, not a day)
* FSA: ``"2026-05-19"`` or an empty ``<RatingDate xsi:nil="true"/>``
* Companies House: ``"22/02/2026"`` (day first, UK style)
* ONS / MoJ: period labels such as ``"Jul 2025 to\\n Jun 2026"``, ``"Apr  2019 to\\n Mar  2020"``,
  ``"year ending June 2026"`` or a bare year that *means* year ending June.
* Excel: serial day numbers such as ``45474`` when a cell is typed as a number.

Everything returns :class:`datetime.date` (or ``None``) plus, where it matters, the precision.
"""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date, datetime, timedelta
from typing import NamedTuple

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
EXCEL_EPOCH = date(1899, 12, 30)  # Excel's 1900 system (incl. the fake 1900-02-29)


class ParsedDate(NamedTuple):
    value: date | None
    precision: str | None  # "day" | "month" | "year" | None


def excel_serial_to_date(serial: float | int) -> date:
    """Excel 1900 date system serial -> date (``45474`` -> 2024-07-01)."""
    n = float(serial)
    if not 1 <= n < 2958466:  # 9999-12-31
        raise ValueError(f"not a plausible Excel serial: {serial!r}")
    return EXCEL_EPOCH + timedelta(days=int(n))


def _month_no(token: str) -> int | None:
    return MONTHS.get(token.strip().lower()[:3])


_ISO_DAY = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T ].*)?$")
_ISO_MONTH = re.compile(r"^(\d{4})-(\d{1,2})$")
_UK_DAY = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})$")
_MON_YEAR = re.compile(r"^([A-Za-z]{3,9})\.?\s+(\d{4})$")
_DAY_MON_YEAR = re.compile(r"^(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?\s+(\d{4})$")
_YEAR = re.compile(r"^(\d{4})$")
_SERIAL = re.compile(r"^\d{4,5}(?:\.\d+)?$")


def parse_date(value: object) -> ParsedDate:
    """Parse one messy date value. Day-first for slashed dates (UK sources).

    >>> parse_date("22/02/2026")
    ParsedDate(value=datetime.date(2026, 2, 22), precision='day')
    >>> parse_date("2025-07")
    ParsedDate(value=datetime.date(2025, 7, 1), precision='month')
    """
    if value is None:
        return ParsedDate(None, None)
    if isinstance(value, datetime):
        return ParsedDate(value.date(), "day")
    if isinstance(value, date):
        return ParsedDate(value, "day")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if 1900 <= value <= 2100 and float(value).is_integer():
            # a bare year typed as a number - ambiguous with a serial in 1905; years win
            return ParsedDate(date(int(value), 1, 1), "year")
        return ParsedDate(excel_serial_to_date(value), "day")
    s = str(value).strip().replace(" ", " ")
    s = re.sub(r"\s+", " ", s)
    if not s or s.lower() in {"nan", "none", "null", "n/a", "-"}:
        return ParsedDate(None, None)
    if m := _ISO_DAY.match(s):
        return ParsedDate(date(int(m[1]), int(m[2]), int(m[3])), "day")
    if m := _ISO_MONTH.match(s):
        return ParsedDate(date(int(m[1]), int(m[2]), 1), "month")
    if m := _UK_DAY.match(s):
        d, mo, y = int(m[1]), int(m[2]), int(m[3])
        if y < 100:
            y += 2000 if y < 70 else 1900
        return ParsedDate(date(y, mo, d), "day")
    if m := _DAY_MON_YEAR.match(s):
        mo = _month_no(m[2])
        if mo:
            return ParsedDate(date(int(m[3]), mo, int(m[1])), "day")
    if m := _MON_YEAR.match(s):
        mo = _month_no(m[1])
        if mo:
            return ParsedDate(date(int(m[2]), mo, 1), "month")
    if m := _YEAR.match(s):
        return ParsedDate(date(int(m[1]), 1, 1), "year")
    if _SERIAL.match(s):
        return ParsedDate(excel_serial_to_date(float(s)), "day")
    raise ValueError(f"unrecognised date: {value!r}")


def to_date(value: object) -> date | None:
    """Like :func:`parse_date` but returns ``None`` instead of raising."""
    try:
        return parse_date(value).value
    except (ValueError, OverflowError):
        return None


def month_start(value: object) -> date | None:
    d = to_date(value)
    return d.replace(day=1) if d else None


def month_end(d: date) -> date:
    return d.replace(day=monthrange(d.year, d.month)[1])


class Period(NamedTuple):
    start: date  # first day of first month
    end: date    # last day of last month
    label: str   # canonical "2025-07..2026-06"


def _period(start: date, end: date) -> Period:
    return Period(start, end, f"{start:%Y-%m}..{end:%Y-%m}")


_RANGE = re.compile(r"([A-Za-z]{3,9})\.?\s+(\d{4})\s*(?:to|-|\u2013|\u2014)\s*([A-Za-z]{3,9})\.?\s+(\d{4})", re.I)
_YEAR_ENDING = re.compile(r"year\s+ending\s+([A-Za-z]{3,9})\s+(\d{4})", re.I)
# UK financial year "2025/26", "2025-26", "2025/2026", "FY 2025/26" -> April to March
_FIN_YEAR = re.compile(r"^(?:fy\s*|financial\s+year\s+)?((?:19|20)\d{2})\s*[/\-\u2013]\s*(\d{2}|\d{4})$", re.I)
# a lone year, optionally with a footnote/provisional marker: "2026", "2026 (p)", "2026p", "2026*"
_LONE_YEAR = re.compile(r"^(?:year\s+)?((?:19|20)\d{2})\s*(?:\(?[a-z]\)?|\*+)?$", re.I)


def parse_period(label: object, *, year_ending_month: int | None = None) -> Period:
    """Statistical period labels -> (first day, last day).

    ``"Jul 2025 to\\n Jun 2026"`` (also ``"Jul 2025 - Jun 2026"``) -> 2025-07-01..2026-06-30;
    ``"year ending June 2026"`` -> same; ``2026`` with ``year_ending_month=6`` -> same
    (MoJ Table_4 columns are bare years that mean "year ending June");
    ``"2025/26"`` -> UK financial year 2025-04-01..2026-03-31.
    Anything else raises ``ValueError``: a bare year is only accepted when the label *is* a year,
    never fished out of a longer string.
    """
    s = re.sub(r"\s+", " ", str(label)).strip()
    s = re.sub(r"\[[^\]]*\]", "", s).strip()  # [note 10]
    if m := _RANGE.search(s):
        m1, m2 = _month_no(m[1]), _month_no(m[3])
        if m1 and m2:
            p = _period(date(int(m[2]), m1, 1), month_end(date(int(m[4]), m2, 1)))
            if p.end < p.start:
                raise ValueError(f"period ends before it starts: {label!r}")
            return p
        raise ValueError(f"unrecognised month in period: {label!r}")
    if m := _YEAR_ENDING.search(s):
        mo = _month_no(m[1])
        if mo:
            return year_ending(int(m[2]), mo)
        raise ValueError(f"unrecognised month in period: {label!r}")
    if m := _FIN_YEAR.match(s):
        y1 = int(m[1])
        y2 = int(m[2]) if len(m[2]) == 4 else (y1 // 100) * 100 + int(m[2])
        if y2 != y1 + 1:
            raise ValueError(f"not a financial year (years must be consecutive): {label!r}")
        return _period(date(y1, 4, 1), date(y2, 3, 31))
    if m := _LONE_YEAR.match(s):
        y = int(m[1])
        if year_ending_month:
            return year_ending(y, year_ending_month)
        return _period(date(y, 1, 1), date(y, 12, 31))
    raise ValueError(f"unrecognised period: {label!r}")


def year_ending(year: int, month: int) -> Period:
    end = month_end(date(year, month, 1))
    start_m = month % 12 + 1
    start = date(year if start_m == 1 else year - 1, start_m, 1)
    return _period(start, end)
