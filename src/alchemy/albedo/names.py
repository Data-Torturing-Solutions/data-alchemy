"""Company / business name normalisation.

Real pairs from the snapshot that must normalise to the same key (FSA vs Companies House):

* ``2 Care UK Ltd`` / ``2 CARE UK LIMITED``                 (LTD vs LIMITED)
* ``C & J Stores Ltd`` / ``C J STORES LIMITED``             (& between initials)
* ``G&N International Limited`` / ``G. & N. INTERNATIONAL LIMITED``
* ``LA Chicken Bournemouth Ltd`` / ``L A CHICKEN (BOURNEMOUTH) LTD``
* ``Lets Mix Ltd`` / ``LET’S MIX LTD``                      (curly apostrophe)
* ``Live on Cafe and Bakery Limited`` / ``LIVE ON CAFE & BAKERY LIMITED``
* ``Little Dreamers Nursery and Preschool LTD`` / ``... PRE-SCHOOL LIMITED``

Plus Companies House oddities: ``LIMITED(THE)``, ``C.I.C.``, ``LTD.``; and FSA trading names:
``Srinikasri Limited trading as Bon Bon Premier``, ``Serene Care T/A Abbey Rose``,
``Fernbrook Lodge (Care South Ltd)``, ``Fleetwey Limited - Moonfleet Bowls``,
``China China [Yuanju Ltd]``.
"""

from __future__ import annotations

import re
import unicodedata

# Legal-form suffixes (after punctuation removal, upper case), longest first.
LEGAL_FORMS: list[tuple[str, str]] = [
    ("PUBLIC LIMITED COMPANY", "PLC"),
    ("COMMUNITY INTEREST COMPANY", "CIC"),
    ("LIMITED LIABILITY PARTNERSHIP", "LLP"),
    ("LIMITED PARTNERSHIP", "LP"),
    ("CYFYNGEDIG", "LIMITED"),
    ("CYF", "LIMITED"),
    ("LIMITED", "LIMITED"),
    ("LTD", "LIMITED"),
    ("PLC", "PLC"),
    ("LLP", "LLP"),
    ("CIC", "CIC"),
    ("CIO", "CIO"),
    ("LP", "LP"),
    ("UNLIMITED", "UNLIMITED"),
]
_LEGAL_RE = re.compile(r"\b(" + "|".join(re.escape(k) for k, _ in LEGAL_FORMS) + r")\b")
_LEGAL_TAIL = re.compile(r"(?:\s+\b(?:" + "|".join(re.escape(k) for k, _ in LEGAL_FORMS) + r"))+\s*$")
# "trading as", "t/a", "t/as", "T.A." - but NOT a bare word "TA" (a surname, "Coffee Ta Shop")
_TRADING_AS = re.compile(r"\s*(?:,|-|–)?\s*\b(?:also\s+)?(?:t\s*/\s*as?\b|trading\s+as\b|t\.\s?a\.(?!\w))\.?\s*", re.I)

STOPWORDS = {"THE", "AND", "OF"}


def clean_text(s: object) -> str:
    """Unicode-normalise, straighten quotes/dashes, collapse whitespace, upper-case."""
    if s is None:
        return ""
    t = unicodedata.normalize("NFKC", str(s))
    t = (t.replace("’", "'").replace("‘", "'").replace("`", "'")
          .replace("“", '"').replace("”", '"')
          .replace("–", "-").replace("—", "-").replace(" ", " "))
    # strip accents (Café -> Cafe)
    t = "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def split_trading_as(name: object) -> tuple[str, list[str]]:
    """``"Srinikasri Limited trading as Bon Bon Premier"`` -> (``"Srinikasri Limited"``, [``"Bon Bon Premier"``]).

    Multiple trading names after the marker are split on commas / ' and '.
    """
    s = re.sub(r"\s+", " ", str(name or "")).strip()
    parts = _TRADING_AS.split(s, maxsplit=1)
    if len(parts) == 1 or not parts[0].strip() or not parts[1].strip():
        return s, []
    head, tail = parts[0].strip(" -,"), parts[1].strip(" -,")
    trading = [t.strip() for t in re.split(r",|\s+and\s+", tail) if t.strip()]
    return head, trading


