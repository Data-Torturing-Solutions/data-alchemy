"""UK postcode and address normalisation.

Real lead from the snapshot:

* FSA: ``"Dt11 7ed"``, ``"dt117ag"``, ``"BH20 7nx"``, ``"DT66AP"``, a bare district ``"BH1"``.
* Companies House: ``"BH 4 8DT"``, ``"BH5 2 HT"``, ``"BH241EL"``, ``"BH1X 0LT"`` (invalid);
  county field ``"DORSET,"``, ``"DOREST"``, ``"HANTS"``, ``"SELECT"`` (a web-form placeholder);
  shifted fields (town in AddressLine2, county in PostTown).
* FSA free-text address lines: ``"Deverel Farm Deverel Farm Road"``.
"""

from __future__ import annotations

import re
from typing import Iterable, NamedTuple

from alchemy.albedo.names import clean_text

# Simplified but strict UK postcode pattern (outward + inward). Inward unit letters exclude CIKMOV.
_PC_FULL = re.compile(r"^([A-Z]{1,2}[0-9][A-Z0-9]?) ([0-9][ABD-HJLNP-UW-Z]{2})$")
_PC_OUTWARD = re.compile(r"^[A-Z]{1,2}[0-9][A-Z0-9]?$")
_PC_ANYWHERE = re.compile(r"\b([A-Z]{1,2}[0-9][A-Z0-9]?)\s*([0-9][A-Z]{2})\b")


class Postcode(NamedTuple):
    raw: str | None
    postcode: str | None     # "DT11 7ED" when valid, else None
    valid: bool
    area: str | None         # "DT"
    district: str | None     # "DT11"   (outward code; also set for a bare "BH1")
    sector: str | None       # "DT11 7" (outward + first inward digit)
    issue: str | None        # why it is invalid / what was fixed


# Outward codes ending in a letter (A9A / AA9A) exist only in central London (EC1A, SW1A, W1A ...).
_LONDON_LETTER_SUFFIX_AREAS = {"E", "EC", "N", "NW", "SE", "SW", "W", "WC"}


def _outward_ok(out: str) -> bool:
    if out[-1].isalpha():
        return re.match(r"[A-Z]+", out)[0] in _LONDON_LETTER_SUFFIX_AREAS
    return True


def normalise_postcode(raw: object) -> Postcode:
    """Normalise a UK postcode: upper case, single space before the inward code.

    >>> normalise_postcode("dt117ag").postcode
    'DT11 7AG'
    >>> normalise_postcode("BH5 2 HT").postcode
    'BH5 2HT'
    """
    if raw is None or str(raw).strip() == "":
        return Postcode(None, None, False, None, None, None, "missing")
    r = str(raw)
    s = re.sub(r"[^A-Za-z0-9]", "", r).upper()
    issue = None
    if s != r.replace(" ", "").upper() or r != r.strip():
        issue = "punctuation"
    if _PC_OUTWARD.match(s) and _outward_ok(s):
        area = re.match(r"[A-Z]+", s)[0]
        return Postcode(r, None, False, area, s, None, "outward code only")
    if len(s) >= 5:
        out, inw = s[:-3], s[-3:]
        # common typo: letter O for zero as the first inward character
        if inw[0] == "O":
            inw = "0" + inw[1:]
            issue = "O for 0"
        cand = f"{out} {inw}"
        if _PC_FULL.match(cand) and _outward_ok(out):
            if issue is None and cand != r:
                issue = "reformatted"
            area = re.match(r"[A-Z]+", out)[0]
            return Postcode(r, cand, True, area, out, f"{out} {inw[0]}", issue)
    area_m = re.match(r"[A-Z]+", s)
    return Postcode(r, None, False, area_m[0] if area_m else None, None, None, "invalid format")


def find_postcode(text: object) -> str | None:
    """First valid-looking postcode inside free text (FSA names sometimes carry one)."""
    t = clean_text(text)
    for m in _PC_ANYWHERE.finditer(t):
        pc = normalise_postcode(m.group(1) + m.group(2))
        if pc.valid:
            return pc.postcode
    return None


# --- counties ---------------------------------------------------------------------------
KNOWN_COUNTIES = {
    "DORSET": "DORSET", "DOREST": "DORSET", "DORSETSHIRE": "DORSET", "DORSET UK": "DORSET",
    "HAMPSHIRE": "HAMPSHIRE", "HANTS": "HAMPSHIRE", "HANTSHIRE": "HAMPSHIRE",
    "WILTSHIRE": "WILTSHIRE", "WILTS": "WILTSHIRE", "SOMERSET": "SOMERSET", "DEVON": "DEVON",
}
PLACEHOLDERS = {"SELECT", "PLEASE SELECT", "N/A", "NA", "NONE", "UNKNOWN", "-", "."}
TOWNS_NOT_COUNTIES = {"BOURNEMOUTH", "POOLE", "CHRISTCHURCH", "WEYMOUTH", "DORCHESTER", "BRIDPORT",
                      "WIMBORNE", "FERNDOWN", "SWANAGE", "SHERBORNE", "BLANDFORD", "WAREHAM"}


