# Sources, licences and known quirks

All five sources are UK public sector information. Wherever the data is shown (README, deck,
reports, worker screens) include the attribution:

> Contains public sector information licensed under the Open Government Licence v3.0.
> https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

Source-specific attributions are listed below. Figures in this file were produced by the
Nigredo live run of **16 December 2026** (UTC), which is the run committed in `data/snapshot/`
(see `data/snapshot/SNAPSHOT.json` for run ids, file counts and sizes). Counts are raw counts
**as landed**, before any cleaning.

How we fetch: `src/alchemy/nigredo/` with a polite client (User-Agent
`data-alchemy-demo/0.1.0 (+https://github.com/Data-Torturing-Solutions/data-alchemy)`, robots.txt,
per-host rate limits from `alchemy.toml`, retries with backoff honouring `Retry-After`,
conditional GET + on-disk cache, timeouts). During the live run data.police.uk returned
`429 Too Many Requests` twice with `Retry-After: 30`; the client waited 30 s and carried on.
A same-day re-run of fsa/ons_prc/moj got `304 Not Modified` for 5 of the requests.

---

## 1. `police` - data.police.uk street-level crime (Dorset Police)

| | |
|---|---|
| Publisher | Home Office / police forces of England, Wales and NI via data.police.uk |
| URLs | `https://data.police.uk/api/crimes-street-dates`, `/api/forces/dorset`, `/api/dorset/neighbourhoods`, `/api/dorset/<id>/boundary`, `POST /api/crimes-street/all-crime` (`poly`, `date`), `/api/crimes-no-location?category=all-crime&force=dorset&date=` |
| Licence | Open Government Licence v3.0 (stated on https://data.police.uk/about/) |
| Attribution | Contains public sector information licensed under the Open Government Licence v3.0 (data.police.uk). |
| Fetched | 2026-12-16 11:24-11:27 UTC, run `20261216T112437Z` |
| Months | **2025-07 .. 2026-10 (16 months)** = the last 12 published months (2025-11..2026-10; latest published month at fetch time was 2026-10) plus 2025-07..2025-10 so the ONS reference year (year ending June 2026) is fully covered for the assay |
| Polygon strategy | 21 Dorset neighbourhood boundaries (63-2,355 points each) sent as POST bodies; 336 calls (16 months x 21). If a call returns 503 (over the 10k cap) the polygon is clipped into bbox quadrants and retried recursively (max depth 4). Largest single response in this run: 784 crimes, so no split was needed. |
| Rows landed | 78,136 street-level crime rows (all distinct `id`s in this run) + 216 no-location crimes |

Street-level rows by month (distinct ids, as landed):

| 2025-07 | 2025-08 | 2025-09 | 2025-10 | 2025-11 | 2025-12 | 2026-01 | 2026-02 |
|---|---|---|---|---|---|---|---|
| 5,921 | 5,017 | 4,220 | 4,440 | 4,060 | 4,238 | 4,090 | 4,203 |
| **2026-03** | **2026-04** | **2026-05** | **2026-06** | **2026-07** | **2026-08** | **2026-09** | **2026-10** |
| 4,552 | 4,695 | 5,248 | 5,089 | 6,322 | 5,845 | 5,115 | 5,081 |

Known quirks (lead):
- 20,944 of the rows are `anti-social-behaviour`, which have an **empty `persistent_id`** and are
  **not** recorded crime - ONS figures exclude them. Category slugs (`violent-crime`) differ from
  ONS offence groups ("Violence against the person").
- Locations are anonymised: snapped to "On or near ..." street points. Neighbouring polygons can
  return the same crime and a polygon on the force border can include another force's crime
  (none duplicated in this run, but dedupe by `id` / `persistent_id` downstream anyway).
- Month is `YYYY-MM` text; outcome dates also `YYYY-MM`.
- Coordinates and ids are strings in some fields, numbers in others (`"latitude": "50.72"` vs `"id": 138130144`).

## 2. `fsa` - Food Standards Agency Food Hygiene Rating Scheme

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

## 3. `companies_house` - Companies House Free Company Data Product (BasicCompanyData)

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
- Dates are `dd/mm/yyyy` (`IncorporationDate` "21/11/2003"), unlike FSA (`yyyy-mm-dd`) and police (`yyyy-mm`).
- Names are upper case; suffix variants `... LTD` (29,412 rows) vs `... LIMITED` (34,097 rows).
- `RegAddress.County` spelling zoo: `DORSET`, `DORSET,`, `DOREST`, `HANTS` vs `HAMPSHIRE`, towns in
  the county field (`BOURNEMOUTH`, `POOLE`, `WEYMOUTH`) and even the web-form placeholder `SELECT`.
- Fields shifted: e.g. `"87 NORTH ROAD","POOLE","DORSET",""` (town in AddressLine2, county in PostTown)
  with postcode `BH1X 0LT`, which is not a valid postcode format.
- Postcodes: a few lowercase (6) or without the space (10).
- `BH` covers parts of Hampshire (Ringwood, New Milton, ...), so not every kept company is in Dorset;
  rows with blank/malformed postcodes are dropped by the filter (a known gap).

## 4. `ons_prc` - ONS police recorded crime by Police Force Area and Community Safety Partnership

| | |
|---|---|
| Publisher | Office for National Statistics (source: Home Office police recorded crime) |
| URLs | dataset page `https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables`; file `https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables/yearendingjune2026/pfatablesyejune2026.xlsx` |
| Licence | Open Government Licence v3.0 (stated in the ONS page footer) |
| Attribution | Source: Office for National Statistics licensed under the Open Government Licence v3.0. |
| Edition | Year ending June 2026, released 22 October 2026 (next release 28 January 2027). Official statistics, "not accredited official statistics". |
| Fetched | 2026-12-16 11:24 UTC, run `20261216T112430Z` |

Why this file: the older "Recorded crime data by Community Safety Partnership area" dataset stopped at
year ending March 2024 and says CSP figures "are now presented in the Crime in England and Wales:
Police Force Area data tables" - this file.

Dorset figures in it (Table C2, total recorded crime excluding fraud, year ending June 2026):
Dorset PFA (E23000039) **46,919** = CSPs Bournemouth 18,071 + Dorset 19,274 + Poole 9,122 +
"Unassigned Dorset" 452.

Known quirks (lead):
- Multi-line header cells (`"Police Force\nArea code"`, `"Total recorded crime\n (excluding fraud)"`),
  `[note N]` markers inside headers and names (`"ENGLAND AND WALES [note 3]"`), 7-8 preamble rows before the header.
- Merged header cells in `Table P3` (`L7:M7`) and `Table P4`.
- Trailing spaces in names: `"Dorset "` (PFA subtotal row in Table C2), `"Metropolitan Police "`, `"ENGLAND "`.
- PFA subtotal rows are interleaved with CSP rows in the same table (blank CSP/LA columns).
- Geography mismatch: CSPs "Bournemouth" and "Poole" both map to local authority
  "Bournemouth, Christchurch and Poole"; an "Unassigned Dorset" row has no codes.
- Shorthand `[x]` (unavailable) and `[u1]` (suppressed rate) instead of numbers.

## 5. `moj` - Ministry of Justice: Knife and Offensive Weapon Sentencing Statistics

| | |
|---|---|
| Publisher | Ministry of Justice (data from the MoJ extract of the Police National Computer) |
| URLs | discovered via `https://www.gov.uk/api/search.json` (organisation `ministry-of-justice`, type `official_statistics`) then `https://www.gov.uk/api/content/government/statistics/knife-and-offensive-weapon-sentencing-statistics-april-to-june-2026`; file `https://assets.publishing.service.gov.uk/media/6afed3b2ccc4c5f2cd423f6d/OFFICAL_SENSITIVE__Knife_and_Offensive_Weapon_Sentencing_Q2_2026.xlsx` ("main tables") |
| Licence | Crown copyright, Open Government Licence v3.0 (GOV.UK: "All content is available under the Open Government Licence v3.0, except where otherwise stated") |
| Attribution | Contains public sector information licensed under the Open Government Licence v3.0 (Ministry of Justice). |
| Release | "Knife and Offensive Weapon Sentencing Statistics: April to June 2026", published 2026-11-19 |
| Fetched | 2026-12-16 11:24 UTC, run `20261216T112432Z` |
| Table used | `Table_4`: knife and offensive weapon offences resulting in a caution or sentence **by police force area**, England and Wales, annually year ending June 2016..2026: 11 count columns + 11 rate-per-100,000 columns, 43 PFAs + England and Wales |

Why this table: it is the MoJ table with a police-force-area breakdown that fits a crime talk and is
small (263 KB), and it is genuinely messy in ways Albedo has to handle:
- one wide header row encoding two dimensions (`"Number of offences: 2016"`, `"Rate per 100,000: 2016 [note 10]"`)
  that must be unpivoted to (measure, year);
- years are **years ending June**, not calendar years (only stated in the title and Index sheet);
- suppression marker `u` in numeric columns (City of London rates: "one or more of the comparative
  numbers are less than 50");
- title/notes rows above the header, "Back to Index" link cell in A1, notes in a separate sheet (with a
  stray trailing space in `"Note 7 "`);
- names that differ from every other source: `Devon & Cornwall` (ONS: `Devon and Cornwall`,
  police.uk: `devon-and-cornwall`), `Metropolitan Police` (ONS: `"Metropolitan Police "`);
- a suspicious value worth an assay: Dorset's 2020 rate is 16 per 100,000 while its count (226) is in
  line with other years whose rates are 26-32. We have not found an explanation; treat it as
  something to flag, not to fix.
- The published file name carries a typo'd prefix `OFFICAL_SENSITIVE__`.

Dorset row (counts, year ending June 2016..2026): 181, 216, 220, 219, 226, 212, 197, 191, 232, 216, 227.

---

## Summary of "lead" for the deck

| Lead | Where |
|---|---|
| Merged / multi-row / newline headers, `[note]` markers | ONS PFA tables (P3, P4, C2), MoJ Table_4 |
| Suppression markers `[x]`, `[u1]`, `u` | ONS, MoJ |
| Three date formats (`yyyy-mm`, `yyyy-mm-dd`, `dd/mm/yyyy`) + "year ending June" | police, FSA, Companies House, ONS/MoJ |
| Company name variants (LTD/LIMITED, `&`/`and`, punctuation, curly quotes) | FSA vs Companies House |
| Header names with leading spaces | Companies House |
| Same place, many names (`Devon & Cornwall`/`Devon and Cornwall`/`devon-and-cornwall`; `DORSET,`/`DOREST`) | MoJ/ONS/police, Companies House |
| No common ID across sources | all (FHRSID, CompanyNumber, crime id, ONS/LA codes) |
