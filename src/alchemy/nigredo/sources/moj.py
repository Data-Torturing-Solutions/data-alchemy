"""One Ministry of Justice statistics table with an area breakdown.

Chosen table: *Knife and Offensive Weapon Sentencing Statistics* (quarterly, MoJ),
"main tables" workbook, Table 4 - offences resulting in a caution or sentence by police
force area, counts and rates per 100,000, annual (year ending June). See docs/SOURCES.md
for why it is a good Albedo showcase.

Discovery uses the GOV.UK search + content APIs, so the newest quarterly release is
picked up automatically: search -> publication content item -> attachment.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

SEARCH = "https://www.gov.uk/api/search.json"
CONTENT = "https://www.gov.uk/api/content"


def fetch(ctx) -> dict[str, Any]:
    client, land, log, s = ctx.client, ctx.landing, ctx.log, ctx.settings
    q = s["search_query"]
    params = {
        "q": q,
        "filter_organisations": "ministry-of-justice",
        "filter_content_store_document_type": "official_statistics",
        "order": "-public_timestamp",
        "count": "20",
        "fields": "title,link,public_timestamp",
    }
    sr = client.get(SEARCH, params=params)
    land.write("search.json", sr.content, url=sr.url, params=params, status=sr.status, etag=sr.etag,
               last_modified=sr.last_modified, kind="search")
    results = [r for r in sr.json().get("results", []) if r["title"].lower().startswith(q.lower())]
    if not results:
        raise RuntimeError(f"no GOV.UK statistics found for {q!r}")
    results.sort(key=lambda r: r.get("public_timestamp", ""), reverse=True)
    pub = results[0]
    c = client.get(CONTENT + pub["link"])
    land.write("publication.json", c.content, url=c.url, params={"link": pub["link"]}, status=c.status,
               etag=c.etag, last_modified=c.last_modified, kind="publication")
    attachments = c.json().get("details", {}).get("attachments", [])
    want = s.get("attachment_match", "main tables").lower()
    picks = [a for a in attachments if want in (a.get("title") or "").lower()
             and (a.get("url") or "").lower().endswith((".xlsx", ".ods", ".csv"))]
    if not picks:
        raise RuntimeError(f"no attachment matching {want!r} in {pub['link']}")
    att = picks[0]
    f = client.get(att["url"])
    name = urlsplit(att["url"]).path.rsplit("/", 1)[-1]
    land.write(name, f.content, url=f.url, params={}, status=f.status, etag=f.etag,
               last_modified=f.last_modified, kind="table_file", title=att.get("title"),
               publication=pub["title"], published=pub.get("public_timestamp"), table=s.get("table"))
    log(f"moj: {pub['title']} -> {name} ({len(f.content):,} bytes)")
    return {"publication": pub["title"], "published": pub.get("public_timestamp"), "file": name,
            "attachment_title": att.get("title"), "table": s.get("table")}
