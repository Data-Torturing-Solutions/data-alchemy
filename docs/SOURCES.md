# Sources, licences and known quirks

Both sources are UK public sector information. Wherever the data is shown (README, deck,
reports, worker screens) include the attribution:

> Contains public sector information licensed under the Open Government Licence v3.0.
> https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

Source-specific attributions are listed below. Figures in this file were produced by the
Nigredo live run of **16 December 2026** (UTC), which is the run committed in `data/snapshot/`
(see `data/snapshot/SNAPSHOT.json` for run ids, file counts and sizes). Counts are raw counts
**as landed**, before any cleaning.

How we fetch: `src/alchemy/nigredo/` with a polite client (User-Agent
`data-alchemy-demo/0.1.0 (+https://github.com/Data-Torturing-Solutions/data-alchemy)`, robots.txt,
per-host rate limits from `alchemy.toml` (`[http.rate_per_s]`), retries with backoff honouring
`Retry-After`, conditional GET (ETag / If-Modified-Since) + on-disk cache, timeouts). The client's
behaviour on 429, 304 and robots.txt is covered by `tests/test_nigredo_polite.py`.

## How we acquire each source: bulk, API, scrape

There are three ways to get public data, and this pipeline uses each for what it is good at:

- **FSA: an API call, then a bulk file.** One call per council to
  `https://api.ratings.food.gov.uk/Authorities/{id}` returns the URL of that council's XML file, its
  `EstablishmentCount` and its `LastPublishedDate`. We then download the XML (the bulk product).
  The count is what the assay reconciles silver against (`fsa_count_<id>`), and the publish date
  feeds the freshness check (`fsa_fresh_<id>`).
- **Companies House: a scrape, then bulk zips.** There is no API for "this month's bulk files", so
  we fetch the download page `en_output.html` and read the `BasicCompanyData-...-partN_7.zip` links
  from its HTML. Each zip is then streamed to a temp file, filtered to DT/BH registered offices and
  deleted; only the filtered CSV is landed.
- **Why not the Companies House REST API?** It is the right tool for looking up one company, not for
  a register. Its documented limit is 600 requests per 5 minutes per key (2 a second): about
  9 hours for the 65,906 DT/BH companies, and about 33 days for the 5,702,148 companies in the bulk
  product, if you already knew every company number. The bulk product is one pass over 7 zips.

---

## 1. `fsa` - Food Standards Agency Food Hygiene Rating Scheme

