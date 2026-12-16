"""Numbers, units and suppressed values in official spreadsheets.

Real lead from the snapshot (ONS PFA tables, MoJ Table_4):

* ``"[x]"`` (unavailable), ``"[u]"`` (suppressed: small base < 50), ``"[u1]"`` (rate suppressed,
  City of London), ``"[z]"`` / ``"[ z ]"`` (not applicable), MoJ's bare ``"u"``;
* other GSS shorthand you will meet elsewhere: ``".."``, ``"*"``, ``"[c]"`` (confidential), ``"-"``;
* footnote markers glued to labels: ``"ENGLAND AND WALES [note 3]"``, ``"Rate per 100,000: 2016 [note 10]"``;
* thousands separators and percentages as text: ``"1,234"``, ``"12.5%"``;
* trailing spaces: ``"Dorset "``, ``"Metropolitan Police "``.

A suppressed value is **not zero**: we keep ``value = None`` and record the marker.
"""

from __future__ import annotations

import math
import re
from typing import NamedTuple

# marker text (normalised: lower case, no brackets/spaces) -> canonical code
SUPPRESSION_MARKERS = {
    "x": "x",      # not available
    "u": "u",      # unreliable / small base (ONS [u], MoJ u)
    "u1": "u",     # ONS: rate suppressed for small population
    "z": "z",      # not applicable
    "c": "c",      # confidential
    "..": "..",    # not available (older GSS)
    ".": "..",
    "*": "*",      # suppressed / less than 0.5
    "-": "-",      # nil or negligible
    "–": "-",
    ":": "..",
    "n/a": "z",
    "na": "z",
    "+": "+",      # seen in ONS Table P3 (City of London rates) where the notes promise [u1]
}
MARKER_MEANING = {
    "x": "not available", "u": "suppressed (small base)", "z": "not applicable", "c": "confidential",
    "..": "not available", "*": "suppressed", "-": "nil or negligible",
    "+": "undocumented marker (treated as suppressed)",
}
_NOTE = re.compile(r"\s*\[\s*(?:note|notes)\s*([0-9 ,]+)\]\s*", re.I)
_ANY_BRACKET = re.compile(r"\s*\[[^\]]*\]\s*")


class Value(NamedTuple):
    value: float | None
    marker: str | None   # canonical suppression code (see SUPPRESSION_MARKERS) or None
    unit: str | None     # "percent" when the text carried a %; else None


def parse_value(raw: object) -> Value:
    """Parse one statistical cell.

    >>> parse_value("1,234")
    Value(value=1234.0, marker=None, unit=None)
    >>> parse_value("[u]")
    Value(value=None, marker='u', unit=None)
    """
    if raw is None:
        return Value(None, None, None)
    if isinstance(raw, bool):
        raise ValueError(f"boolean is not a statistic: {raw!r}")
    if isinstance(raw, (int, float)):
        if isinstance(raw, float) and math.isnan(raw):
            return Value(None, None, None)
        return Value(float(raw), None, None)
    s = str(raw).strip().replace(" ", " ")
    if s == "":
        return Value(None, None, None)
    key = re.sub(r"[\[\]\s]", "", s).lower()
    if key in SUPPRESSION_MARKERS:
        return Value(None, SUPPRESSION_MARKERS[key], None)
    unit = None
    t = _ANY_BRACKET.sub("", s)            # "123 [r]" revision / note markers
    t = re.sub(r"[†‡*]+$", "", t)  # footnote daggers / asterisks glued to a number
    if t.endswith("%"):
        unit, t = "percent", t[:-1]
    t = t.replace(",", "").replace("£", "").strip()
    if re.fullmatch(r"\(\s*-?\d+(\.\d+)?\s*\)", t):  # accounting negatives "(12)"
        t = "-" + t.strip("() ")
    try:
        return Value(float(t), None, unit)
    except ValueError:
        raise ValueError(f"not a statistic: {raw!r}") from None


def notes_in(label: object) -> list[int]:
    """Footnote numbers referenced in a label: ``"Rate [note 1, 2]"`` -> ``[1, 2]``."""
    out: list[int] = []
    for m in _NOTE.finditer(str(label or "")):
        out += [int(n) for n in re.findall(r"\d+", m.group(1))]
    return out


def clean_label(label: object) -> str:
    """Strip footnote markers, newlines and stray spaces from a header or row label.

    >>> clean_label("Total recorded crime\\n (excluding fraud) \\n[note 2]")
    'Total recorded crime (excluding fraud)'
    """
    s = str(label if label is not None else "")
    s = _NOTE.sub(" ", s)
    s = re.sub(r"\[\s*note[^\]]*\]", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def area_key(name: object) -> str:
    """Join key for geography names across publishers.

    ``"Devon & Cornwall"`` (MoJ), ``"Devon and Cornwall"`` (ONS) and ``"devon-and-cornwall"``
    (police.uk force id) all -> ``"devon and cornwall"``.
    """
    s = clean_label(name).lower().replace("&", " and ").replace("-", " ")
    s = re.sub(r"[^a-z0-9 ]", "", s)
    s = re.sub(r"\bpolice\b", "", s)  # "Metropolitan Police" (ONS/MoJ) vs "metropolitan" (police.uk)
    return re.sub(r"\s+", " ", s).strip()
