"""Readers: one per source. Each parses the landed raw files of the current run (see
``nigredo.current_run``) and returns a :class:`pyarrow.Table` for the silver layer."""

from __future__ import annotations

import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

import pyarrow as pa

from alchemy import nigredo
from alchemy.albedo.addresses import (
    find_postcode,
    house_number,
    normalise_county,
    normalise_postcode,
    standardise_address,
)
from alchemy.albedo.dates import to_date
from alchemy.albedo.names import (
    candidate_legal_names,
    legal_form,
    name_tokens,
    normalise_company_name,
    split_trading_as,
)
from alchemy.config import Config


def _run(cfg: Config, source: str):
    run = nigredo.current_run(cfg, source)
    if run is None:
        raise RuntimeError(f"{source}: no landed run; run `alchemy nigredo` first")
    return run


def _f(v: Any) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


# ------------------------------------------------------------------------------------- fsa
FSA_SCHEMA = pa.schema([
    ("fhrsid", pa.int64()), ("la_business_id", pa.string()), ("business_name", pa.string()),
    ("business_type", pa.string()), ("business_type_id", pa.int64()),
    ("address_line1", pa.string()), ("address_line2", pa.string()), ("address_line3", pa.string()),
    ("address_line4", pa.string()), ("address", pa.string()), ("house_number", pa.string()),
    ("postcode_raw", pa.string()), ("postcode", pa.string()), ("postcode_valid", pa.bool_()),
    ("postcode_issue", pa.string()), ("postcode_area", pa.string()), ("postcode_district", pa.string()),
    ("postcode_sector", pa.string()),
    ("rating_value_raw", pa.string()), ("rating_numeric", pa.int64()), ("rating_status", pa.string()),
    ("rating_date", pa.date32()), ("hygiene_score", pa.int64()), ("structural_score", pa.int64()),
    ("confidence_score", pa.int64()), ("new_rating_pending", pa.bool_()),
    ("local_authority_code", pa.string()), ("local_authority_name", pa.string()),
    ("scheme_type", pa.string()), ("latitude", pa.float64()), ("longitude", pa.float64()),
    ("name_norm", pa.string()), ("name_tokens", pa.list_(pa.string())),
    ("name_candidates", pa.list_(pa.string())), ("trading_names", pa.list_(pa.string())),
    ("legal_form", pa.string()), ("extract_date", pa.date32()), ("run_id", pa.string()),
])

RATING_STATUS = {
    "exempt": "exempt", "awaitinginspection": "awaiting_inspection",
    "awaitingpublication": "awaiting_publication", "pass": "pass",
    "improvementrequired": "improvement_required", "passandeatsafe": "pass_and_eat_safe",
}


def _int(v: Any) -> int | None:
    try:
        return int(v) if v not in (None, "") else None
    except ValueError:
        return None


def rating(raw: str | None) -> tuple[int | None, str]:
    """FHRS ``RatingValue`` mixes numbers and words -> (0..5 or None, status)."""
    s = (raw or "").strip()
    if s.isdigit():
        return int(s), "rated"
    key = re.sub(r"[^a-z]", "", s.lower())
    return None, RATING_STATUS.get(key, key or "missing")


def read_fsa(cfg: Config) -> pa.Table:
    run = _run(cfg, "fsa")
    rows: list[dict[str, Any]] = []
    for rec, path in run.files():
        if rec.get("kind") != "establishments_xml":
            continue
        root = ET.parse(path).getroot()
        extract = to_date(root.findtext("Header/ExtractDate"))
        for e in root.iter("EstablishmentDetail"):
            g = {c.tag: (c.text or "").strip() for c in e if len(c) == 0}
            scores = e.find("Scores")
            geo = e.find("Geocode")
            name = g.get("BusinessName", "")
            lines = [g.get(f"AddressLine{i}") or None for i in range(1, 5)]
            pc = normalise_postcode(g.get("PostCode"))
            if not pc.valid:  # some FSA names/addresses carry the postcode in free text
                alt = find_postcode(" ".join(x for x in lines if x)) or find_postcode(name)
                if alt:
                    pc = normalise_postcode(alt)._replace(raw=g.get("PostCode") or None,
                                                          issue="recovered from free text")
            addr = standardise_address(lines, postcode=pc.postcode)
            num, status = rating(g.get("RatingValue"))
            _, trading = split_trading_as(name)
            rows.append({
                "fhrsid": int(g["FHRSID"]),
                "la_business_id": g.get("LocalAuthorityBusinessID") or None,
                "business_name": name,
                "business_type": g.get("BusinessType"),
                "business_type_id": _int(g.get("BusinessTypeID")),
                "address_line1": lines[0], "address_line2": lines[1],
                "address_line3": lines[2], "address_line4": lines[3],
                "address": addr or None,
                "house_number": house_number(addr),
                "postcode_raw": pc.raw, "postcode": pc.postcode, "postcode_valid": pc.valid,
                "postcode_issue": pc.issue, "postcode_area": pc.area,
                "postcode_district": pc.district, "postcode_sector": pc.sector,
                "rating_value_raw": g.get("RatingValue"), "rating_numeric": num, "rating_status": status,
                "rating_date": to_date(g.get("RatingDate")),
                "hygiene_score": _int(scores.findtext("Hygiene")) if scores is not None else None,
                "structural_score": _int(scores.findtext("Structural")) if scores is not None else None,
                "confidence_score": _int(scores.findtext("ConfidenceInManagement")) if scores is not None else None,
                "new_rating_pending": (g.get("NewRatingPending", "").lower() == "true"),
                "local_authority_code": g.get("LocalAuthorityCode"),
                "local_authority_name": g.get("LocalAuthorityName"),
                "scheme_type": g.get("SchemeType"),
                "latitude": _f(geo.findtext("Latitude")) if geo is not None else None,
                "longitude": _f(geo.findtext("Longitude")) if geo is not None else None,
                "name_norm": normalise_company_name(name),
                "name_tokens": name_tokens(name),
                "name_candidates": candidate_legal_names(name),
                "trading_names": trading,
                "legal_form": legal_form(name),
                "extract_date": extract,
                "run_id": run.run_id,
            })
    return pa.Table.from_pylist(rows, schema=FSA_SCHEMA)