| | |
|---|---|
| Publisher | Food Standards Agency |
| URLs | `https://api.ratings.food.gov.uk/Authorities/305` and `/Authorities/328` (header `x-api-version: 2`), then the XML each points to: `https://ratings.food.gov.uk/OpenDataFiles/FHRS085en-GB.xml` (Dorset), `FHRS872en-GB.xml` (Bournemouth, Christchurch and Poole) |
| Licence | Open Government Licence v3.0 (FSA's FHRS open data terms, https://ratings.food.gov.uk/open-data). Note: that page is JavaScript-rendered and the licence text was not machine-verified in this run. |
| Attribution | Contains public sector information licensed under the Open Government Licence v3.0 (Food Standards Agency). |
| Fetched | 2026-12-16 11:24 UTC, run `20261216T112427Z`; XML `ExtractDate` 2026-12-16 |
| Rows landed | 8,760 establishments: Dorset 5,138, BCP 3,622 (matches the API's `EstablishmentCount`) |

Known quirks (lead):
- `RatingValue` mixes numbers and words: `5` 6,469, `4` 376, `3` 108, `2` 21, `1` 13, `0` 3,
  `Exempt` 1,235, `AwaitingInspection` 532, `AwaitingPublication` 3.
- 1,770 establishments have no `RatingDate`; 2,058 have no `PostCode` (mobile caterers, private
  addresses withheld); 2,377 have an empty `<Geocode />`.
- Address lines are free text and inconsistently filled (e.g. `AddressLine1` "Deverel Farm Deverel
  Farm Road", no `AddressLine2`, county in `AddressLine4`).
- **Company name variants** vs Companies House (same postcode, from this snapshot):
  `2 Care UK Ltd` / `2 CARE UK LIMITED`; `C & J Stores Ltd` / `C J STORES LIMITED`;
  `G&N International Limited` / `G. & N. INTERNATIONAL LIMITED`;
  `LA Chicken Bournemouth Ltd` / `L A CHICKEN (BOURNEMOUTH) LTD`; `Lets Mix Ltd` / `LET’S MIX LTD`
  (curly apostrophe); `Little Dreamers Nursery and Preschool LTD` /
  `LITTLE DREAMERS NURSERY AND PRE-SCHOOL LIMITED`; `Live on Cafe and Bakery Limited` /
  `LIVE ON CAFE & BAKERY LIMITED`; `Dorset County Football Association Ltd, County Ground` /
  `DORSET COUNTY FOOTBALL ASSOCIATION LIMITED`. And plausible-looking traps that are probably
  **not** the same business: `3F Food Ltd` / `3F GYM LTD`, `Mariyam Foods Ltd` / `MARTHA FOODS LTD`
  (both share a postcode and score 75-85 on token-set similarity).

## 2. `companies_house` - Companies House Free Company Data Product (BasicCompanyData)

| | |
|---|---|
| Publisher | Companies House |
| URLs | index `https://download.companieshouse.gov.uk/en_output.html`; parts `https://download.companieshouse.gov.uk/BasicCompanyData-2026-12-16-part{1..7}_7.zip` (~52-74 MB zip, ~420 MB CSV each) |
| Licence | Companies House public register data, reused under the Open Government Licence v3.0. The download page itself does not state a licence; check Companies House's current terms before redistributing the full product. We commit only a filtered extract. |
| Attribution | Contains public sector information licensed under the Open Government Licence v3.0 (Companies House). |
| Fetched | 2026-12-16 11:27-11:28 UTC, run `20261216T112716Z`; product date 2026-12-16 |
| Filter | each part streamed to a temp file, scanned, deleted; kept rows whose `RegAddress.PostCode` postcode area is `DT` or `BH` (registered office, not trading address) |
| Rows | scanned 5,702,148; kept **65,906** (part1 9,882; part2 10,431; part3 9,350; part4 9,140; part5 9,839; part6 10,386; part7 6,878) |

Known quirks (lead):
- Header names have **leading spaces**: `" CompanyNumber"`, `" RegAddress.AddressLine2"`, `" PreviousName_1.CompanyName"`.
- Dates are `dd/mm/yyyy` (`IncorporationDate` "21/11/2003"), unlike FSA (`yyyy-mm-dd`).
- Names are upper case; suffix variants `... LTD` (29,412 rows) vs `... LIMITED` (34,097 rows).
- `RegAddress.County` spelling zoo: `DORSET`, `DORSET,`, `DOREST`, `HANTS` vs `HAMPSHIRE`, towns in
  the county field (`BOURNEMOUTH`, `POOLE`, `WEYMOUTH`) and even the web-form placeholder `SELECT`.
- Fields shifted: e.g. `"87 NORTH ROAD","POOLE","DORSET",""` (town in AddressLine2, county in PostTown)
  with postcode `BH1X 0LT`, which is not a valid postcode format.
- Postcodes: a few lowercase (6) or without the space (10).
- `BH` covers parts of Hampshire (Ringwood, New Milton, ...), so not every kept company is in Dorset;
  rows with blank/malformed postcodes are dropped by the filter (a known gap).
- **One building, many spellings.** The registered office is free text. BH16 6FA is the registered
  office of 3,628 companies, which write its first address line 314 different ways (240 after
  ignoring case, punctuation and spacing); even its post town comes as `POOLE`, `DORSET`,
  `POOLE, DORSET`, `LYTCHETT MATRAVERS`, `POOLE,` and `WAREHAM ROAD, POOLE`.
- **A long tail of registered offices.** 65,901 companies with a valid postcode sit at 11,890
  postcodes: 78 postcodes with 100 or more companies hold 38% of them, 4,942 postcodes hold exactly
  one. The registered office is where the post goes (often an accountant), not where the business is.

## Summary of "lead" for the deck

| Lead | Where |
|---|---|
| Two date formats (`yyyy-mm-dd`, `dd/mm/yyyy`) | FSA, Companies House |
| Rating values mixing numbers and words (`5`, `Exempt`, `AwaitingInspection`) | FSA |
| Company name variants (LTD/LIMITED, `&`/`and`, punctuation, curly quotes) | FSA vs Companies House |
| Header names with leading spaces | Companies House |
| Same place, many names (314 spellings of one building; `DORSET,`/`DOREST`/`SELECT`) | Companies House |
| A long tail: a few postcodes hold thousands of registered offices, most hold one | Companies House |
| No common ID across sources | FHRSID vs CompanyNumber |
