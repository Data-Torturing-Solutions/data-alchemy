"""Companies House free 'BasicCompanyData' bulk product, filtered to the demo area.

The full product is ~7 zips of ~70 MB (~400 MB CSV each, ~5.7M companies). We do not
keep it: each part is streamed to a temp file, scanned once, and only rows whose
``RegAddress.PostCode`` is in a configured postcode *area* (e.g. DT, BH) are landed.

Filtered rows are written **byte-for-byte as they appear in the source CSV** (records
are reassembled by quote balancing so embedded newlines survive), so the landing zone
still shows the original lead: header names with leading spaces, dd/mm/yyyy dates,
upper-case names, free-text addresses.

Note: postcode *area* is the leading letters of the postcode. ``BH`` also covers parts
of Hampshire (e.g. Ringwood, New Milton) and ``DT`` is all Dorset; rows with a blank or
malformed postcode are not kept (a known gap, documented in docs/SOURCES.md).
"""

from __future__ import annotations

import csv
import io
import re
import tempfile
import zipfile
from pathlib import Path
from typing import Any, BinaryIO, Iterator
from urllib.parse import urljoin

from alchemy.nigredo.landing import read_manifest

PART_RE = re.compile(r'href="([^"]*BasicCompanyData-(\d{4}-\d{2}-\d{2})-part(\d+)_(\d+)\.zip)"')
AREA_RE = re.compile(r"^([A-Z]{1,2})[0-9]")


def postcode_area(pc: str) -> str | None:
    m = AREA_RE.match(pc.strip().upper().replace(" ", ""))
    return m.group(1) if m else None


def find_parts(index_html: str, base_url: str) -> list[tuple[int, str, str]]:
    seen: dict[int, tuple[int, str, str]] = {}
    for m in PART_RE.finditer(index_html):
        href, day, part, _n = m.groups()
        seen[int(part)] = (int(part), urljoin(base_url, href), day)
    return [seen[k] for k in sorted(seen)]


def iter_records(fh: BinaryIO) -> Iterator[bytes]:
    """Yield raw CSV records (bytes, including line ending), joining physical lines while
    a quoted field is still open."""
    buf: list[bytes] = []
    quotes = 0
    for line in fh:
        buf.append(line)
        quotes += line.count(b'"')
        if quotes % 2 == 0:
            yield b"".join(buf)
            buf, quotes = [], 0
    if buf:
        yield b"".join(buf)


def parse_record(raw: bytes) -> list[str]:
    text = raw.decode("utf-8", errors="replace")
    return next(csv.reader(io.StringIO(text)), [])


def filter_csv(src: BinaryIO, out: BinaryIO, areas: set[str]) -> dict[str, int]:
    """Copy the header and the records whose RegAddress.PostCode is in ``areas``."""
    recs = iter_records(src)
    header_raw = next(recs)
    header = [h.strip() for h in parse_record(header_raw)]
    idx = header.index("RegAddress.PostCode")
    out.write(header_raw)
    stats = {"rows_in": 0, "rows_out": 0, "malformed": 0}
    # cheap byte-level prefilter: a quoted field starting with one of the areas + digit
    alt = b"|".join(re.escape(a.encode()) for a in sorted(areas))
    quick = re.compile(rb'"\s*(?:' + alt + rb')\s*[0-9]', re.I)
    for raw in recs:
        stats["rows_in"] += 1
        if not quick.search(raw):
            continue
        row = parse_record(raw)
        if len(row) <= idx:
            stats["malformed"] += 1
            continue
        if postcode_area(row[idx]) in areas:
            out.write(raw)
            stats["rows_out"] += 1
    return stats


def _previous(raw_dir: Path, url: str) -> dict[str, Any] | None:
    prev = [r for r in read_manifest(raw_dir, "companies_house") if r.get("source_zip_url") == url]
    return prev[-1] if prev else None


def fetch(ctx) -> dict[str, Any]:
    client, land, log, s = ctx.client, ctx.landing, ctx.log, ctx.settings
    areas = {a.upper() for a in s.get("postcode_areas", [])}
    index_url = s.get("index_url", "https://download.companieshouse.gov.uk/en_output.html")
    idx = client.get(index_url)
    land.write("en_output.html", idx.content, url=idx.url, params={}, status=idx.status, etag=idx.etag,
               last_modified=idx.last_modified, kind="index")
    parts = find_parts(idx.content.decode("utf-8", errors="replace"), index_url)
    expected = int(s.get("parts", 7))
    if len(parts) != expected:
        raise RuntimeError(f"expected {expected} BasicCompanyData parts, found {len(parts)}")
    tmpdir = Path(tempfile.mkdtemp(prefix="ch_", dir=land.raw_dir))
    summary: dict[str, Any] = {"product_date": parts[0][2], "areas": sorted(areas), "parts": []}
    try:
        for part, url, day in parts:
            prev = _previous(land.raw_dir, url)
            zpath = tmpdir / f"part{part}.zip"
            f = client.download(url, zpath, etag=prev.get("source_zip_etag") if prev else None)
            name = f"BasicCompanyData-{day}-part{part}_{expected}.{'_'.join(sorted(areas))}.csv"
            if f.not_modified and prev:
                src = land.raw_dir / prev["path"]
                out = tmpdir / name
                out.write_bytes(src.read_bytes())
                stats = {"rows_in": prev.get("rows_in"), "rows_out": prev.get("rows"), "malformed": prev.get("malformed")}
                status: int | str = 304
            else:
                zsize = zpath.stat().st_size
                out = tmpdir / name
                with zipfile.ZipFile(zpath) as zf:
                    member = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
                    with zf.open(member) as src_fh, open(out, "wb") as out_fh:
                        stats = filter_csv(src_fh, out_fh, areas)
                zpath.unlink()
                status = f.status
                log(f"companies_house: part {part}: {stats['rows_out']:,}/{stats['rows_in']:,} rows kept "
                    f"(zip {zsize/1e6:.0f} MB discarded)")
            land.adopt(name, out, url=url, params={"postcode_areas": sorted(areas), "filter": "RegAddress.PostCode area"},
                       status=status, etag=f.etag, last_modified=f.last_modified, kind="companies_csv",
                       rows=stats["rows_out"], rows_in=stats["rows_in"], malformed=stats["malformed"],
                       source_zip_url=url, source_zip_etag=f.etag, part=part)
            summary["parts"].append({"part": part, **stats})
    finally:
        for p in tmpdir.glob("*"):
            p.unlink()
        tmpdir.rmdir()
    summary["rows_kept"] = sum(p["rows_out"] or 0 for p in summary["parts"])
    summary["rows_scanned"] = sum(p["rows_in"] or 0 for p in summary["parts"])
    return summary
