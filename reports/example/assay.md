# Assay: Dorset police.uk vs official statistics

Generated 2026-12-16T13:04:12+00:00 by `alchemy assay`. Reference period: 2025-07-01 to 2026-06-30 (ONS year ending June 2026).

**Verdict: PASS.** Error checks: 6 passed, 0 failed. Warnings: 3 of 15 flagged. Info: 3 shown for context.

## Reconciliation: from the naive count to a like-for-like comparison

| step | crimes |
|---|---:|
| every police.uk row landed (16 months, incl. anti-social behaviour and no-location crimes) | 78,352 |
| minus months outside the ONS year | -22,429 |
| minus anti-social behaviour (not recorded crime) | -14,479 |
| = police.uk, aligned to ONS definitions | 41,444 |
| ONS police recorded crime (excl. fraud) | 46,919 |
| remaining gap (police.uk - ONS) | -5,475 |

The aligned police.uk figure is -11.7% against ONS. Collapsing police.uk rows that share a `persistent_id` in the same month would remove a further 186 rows (174 groups); we keep them because ONS counts offences.

## By offence group (aligned)

| group | ONS offence groups | ONS | police.uk | difference | % |
|---|---|---:|---:|---:|---:|
| violence_and_sexual | Sexual offences + Violence against the person | 20,443 | 18,529 | -1,914 | -9.4% |
| shoplifting | Shoplifting | 4,902 | 4,532 | -370 | -7.5% |
| criminal_damage_arson | Criminal damage and arson | 4,699 | 4,046 | -653 | -13.9% |
| other_theft | Other theft offences | 4,075 | 3,449 | -626 | -15.4% |
| vehicle_offences | Vehicle offences | 3,391 | 2,922 | -469 | -13.8% |
| public_order | Public order offences | 3,125 | 2,657 | -468 | -15.0% |
| burglary | Burglary | 2,333 | 2,045 | -288 | -12.3% |
| drugs | Drug offences | 1,502 | 1,179 | -323 | -21.5% |
| bicycle_theft | Bicycle theft | 649 | 536 | -113 | -17.4% |
| other_crime | Miscellaneous crimes against society | 642 | 550 | -92 | -14.3% |
| robbery | Robbery | 461 | 421 | -40 | -8.7% |
| possession_of_weapons | Possession of weapons offences | 416 | 343 | -73 | -17.6% |
| theft_from_the_person | Theft from the person | 281 | 235 | -46 | -16.4% |

## Checks

| | check | severity | ours | official | diff | tolerance | |
|---|---|---|---:|---:|---:|---|---|
| PASS | `police_months_cover_ons_year` police.uk has every month of the ONS reference year | error | 12 | 12 |  | all months present | ONS figures are for Jul 2025 to Jun 2026; we landed police.uk months 2025-07..2026-06 |
| PASS | `police_crime_ids_unique` each police.uk crime counted once (after Citrinitas dedupe) | error | 0 | 0 |  | 0 duplicate ids | overlapping neighbourhood polygons can return the same crime twice |
| PASS | `ons_csp_sum_equals_force_total` ONS: community safety partnerships add up to the force total | error | 46,919 | 46,919 | 0 | exact | Table C2: Bournemouth 18071, Dorset 19274, Poole 9122, Unassigned Dorset 452 (incl. 'Unassigned', offences without a CSP) |
| PASS | `ons_p1_equals_c2` ONS: force total in Table P1 equals the force row of Table C2 | error | 46,919 | 46,919 |  | exact | two tables in the same workbook must agree |
| PASS | `ons_pct_change_consistent` ONS: published % change equals (this year - last year) / last year | error | -6.99 | -6.99 |  | ±0.05 percentage points | P1 46,919 (year ending June 2026) vs P4 50,443 (year ending June 2025) |
| FAIL | `naive_total` naive: every police.uk row we landed vs the ONS total | info | 78,352 | 46,919 | +67.0% | ±5.0% | mixes 16 months with a 12-month figure and counts anti-social behaviour, which is not recorded crime: this is the comparison you should NOT publish |
| FAIL | `period_aligned_total` same 12 months as ONS, still including anti-social behaviour | info | 55,923 | 46,919 | +19.2% | ±5.0% | right period, wrong definition |
| PASS | `aligned_total` aligned: police.uk crimes in the ONS year, ASB excluded, vs ONS total (excl. fraud) | error | 41,444 | 46,919 | -11.7% | ±15.0% | the reconciled comparison; see the gap analysis for what remains |
| PASS | `group_violence_and_sexual` offence group: violence and sexual | warn | 18,529 | 20,443 | -9.4% | ±20.0% | ONS: Sexual offences + Violence against the person |
| PASS | `group_shoplifting` offence group: shoplifting | warn | 4,532 | 4,902 | -7.5% | ±20.0% | ONS: Shoplifting |
| PASS | `group_criminal_damage_arson` offence group: criminal damage arson | warn | 4,046 | 4,699 | -13.9% | ±20.0% | ONS: Criminal damage and arson |
| PASS | `group_other_theft` offence group: other theft | warn | 3,449 | 4,075 | -15.4% | ±20.0% | ONS: Other theft offences |
| PASS | `group_vehicle_offences` offence group: vehicle offences | warn | 2,922 | 3,391 | -13.8% | ±20.0% | ONS: Vehicle offences |
| PASS | `group_public_order` offence group: public order | warn | 2,657 | 3,125 | -15.0% | ±20.0% | ONS: Public order offences |
| PASS | `group_burglary` offence group: burglary | warn | 2,045 | 2,333 | -12.3% | ±20.0% | ONS: Burglary |
| FAIL | `group_drugs` offence group: drugs | warn | 1,179 | 1,502 | -21.5% | ±20.0% | ONS: Drug offences |
| PASS | `group_bicycle_theft` offence group: bicycle theft | warn | 536 | 649 | -17.4% | ±20.0% | ONS: Bicycle theft |
| PASS | `group_other_crime` offence group: other crime | warn | 550 | 642 | -14.3% | ±20.0% | ONS: Miscellaneous crimes against society |
| PASS | `group_robbery` offence group: robbery | warn | 421 | 461 | -8.7% | ±20.0% | ONS: Robbery |
| PASS | `group_possession_of_weapons` offence group: possession of weapons | warn | 343 | 416 | -17.6% | ±20.0% | ONS: Possession of weapons offences |
| PASS | `group_theft_from_the_person` offence group: theft from the person | warn | 235 | 281 | -16.4% | ±20.0% | ONS: Theft from the person |
| FAIL | `gaps_not_all_one_direction` differences point both ways (no systematic bias) | warn | 13 | 13 |  | some groups above and some below ONS | police.uk is below ONS in 13 of 13 offence groups: the remaining gap is systematic (coverage or timing), not noise in one category |
| FAIL | `moj_rate_consistent_with_count` MoJ Table_4: count / rate implies a stable population for the force area | warn | 1 | 0 |  | each year within ±15.0% of the median implied population (706,667) | years whose published rate does not fit the published count: 2020: 226 offences at 16 per 100,000 implies 1,412,500 people |
| PASS | `moj_vs_recorded_weapons` context only: MoJ cautions/sentences vs recorded weapons offences | info | 343 | 227 |  |  | MoJ: 227 knife/offensive weapon offences resulting in a caution or sentence (year ending June 2026); ONS recorded possession of weapons offences 416; police.uk 343. Not comparable: sentencing outcomes (incl. threatening offences, dealt with months later) vs offences recorded |