def legal_form(name: object) -> str | None:
    """The legal form signalled by the name (``"LIMITED"``, ``"PLC"``, ...), else ``None``."""
    t = _punct_to_space(clean_text(name))
    found = None
    for m in _LEGAL_RE.finditer(t):
        found = dict(LEGAL_FORMS)[m.group(1)]
    return found


def _punct_to_space(t: str) -> str:
    t = re.sub(r"(?<=\w)'(?=\w)", "", t)          # LET'S -> LETS, HAMILTON'S -> HAMILTONS
    t = re.sub(r"(?<=\w)-(?=\w)", "", t)          # PRE-SCHOOL -> PRESCHOOL
    t = re.sub(r"\b([A-Z])\.(?=[A-Z]\b|\s|$)", r"\1 ", t)  # C.I.C. -> C I C, G. -> G
    t = t.replace("&", " AND ").replace("+", " AND ")
    t = re.sub(r"[^A-Z0-9 ]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # rejoin runs of single letters: "L A CHICKEN" -> "LA CHICKEN", "C I C" -> "CIC",
    # "C AND J" -> "CJ" (initials joined by AND), "G AND N" -> "GN"
    t = re.sub(r"\b([A-Z0-9])(?: AND (?=[A-Z0-9]\b))", r"\1 ", t)
    t = re.sub(r"\b(?:[A-Z] )+[A-Z]\b", lambda m: m.group(0).replace(" ", ""), t)
    return t


def normalise_company_name(name: object, *, drop_legal_form: bool = True, drop_the: bool = True) -> str:
    """Canonical matching key for a company / business name.

    >>> normalise_company_name("G. & N. INTERNATIONAL LIMITED")
    'GN INTERNATIONAL'
    >>> normalise_company_name("LIVE ON CAFE & BAKERY LIMITED")
    'LIVE ON CAFE AND BAKERY'
    """
    t = _punct_to_space(clean_text(name))
    t = re.sub(r"\bLIMITED THE$", "LIMITED", t)  # "...LIMITED(THE)"
    t = re.sub(r"\bTHE$", "", t).strip()
    if drop_the:
        t = re.sub(r"^THE\b\s*", "", t)
    if drop_legal_form:
        t = _LEGAL_TAIL.sub("", t).strip()
    t = re.sub(r"\bCOMPANY\b", "CO", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def name_tokens(name: object) -> list[str]:
    """Distinct informative tokens of the normalised name (no stopwords, no legal form)."""
    out: list[str] = []
    for tok in normalise_company_name(name).split():
        if tok not in STOPWORDS and tok not in out:
            out.append(tok)
    return out


_BRACKETED = re.compile(r"[\(\[]([^\)\]]*)[\)\]]")


def candidate_legal_names(name: object) -> list[str]:
    """All plausible legal-entity names hidden in a free-text business name, normalised.

    FSA business names are what is on the shop sign, sometimes with the operator's legal name
    tacked on. We generate every reading and let the matcher score the best one:

    * the whole name;
    * each side of "trading as" / "T/A";
    * a bracketed part that carries a legal form: ``Fernbrook Lodge (Care South Ltd)`` -> ``CARE SOUTH``;
    * the name cut just after its legal form: ``Fleetwey Limited - Moonfleet Bowls`` -> ``FLEETWEY``;
    * the name with bracketed qualifiers removed: ``EVERSHOT FARMS LTD (DEER)`` -> ``EVERSHOT FARMS``.
    """
    raw = re.sub(r"\s+", " ", str(name or "")).strip()
    cands: list[str] = [raw]
    head, trading = split_trading_as(raw)
    if trading:
        cands += [head, *trading]
    for part in list(cands):
        for m in _BRACKETED.finditer(part):
            inner = m.group(1)
            if _LEGAL_RE.search(_punct_to_space(clean_text(inner))):
                cands.append(inner)
        no_brackets = _BRACKETED.sub(" ", part)
        if no_brackets.strip() != part:
            cands.append(no_brackets)
        cu = clean_text(part)
        m = re.search(r"^(.*?\b(?:LIMITED|LTD|PLC|LLP|CIC)\b\.?)\s*[,\-:;]", cu)
        if m:
            cands.append(m.group(1))
    out: list[str] = []
    for c in cands:
        n = normalise_company_name(c)
        if n and n not in out:
            out.append(n)
    return out
