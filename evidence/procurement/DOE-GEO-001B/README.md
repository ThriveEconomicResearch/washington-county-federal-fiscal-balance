# DOE-GEO-001B — Washington procurement obligations by county, FY2018–2024

**Thrive Economic Research · December 30, 2026**

Evidence accompanying *Measuring Washington's Federal Fiscal Balance — Part 3: The Federal Roots of the Tri-Cities*. These are **signed net contract obligations**, not disbursements, outlays, actual expenditures within a county, local income, or an economic-impact estimate.

## Findings

| Measure, FY2018–2024 | DOE | DoD |
|---|---:|---:|
| Statewide contract transactions | 5,462 | 471,735 |
| Statewide net obligations | $24,978,396,324.83 | $60,130,979,120.73 |
| Benton County transactions | 5,031 | 767 |
| Benton County net obligations | $24,826,384,292.63 | $52,625,854.92 |
| Franklin County transactions | 13 | 432 |
| Franklin County net obligations | -$1,378,839.86 | $32,204,400.75 |
| Benton + Franklin transactions | 5,044 | 1,199 |
| Benton + Franklin net obligations | $24,825,005,452.77 | $84,830,255.67 |
| Combined share of statewide net obligations | 99.385906% | 0.141076% |
| Combined average annual net obligations | $3,546,429,350.40 | $12,118,607.95 |

DOE's annual statewide average is approximately $3.568 billion; the combined county average is approximately $3.546 billion. DOE's seven-year statewide total is 41.54% of DoD's. The combined counties account for 92.3471% of DOE transaction records (92.35% to two decimal places), and 99.4% of net obligation dollars to one decimal place. Negative obligations reflect net reductions in commitment; they are not necessarily negative cash payments. Transaction records are contract actions, not a count of unique contracts or contractors.

The full loaded Washington procurement transaction population in the local database was 751,372 unique normalized transactions over these seven fiscal years, not a national count. Of those, the DOE/DoD funding-agency selections totaled 477,197 distinct transactions. This investigation independently reconciled those two funding agencies, not every other agency classification.

## Reproduce the reported figures

- [All 39 counties, all seven fiscal years, both agencies (546 rows)](county/county_obligations_2018_2024.csv)
- [Seven-year totals by county](county/county_seven_year_totals.csv)
- [Benton and Franklin county annual results](county/tri_cities_annual.csv)
- [Combined seven-year summary](county/tri_cities_seven_year_summary.csv)
- [Annual exact financial reconciliations](county/annual_reconciliation.csv)
- [Raw geography crosscheck](county/raw_geography_crosscheck.csv)
- [Population denominators and annual per-resident calculation](population_and_per_capita.csv)
- [Original evidence payload SHA-256 manifest](original_payload_manifest.csv)
- [Verification script](verify_publication.py)

To check the archived tables without a database, run `python verify_publication.py` from this directory with Python 3.10 or newer (standard library only). Use exact Git blob bytes or an archive download rather than a checkout with line-ending conversion. The script verifies the curated payload hashes, uniqueness and completeness of county/year/agency rows, signed totals, county roll-ups, annual controls, source agreement metrics and population arithmetic. This checks published evidence and calculations, not the original database independently.

## Method and lineage

1. Select canonical, distinct contract transaction IDs by federal fiscal year (2018–2024). Classify DOE or DoD by the source **funding agency** code (089 or 097), not awarding agency or contractor address.
2. Link each selected canonical transaction to its reported primary place of performance and require a unique OBSERVED Washington county match against the state and county FIPS reference tables. Include Benton (53005), Franklin (53021), and all other counties, including explicit zeros. The source joins were independently checked via direct batch/source-row lineage and raw observation lineage; both yielded identical selected transaction sets and exact source FIPS agreement for all selected transactions. Count each normalized transaction once, even when multiple raw observations exist.
3. Sum signed obligation amounts, including negative and zero actions. Reconcile every agency-year total and positive/negative component to the earlier statewide diagnostic. Reconcile all 14 annual net totals exactly to the committed presentation values and the committed upstream CSV. The earlier diagnostic identified funding-agency selection as matching the presentation rather than assuming it.
4. Aggregate the two counties for the two-county Tri-Cities metropolitan area; do not treat Franklin as a sizable DOE recipient in its own right. No allocation to Hanford versus PNNL or measurement of subcontractor/local retention is established here. Primary place of performance is a reporting geography, not proof that wages or purchases occur in that county.