## Known definitional differences (documented)

- **Anti-social behaviour.** police.uk publishes ASB incidents alongside crimes (category `anti-social-behaviour`); they are not notifiable offences and are not in police recorded crime. Removed in the aligned comparison.
- **Fraud.** ONS sub-national figures exclude fraud (workbook note 2: fraud is recorded by Action Fraud, not by forces). police.uk street-level data has no fraud category either, so both sides exclude it.
- **Period.** ONS reports a year ending June 2026; police.uk is monthly. We landed 16 months (2025-07 to 2026-10) and keep only the ones inside the ONS year.
- **Categories.** police.uk merges violence against the person and sexual offences into `violent-crime`; ONS reports them separately. ONS parent groups (e.g. 'Theft offences') would double count. The mapping is the dbt seed `police_category_map` / `ons_offence_groups`.
- **British Transport Police.** BTP is its own force on police.uk and its own row in ONS Table P1, so neither side's force figure includes it.
- **Location anonymisation.** police.uk moves each crime to a nearby anonymous map point. That changes where a crime is, not whether it is counted, but a crime snapped outside the 21 neighbourhood polygons we query would be missed. Crimes with no location are fetched separately (`crimes-no-location`) and included.

## Hypotheses for the remaining gap

- Timing and revisions: police.uk is published monthly from each force's extract, while the ONS figures come from Home Office data returns compiled later; crimes recorded or reclassified after the police.uk extract would appear only in ONS. (Plausible, not verified: we have no force-level extract to test it.)
- Polygon coverage: we query the 21 neighbourhood polygons. Tested for 2026-03 (`make assay-coverage`, 2026-12-16): 16 rectangular tiles over the polygons' bounding box returned 6,319 crimes; 4,552 lie inside the polygons and 0 of those were missing from what we landed (0 landed crimes were not in the tiles), so gaps between polygons do not explain the difference for that month. Crimes snapped outside every polygon (1,767 tile crimes, some belonging to neighbouring forces) are not tested: whether any of them are this force's crimes is unverified. One month only.
- Offences per crime: ONS counts offences; police.uk publishes street-level crime records. Several offences in one incident could appear as one police.uk record. (Not verified.)

## What to do when the assay fails

1. Do not tune the tolerance until it passes. Read which check failed and whether its severity is error or warn.
2. Check your own pipeline first: a missing month (`police_months_cover_ons_year`), duplicate ids, a changed category mapping, a parser that read the wrong ONS table or edition.
3. Then check the official source against itself (the `ons_*` and `moj_*` checks). Official tables can be inconsistent too: report it to the publisher, do not silently fix it.
4. If the gap is real and explained, write the explanation down next to the tolerance in `alchemy.toml` (in the open, in version control) and keep the check.
5. Publish the aligned comparison with its caveats, never the naive one.

## Sources and licence

- police.uk street-level crime, Dorset Police. <https://data.police.uk/>. Contains public sector information licensed under the Open Government Licence v3.0.
- ONS, Crime in England and Wales: Police Force Area data tables, year ending June 2026 (Tables P1, P2, P4, C2). <https://www.ons.gov.uk/peoplepopulationandcommunity/crimeandjustice/datasets/policeforceareadatatables>. Source: Office for National Statistics licensed under the Open Government Licence v3.0.
- Ministry of Justice, Knife and Offensive Weapon Sentencing Statistics: April to June 2026 (Table 4). <https://www.gov.uk/government/statistics/knife-and-offensive-weapon-sentencing-statistics-april-to-june-2026>. Contains public sector information licensed under the Open Government Licence v3.0.

Every number above is computed by the pipeline from the files landed in `data/raw` (replayable from `data/snapshot`) or read from the cited official tables.
