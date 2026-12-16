# Assay: Dorset food businesses and companies

Generated 2026-12-16T16:20:22+00:00 by `alchemy assay`. FSA fetched 2026-12-16; Companies House bulk product 2026-12-16.

**Verdict: PASS.** Error checks: 8 passed, 0 failed. Warnings: 0 of 4 flagged. Info: 1 shown for context.

## Checks

| | check | severity | ours | reference | diff | tolerance | |
|---|---|---|---:|---:|---:|---|---|
| PASS | `fsa_count_305` FSA Dorset: establishments in silver vs the API's own count | error | 5,138 | 5,138 | +0.0% | ±0.5% | the authority record (/Authorities/{id}) says how many establishments its XML file holds |
| PASS | `fsa_count_328` FSA Bournemouth, Christchurch and Poole: establishments in silver vs the API's own count | error | 3,622 | 3,622 | +0.0% | ±0.5% | the authority record (/Authorities/{id}) says how many establishments its XML file holds |
| PASS | `ch_rows_match_filter` Companies House: companies in silver vs rows the area filter kept from the bulk product | error | 65,906 | 65,906 | 0 | exact | 5,702,148 rows scanned in 7 parts of BasicCompanyData (2026-12-16); a lower silver count means duplicate company numbers or a parse error |
| PASS | `ch_area_filter_held` every company with a valid postcode is in BH / DT | error | 0 | 0 |  | 0 rows | Nigredo filters the 5.7M-row bulk product by postcode area before landing |
| PASS | `ch_postcodes_valid` Companies House: share of registered offices without a valid postcode | warn | 5 | 65,906 |  | ≤ 0.5% of companies | 5 of 65,906 (0.008%) after Albedo's postcode repair; they cannot be placed |
| PASS | `registered_offices_add_up` mart_registered_offices: companies per postcode add up to silver | error | 65,901 | 65,901 | 0 | exact | a mart that loses or double counts rows is wrong however good it looks |
| PASS | `one_company_per_establishment` dim_business: no establishment linked to two companies | error | 0 | 0 |  | 0 establishments | Citrinitas keeps one best company per establishment and leaves ties unlinked |
| PASS | `link_precision_holdout` links: precision on hand-labelled holdout pairs | error | 1 | 0.950 |  | ≥ 0.95 | 31 right links, 0 wrong, out of 50 labelled pairs at threshold 0.5: a wrong link puts one company's hygiene ratings on another |
| PASS | `link_recall_holdout` links: recall on hand-labelled holdout pairs | error | 0.756 | 0.700 |  | ≥ 0.7 | 10 of 41 true links missed: the price of precision first |
| PASS | `fsa_link_rate` context: share of food businesses linked to a company | info | 1,006 | 8,760 |  |  | 1,006 of 8,760 establishments (11.5%): many food businesses are sole traders, partnerships, charities or councils, with no company to find |
| PASS | `fsa_fresh_305` FSA Dorset: days between publication and our fetch | warn | 0 | 45 |  | ≤ 45 days | LastPublishedDate 2026-12-16T00:41:47.91 |
| PASS | `fsa_fresh_328` FSA Bournemouth, Christchurch and Poole: days between publication and our fetch | warn | 4 | 45 |  | ≤ 45 days | LastPublishedDate 2026-12-12T00:42:49.927 |
| PASS | `ch_product_fresh` Companies House: days between the bulk product date and our fetch | warn | 0 | 45 |  | ≤ 45 days | BasicCompanyData product dated 2026-12-16 (rebuilt monthly) |

## Where the companies are: the head and the long tail

65,901 companies with a valid postcode sit at 11,890 postcodes. 78 postcodes hold 100 or more companies each (24,920 companies between them); 4,942 postcodes hold exactly one. The median postcode holds 2.

| postcode | companies | ways line 1 is written | most common line 1 | cumulative share |
|---|---:|---:|---|---:|
| BH16 6FA | 3,628 | 314 | LYTCHETT HOUSE 13 FREELAND PARK | 5.5% |
| BH21 7SB | 2,726 | 54 | C/O SG ACCOUNTING 1 CEDAR OFFICE PARK | 9.6% |
| BH25 5NR | 1,335 | 13 | QUEENSWAY HOUSE | 11.7% |
| DT4 9TH | 696 | 19 | 14A ALBANY ROAD | 12.7% |
| BH14 0HU | 599 | 28 | 31/33 COMMERCIAL ROAD | 13.6% |

## Known differences (documented)

- **FSA establishments are not companies.** An establishment is a premises a council inspects; many are run by sole traders, partnerships, charities or public bodies that have no Companies House record. A low link rate is expected, not a failure.
- **Registered office is not trading address.** Companies House holds the registered office, often an accountant's or formation agent's address. A company can trade in Dorset from an office elsewhere (and the reverse), so some true links have different postcodes.
- **Postcode area is not a county.** BH also covers parts of Hampshire (Ringwood, New Milton); DT is all Dorset. Companies with a blank or malformed postcode in the bulk product are not landed at all.
- **Snapshots, not live.** The FSA files are republished as councils inspect; the Companies House bulk product is rebuilt monthly. Every number here is as of the fetch dates above.

## What to do when the assay fails

1. Do not tune the tolerance until it passes. Read which check failed and whether its severity is error or warn.
2. Check your own pipeline first: a parser that dropped rows, a filter that let other areas in, duplicate ids, a mart that loses rows in a join.
3. Then check the source against itself: the FSA API count against its own XML file, the bulk product's parts.
4. If the gap is real and explained, write the explanation down next to the tolerance in `alchemy.toml` (in the open, in version control) and keep the check.
5. For link quality, label more pairs before you move the threshold: the holdout is small.

## Sources and licence

- Food Standards Agency, Food Hygiene Rating Scheme open data (Dorset, Bournemouth, Christchurch and Poole). <https://ratings.food.gov.uk/open-data>. Contains public sector information licensed under the Open Government Licence v3.0.
- Companies House, Free Company Data Product (BasicCompanyData, 2026-12-16). <https://download.companieshouse.gov.uk/en_output.html>. Contains public sector information licensed under the Open Government Licence v3.0.

Every number above is computed by the pipeline from the files landed in `data/raw` (replayable from `data/snapshot`) or read from what the publishers reported when we fetched.