The read-only repeatable-read database diagnostics ran at repository commit [722c3fc9e70d7fec0aa3af613938f7f24aa9d540](https://github.com/ThriveEconomicResearch/washington-county-federal-fiscal-balance/tree/722c3fc9e70d7fec0aa3af613938f7f24aa9d540). The published control sources are [243e1 committed upstream CSV](https://github.com/ThriveEconomicResearch/washington-county-federal-fiscal-balance/blob/722c3fc9e70d7fec0aa3af613938f7f24aa9d540/docs/presentations/wcffbp-244b/data/243e1_first_draft_annual_balance.csv), [247d presentation](https://github.com/ThriveEconomicResearch/washington-county-federal-fiscal-balance/blob/722c3fc9e70d7fec0aa3af613938f7f24aa9d540/docs/presentations/wcffbp-247d/index.html), and [248d presentation](https://github.com/ThriveEconomicResearch/washington-county-federal-fiscal-balance/blob/722c3fc9e70d7fec0aa3af613938f7f24aa9d540/docs/presentations/wcffbp-248d/index.html). The local earlier bridge file was not present; the committed 243e1 CSV is the recovered exact financial control, not evidence of an independently recovered missing bridge.

The [statewide candidate matrix](statewide/annual_candidate_reconciliation.csv), [source-link coverage](statewide/raw_observation_coverage.csv), [county diagnostic program](county/doe_geo_001b.py), [statewide diagnostic program](statewide/doe_geo_001a_r2.py), and SQL in their respective subdirectories preserve the actual investigation. Full transaction-level re-execution requires the historical populated WCFFBP PostgreSQL schema and matching repository baseline, not just these aggregate CSVs. The procurement source is [USAspending.gov](https://www.usaspending.gov/).

## Population denominator

Washington Office of Financial Management official April 1 county estimates were transcribed from [2021 Population Trends, Table 11](https://ofm.wa.gov/sites/default/files/public/dataresearch/pop/april1/ofm_april1__poptrends.pdf#page=45) (2018–2019 intercensal estimates) and [April 1, 2024 Population of Cities, Towns and Counties Used for Allocation of Selected State Revenues](https://www.ofm.wa.gov/sites/default/files/public/dataresearch/pop/april1/ofm_april1_population_final.pdf) (2020–2024). See the [OFM estimates archive](https://ofm.wa.gov/data-research/population-demographics/estimates/archive/) for historical editions. The source values were transcribed on December 30, 2026; the PDFs are cited, not archived or byte-certified in this package.

Sum the seven annual two-county population denominators (2,149,085 resident-years) and divide the combined seven-year DOE net obligations ($24,825,005,452.77) by that denominator: $11,551.43 per resident-year, or approximately $11,550. This is a descriptive scale comparison, not a payment to individual residents or population-adjusted estimate of realized income.

## Evidence preservation and scope

Source archives were independently reviewed; selected members are reproduced without byte changes. Each original archive had 35 SHA-256-listed members plus its manifest. Original archive SHA-256:

- DOE-GEO-001A-R2_20261229_225503_737_32420.zip: `cab9e423575ac5a5a6dd5df67071cab46fd56e69316448679ac8408e878fba7f`
- DOE-GEO-001B_20261230_110638_798_18492.zip: `f44a95e7ed068344a2270644f99db022b78b1cf89918f9058955c5540f2c3695`

The original manifests are retained as provenance; not every listed member is published. This curated public directory omits redundant annual/partial exports, local-path/configuration logs or metadata, original local launch wrappers and some diagnostic intermediate files. The original archives are retained separately. This README, population CSV and verification script are publication supplements rather than original diagnostic artifacts. No change to the accounting registry, ledger, published presentation or provisional status is implied.
