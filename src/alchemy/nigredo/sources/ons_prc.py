"""ONS 'Crime in England and Wales: Police Force Area data tables' (xlsx).

Police recorded crime by Police Force Area and Community Safety Partnership (CSP).
The dataset page lists editions newest-first; we land the page itself (provenance) and
the newest edition's xlsx. This is the reference the assay compares police.uk against.
"""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import parse_qs, urljoin, urlsplit

LINK_RE = re.compile(r'href="(/file\?uri=[^"]+?\.xlsx)"', re.I)


def find_editions(page_html: str) -> list[str]:
    out: list[str] = []
    for m in LINK_RE.finditer(page_html):
        href = html.unescape(m.group(1))
        if href not in out:
            out.append(href)
    return out


def fetch(ctx) -> dict[str, Any]:
    client, land, log = ctx.client, ctx.landing, ctx.log
    page_url = ctx.settings["dataset_url"]
    page = client.get(page_url)
    land.write("dataset_page.html", page.content, url=page.url, params={}, status=page.status,
               etag=page.etag, last_modified=page.last_modified, kind="dataset_page")
    text = page.content.decode("utf-8", errors="replace")
    editions = find_editions(text)
    if not editions:
        raise RuntimeError(f"no xlsx editions found on {page_url}")
    href = editions[0]
    url = urljoin(page_url, href)
    uri = parse_qs(urlsplit(url).query).get("uri", [href])[0]
    name = uri.rsplit("/", 1)[-1]
    edition = uri.rstrip("/").split("/")[-2]
    x = client.get(url)
    land.write(name, x.content, url=x.url, params={"uri": uri}, status=x.status, etag=x.etag,
               last_modified=x.last_modified, kind="xlsx", edition=edition)
    plain = re.sub(r"<[^>]+>", " ", text)
    m = re.search(r"Release date:\s*([0-9]{1,2} [A-Za-z]+ [0-9]{4})", plain)
    log(f"ons_prc: edition {edition} -> {name} ({len(x.content):,} bytes)")
    return {"edition": edition, "file": name, "release_date": m.group(1) if m else None,
            "editions_listed": len(editions)}
