"""Food Standards Agency FHRS: per-authority open-data XML files.

For each configured authority we land the API's authority record (``x-api-version: 2``)
and then the XML file it points at (``FileName``). The XML is the official open-data
product; the API record tells us its URL and ``LastPublishedDate``.
"""

from __future__ import annotations

from typing import Any

API = "https://api.ratings.food.gov.uk"
API_HEADERS = {"x-api-version": "2", "Accept": "application/json"}


def fetch(ctx) -> dict[str, Any]:
    client, land, log = ctx.client, ctx.landing, ctx.log
    summary: dict[str, Any] = {"authorities": []}
    for auth in ctx.settings.get("authorities", []):
        aid = int(auth["id"])
        a = client.get(f"{API}/Authorities/{aid}", headers=API_HEADERS)
        land.write(f"authority_{aid}.json", a.content, url=a.url, params={"id": aid}, status=a.status,
                   etag=a.etag, last_modified=a.last_modified, kind="authority")
        meta = a.json()
        xml_url = meta["FileName"]
        x = client.get(xml_url)
        code = meta.get("LocalAuthorityIdCode")
        n = x.content.count(b"<EstablishmentDetail>")
        land.write(f"FHRS{code}en-GB.xml", x.content, url=x.url, params={"authority_id": aid, "code": code},
                   status=x.status, etag=x.etag, last_modified=x.last_modified, kind="establishments_xml",
                   rows=n, authority=meta.get("Name"), last_published=meta.get("LastPublishedDate"))
        log(f"fsa: {meta.get('Name')}: {n} establishments ({len(x.content):,} bytes)")
        summary["authorities"].append({"id": aid, "name": meta.get("Name"), "establishments": n,
                                       "api_establishment_count": meta.get("EstablishmentCount"),
                                       "last_published": meta.get("LastPublishedDate")})
    return summary