def normalise_county(raw: object) -> str | None:
    """``"DORSET,"`` / ``"DOREST"`` -> ``DORSET``; ``"HANTS"`` -> ``HAMPSHIRE``;
    ``"SELECT"`` and towns in the county field -> ``None``."""
    t = re.sub(r"[^A-Z ]", "", clean_text(raw)).strip()
    t = re.sub(r"\s+", " ", t)
    if not t or t in PLACEHOLDERS or t in TOWNS_NOT_COUNTIES:
        return None
    if t in KNOWN_COUNTIES:
        return KNOWN_COUNTIES[t]
    from rapidfuzz import fuzz, process  # typo tolerance (one transposition etc.)
    best = process.extractOne(t, list(KNOWN_COUNTIES), scorer=fuzz.ratio)
    if best and best[1] >= 85:
        return KNOWN_COUNTIES[best[0]]
    return t


# --- address lines ----------------------------------------------------------------------
STREET_ABBREV = {
    "RD": "ROAD", "ST": "STREET", "AVE": "AVENUE", "AV": "AVENUE", "DR": "DRIVE", "LN": "LANE",
    "CL": "CLOSE", "CRES": "CRESCENT", "CRESC": "CRESCENT", "PL": "PLACE", "SQ": "SQUARE",
    "TER": "TERRACE", "TERR": "TERRACE", "GDNS": "GARDENS", "GRN": "GREEN", "CT": "COURT",
    "PDE": "PARADE", "HSE": "HOUSE", "BLDGS": "BUILDINGS", "IND": "INDUSTRIAL", "EST": "ESTATE",
    "WY": "WAY", "PK": "PARK", "HWY": "HIGHWAY", "STN": "STATION", "UNT": "UNIT",
}
COUNTY_WORDS = {"DORSET", "HAMPSHIRE", "HANTS", "WILTSHIRE", "UNITED KINGDOM", "UK", "ENGLAND", "GB",
                "GREAT BRITAIN"}


def _expand(tokens: list[str]) -> list[str]:
    out = []
    for i, tok in enumerate(tokens):
        if tok == "ST":
            # "ST" before a name is SAINT ("ST JAMES ROAD"), at the end it is STREET ("HIGH ST")
            nxt = tokens[i + 1] if i + 1 < len(tokens) else None
            out.append("SAINT" if nxt and nxt not in STREET_ABBREV and not nxt.isdigit() else "STREET")
        elif tok == "DR":
            # "DR" ends a street name ("PARK DR"); anywhere else it is a title ("DR BROWN ROAD")
            out.append("DRIVE" if i == len(tokens) - 1 else tok)
        else:
            out.append(STREET_ABBREV.get(tok, tok))
    return out


def _dedupe_repeats(tokens: list[str]) -> list[str]:
    """Remove an immediately repeated phrase: DEVEREL FARM DEVEREL FARM ROAD -> DEVEREL FARM ROAD."""
    changed = True
    while changed:
        changed = False
        n = len(tokens)
        for size in range(min(4, n // 2), 0, -1):
            for i in range(0, n - 2 * size + 1):
                if tokens[i:i + size] == tokens[i + size:i + 2 * size]:
                    tokens = tokens[:i + size] + tokens[i + 2 * size:]
                    changed = True
                    break
            if changed:
                break
    return tokens


def standardise_address(lines: Iterable[object], *, postcode: str | None = None) -> str:
    """Join address lines into one canonical upper-case string without county/country noise
    or the postcode itself; expand street abbreviations; drop repeated phrases and empty parts.

    >>> standardise_address(["Deverel Farm Deverel Farm Road", None, "Milborne St Andrew", "Dorset"])
    'DEVEREL FARM ROAD, MILBORNE SAINT ANDREW'
    """
    parts: list[str] = []
    for line in lines:
        t = clean_text(line)
        if not t:
            continue
        t = re.sub(r"(?<=\w)'(?=\w)", "", t)
        t = re.sub(r"[^A-Z0-9/ \-]", " ", t)
        t = re.sub(r"\s+", " ", t).strip(" -")
        if not t or t in COUNTY_WORDS or t in PLACEHOLDERS:
            continue
        if postcode and t.replace(" ", "") == postcode.replace(" ", ""):
            continue
        toks = _dedupe_repeats(_expand(t.split()))
        t = " ".join(toks)
        if t and t not in parts:
            parts.append(t)
    return ", ".join(parts)


_FLAT_PREFIX = re.compile(r"^(?:FLAT|SUITE|APARTMENT|APT|ROOM)\s+\d+[A-Z]?\b[\s,]*")


def house_number(address: str) -> str | None:
    """Leading premises number (``"12A HIGH STREET"`` -> ``"12A"``; ``"UNIT 4, ..."`` -> ``"4"``).

    A flat/suite number is not the premises number: ``"FLAT 2, 10 HIGH STREET"`` -> ``"10"``
    (and ``"FLAT 2, ROSE HOUSE"`` -> ``None``).
    """
    a = _FLAT_PREFIX.sub("", address or "")
    m = re.search(r"(?:^|\bUNIT\s+)(\d+[A-Z]?)\b", a)
    return m.group(1) if m else None