# ------------------------------------------------------------------------- companies house
CH_SCHEMA = pa.schema([
    ("company_number", pa.string()), ("company_name", pa.string()), ("name_norm", pa.string()),
    ("name_tokens", pa.list_(pa.string())), ("legal_form", pa.string()),
    ("care_of", pa.string()), ("po_box", pa.string()), ("address_line1", pa.string()),
    ("address_line2", pa.string()), ("post_town", pa.string()), ("county_raw", pa.string()),
    ("county", pa.string()), ("country", pa.string()), ("address", pa.string()),
    ("house_number", pa.string()),
    ("postcode_raw", pa.string()), ("postcode", pa.string()), ("postcode_valid", pa.bool_()),
    ("postcode_issue", pa.string()), ("postcode_area", pa.string()), ("postcode_district", pa.string()),
    ("postcode_sector", pa.string()),
    ("company_category", pa.string()), ("company_status", pa.string()), ("country_of_origin", pa.string()),
    ("dissolution_date", pa.date32()), ("incorporation_date", pa.date32()),
    ("accounts_category", pa.string()), ("accounts_last_made_up", pa.date32()),
    ("sic_codes", pa.list_(pa.string())), ("sic_texts", pa.list_(pa.string())),
    ("previous_names", pa.list_(pa.string())), ("conf_stmt_next_due", pa.date32()),
    ("uri", pa.string()), ("source_file", pa.string()), ("run_id", pa.string()),
])


def read_companies_house(cfg: Config) -> pa.Table:
    run = _run(cfg, "companies_house")
    rows: dict[str, dict[str, Any]] = {}
    for rec, path in run.files():
        if rec.get("kind") != "companies_csv":
            continue
        with open(path, newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = [h.strip() for h in next(reader)]  # header names have leading spaces
            for raw in reader:
                r = dict(zip(header, raw))
                name = r["CompanyName"]
                pc = normalise_postcode(r.get("RegAddress.PostCode"))
                lines = [r.get("RegAddress.AddressLine1"), r.get("RegAddress.AddressLine2"),
                         r.get("RegAddress.PostTown")]
                addr = standardise_address(lines, postcode=pc.postcode)
                sics = [r.get(f"SICCode.SicText_{i}", "") for i in range(1, 5)]
                sics = [s for s in sics if s.strip()]
                prev = [r.get(f"PreviousName_{i}.CompanyName", "") for i in range(1, 11)]
                rows[r["CompanyNumber"].strip()] = {
                    "company_number": r["CompanyNumber"].strip(),
                    "company_name": name,
                    "name_norm": normalise_company_name(name),
                    "name_tokens": name_tokens(name),
                    "legal_form": legal_form(name),
                    "care_of": r.get("RegAddress.CareOf") or None,
                    "po_box": r.get("RegAddress.POBox") or None,
                    "address_line1": r.get("RegAddress.AddressLine1") or None,
                    "address_line2": r.get("RegAddress.AddressLine2") or None,
                    "post_town": (r.get("RegAddress.PostTown") or "").strip() or None,
                    "county_raw": r.get("RegAddress.County") or None,
                    "county": normalise_county(r.get("RegAddress.County")),
                    "country": r.get("RegAddress.Country") or None,
                    "address": addr or None,
                    "house_number": house_number(addr),
                    "postcode_raw": pc.raw, "postcode": pc.postcode, "postcode_valid": pc.valid,
                    "postcode_issue": pc.issue, "postcode_area": pc.area,
                    "postcode_district": pc.district, "postcode_sector": pc.sector,
                    "company_category": r.get("CompanyCategory"),
                    "company_status": r.get("CompanyStatus"),
                    "country_of_origin": r.get("CountryOfOrigin") or None,
                    "dissolution_date": to_date(r.get("DissolutionDate")),
                    "incorporation_date": to_date(r.get("IncorporationDate")),
                    "accounts_category": r.get("Accounts.AccountCategory") or None,
                    "accounts_last_made_up": to_date(r.get("Accounts.LastMadeUpDate")),
                    "sic_codes": [s.split(" - ", 1)[0].strip() for s in sics],
                    "sic_texts": [s.split(" - ", 1)[-1].strip() for s in sics],
                    "previous_names": [p for p in prev if p.strip()],
                    "conf_stmt_next_due": to_date(r.get("ConfStmtNextDueDate")),
                    "uri": r.get("URI") or None,
                    "source_file": Path(rec["path"]).name,
                    "run_id": run.run_id,
                }
    return pa.Table.from_pylist(list(rows.values()), schema=CH_SCHEMA)
