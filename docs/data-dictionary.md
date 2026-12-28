# Data dictionary — County Profile

Document 3 of the documentation set (Specification section 11).

Version 2.0 · 28 December 2026 · Owner: Data engineer · Quantitative Data Technologies, LLC

## Purpose

This document lists each field that the application stores. For each field, it gives the source, the unit, the vintage, and the date when QDT verified the source pattern.

Update this document when a work package changes the data. Do not wait until the end of the project.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 0.1 | 15 August 2026 | Started with the Appendix B verification checklist (WP-1) |
| 0.2 | 16 August 2026 | The full field list for the five tables (WP-2). The ACS jam values. |
| 0.3 | 16 August 2026 | The lead approved the storage rule for jam values. The prevalence of jam values. |
| 0.4 | 16 August 2026 | WP-3: the series identifier has 20 characters. The rules for periods and for values that do not exist. |
| 0.5 | 16 August 2026 | WP-4: the correct source of industry titles. The row selection, the ownership scope and the rule for suppressed cells. |
| 0.6 | 16 August 2026 | The ownership scope decision: no `own_code` column. WP-8 must label the section as private sector. |
| 0.7 | 16 August 2026 | WP-5: the jam value rules on live data. The rule for a jam value in an estimate. |
| 0.8 | 16 August 2026 | LAUS for the full demo scope: 158 of 158 counties, 10,744 rows |
| 0.9 | 16 August 2026 | WP-7: USWDS 3.13.0, the correct name of the compile package, and the banner decision |
| 1.0 | 16 August 2026 | WP-8: the application serves pages. The selector shows only counties with data. |
| 2.0 | 28 December 2026 | Static site. The data snapshot files. The October 2025 gap. Coverage of the refresh of 28 December 2026. Written in STE. |

## Conventions

- **Vintage** is the date when the data load wrote the row, in `vintage_date`. It is not the reference period of the data.
- **FIPS** is the county code of five characters: two characters for the state, and then three characters for the county. The column type is `CHAR(5)`, never an integer, because a zero at the start of the code is important.
- Money is in United States dollars.
- A NULL value means that the source did not give a number that the application can use. A NULL value never means zero.

---

## Table: county

Source: the county list of the Census Data API. `ingest/seed_counties.py` adds each county that is not in the table. The data refresh runs it each month.

The table has 3,222 rows (16 August 2026 and 28 December 2026).

| Field | Type | Source | Unit | Vintage | Verified |
| --- | --- | --- | --- | --- | --- |
| `fips` | CHAR(5) | Census `state` + `county` | Code | Static | 16 Aug 2026 |
| `name` | TEXT | Census `NAME`, before the comma | Text | Static | 16 Aug 2026 |
| `state_fips` | CHAR(2) | Census `state` | Code | Static | 16 Aug 2026 |
| `state_name` | TEXT | Census `NAME`, after the comma | Text | Static | 16 Aug 2026 |

Primary key: `fips`.

---

## Table: laus_observation

Source: the LAUS series of the BLS Public Data API v2. WP-3 writes this table.

BLS publishes the data each month, approximately three weeks after the reference month. The monthly data refresh gets the last three calendar years.

Coverage after the refresh of 28 December 2026: 158 of 158 counties in scope, 20,860 rows, reference periods 2024-01 to 2026-10.

| Field | Type | Source | Unit | Vintage | Verified |
| --- | --- | --- | --- | --- | --- |
| `fips` | CHAR(5) | Characters 6 to 10 of the series identifier | Code | Each run | 16 Aug 2026 |
| `period_year` | INTEGER | BLS `year` | Calendar year | Each run | 16 Aug 2026 |
| `period_month` | INTEGER | BLS `period`, `M01` to `M12` | Month, 1 to 12 | Each run | 16 Aug 2026 |
| `measure_code` | CHAR(2) | The last two characters of the series identifier | Code | Each run | 16 Aug 2026 |
| `value` | NUMERIC | BLS `value` | See the measure codes below | Each run | 16 Aug 2026 |
| `vintage_date` | DATE | The data load sets it | Date | Each run | — |

Primary key: `fips`, `period_year`, `period_month`, `measure_code`.
Index: `ix_laus_observation_fips_period` on `fips`, `period_year`, `period_month`.

### Series identifier pattern (Specification section 5.2)

`LAUCN` + the county FIPS code (5 characters) + **8** filler zeros + the measure code (2 characters) = **20 characters**.

Example, the unemployment rate of Fairfax County, Virginia: `LAUCN510590000000003`

**Correction to specification section 5.2.** The table in section 5.2 gives a filler of 7 characters. That filler makes an identifier of 19 characters. The worked example in the same section has 20 characters. The example is correct, and the table is not correct. QDT tested the two forms on the live API on 16 August 2026:

| Identifier | Length | API response |
| --- | --- | --- |
| `LAUCN51059000000003` | 19 | `Series does not exist` |
| `LAUCN510590000000003` | 20 | 6 observations |

This agrees with the published BLS structure:

- `LAU`
- the area type code, `CN` for a county (2 characters)
- the area code: the FIPS code and 8 zeros (13 characters)
- the measure code (2 characters)

An identifier from the table in section 5.2 would return no data for any county, and the data load would write zero rows.

### Periods and values that do not exist

| Case | Source value | Stored as |
| --- | --- | --- |
| Month | `M01` to `M12` | `period_month` 1 to 12 |
| Annual average | `M13` | Not stored. It is not a month, and the check constraint on `period_month` rejects it. |
| No value | `-` or empty | Not stored. Never stored as zero. |

### The October 2025 gap

BLS did not collect the household survey data for October 2025, because of the lapse in appropriations. BLS will not collect this data later. For each county, the API sends `-` for October 2025, so the table has no row for that month.

The profile page shows the gap (amendment C.22):

- The chart line stops before October 2025, and starts again after it.
- The data table shows "Not available" for 2025-10.
- A note under the chart gives the reason.
- The description of the chart for a screen reader says that there is no value for 2025-10.

### Measure codes and units

| Code | Meaning | Unit |
| --- | --- | --- |
| `03` | Unemployment rate | Percent |
| `04` | Unemployment level | Persons |
| `05` | Employment level | Persons |
| `06` | Labor force level | Persons |

---

## Table: qcew_industry

Source: the QCEW Open Data Access CSV service of BLS. WP-4 writes this table.

BLS publishes the data each quarter, approximately five to six months after the quarter. The monthly data refresh gets the newest quarter that BLS published.

Newest quarter: **2025 Q4** on 16 August 2026, and **2026 Q2** on 28 December 2026.

| Field | Type | Source (QCEW column) | Unit | Vintage | Verified |
| --- | --- | --- | --- | --- | --- |
| `fips` | CHAR(5) | `area_fips` | Code | Each run | 16 Aug 2026 |
| `year` | INTEGER | `year` | Calendar year | Each run | 16 Aug 2026 |
| `quarter` | INTEGER | `qtr` | Quarter, 1 to 4 | Each run | 16 Aug 2026 |
| `naics_code` | TEXT | `industry_code` | Code | Each run | 16 Aug 2026 |
| `industry_title` | TEXT | The BLS reference file of industry titles, for `industry_code` | Text | Each run | 16 Aug 2026 |
| `establishments` | INTEGER | `qtrly_estabs` | Count | Each run | 16 Aug 2026 |
| `avg_employment` | INTEGER | `month3_emplvl` | Persons | Each run | 16 Aug 2026 |
| `avg_weekly_wage` | NUMERIC | `avg_wkly_wage` | US dollars each week | Each run | 16 Aug 2026 |
| `vintage_date` | DATE | The data load sets it | Date | Each run | — |

Primary key: `fips`, `year`, `quarter`, `naics_code`.
Index: `ix_qcew_industry_fips_year_quarter` on `fips`, `year`, `quarter`.

Endpoint: `https://data.bls.gov/cew/data/api/{year}/{quarter}/area/{area_fips}.csv`

The service sends CSV, not JSON. Verified on 16 August 2026: 42 columns, and 2,022 rows for Fairfax County, 2025 Q4.

### Correction: the county CSV has no industry title

The county file has `industry_code`, but it has **no `industry_title` column**. The titles come from a separate BLS reference file. The data load gets this file one time in each run:

`https://data.bls.gov/cew/doc/titles/industry/industry_titles.csv`

Each title has a prefix, for example `NAICS 23 Construction`. WP-4 removes the prefix before it stores the title. A title is a label, not a measurement. For this reason, if the data load cannot get the reference file, it records the problem and continues without titles.

### Row selection

A county file has 2,022 rows across the aggregation levels 70 to 78. The page shows one row for each NAICS sector, so WP-4 keeps only these rows:

| Filter | Value | Reason |
| --- | --- | --- |
| `agglvl_code` | `74` | County by NAICS sector. The levels 75 to 78 give 3-digit to 6-digit NAICS codes, which is much more detail than the page shows. |
| `own_code` | `5` (Private) | See the ownership note below. |

The result is approximately 20 rows for each county.

**Ownership.** Only the aggregation level 70 has `own_code` 0, which means all types of ownership together. That level has only one total for all industries. Each NAICS breakdown in a county file has a separate row for each type of ownership. For this reason, a county file has no row for all types of ownership in one industry.

If WP-4 kept each type of ownership at level 74, one NAICS code would occur up to four times for one county and quarter. These rows would collide with the primary key of `qcew_industry`, `(fips, year, quarter, naics_code)`, and the table would keep only the last type of ownership that it got. With only private ownership, there is exactly one row for each sector.

**What this rule excludes.** Government employment. Measured for 2025 Q4:

| County | Private | Government | Private share |
| --- | --- | --- | --- |
| District of Columbia (11001) | 512,631 | 171,626 federal | 70.6% |
| Fairfax County, Virginia (51059) | 546,103 | 86,312 federal, state and local | 86.4% |

**Decision, approved by the lead on 16 August 2026.** The shared data model does **not** get an `own_code` column. `qcew_industry` holds only private ownership.

The omission is real, so the reader must see it. The title of the section on the page is **"Private sector industry employment and wages"**, not "Industry employment and wages". A correct label makes a statistic with a limited scope honest.

### Suppressed cells

QCEW suppresses a cell that it cannot disclose, and it publishes zero in that cell. The `disclosure_code` column marks these cells with `N`, and a small number of cells with `-`.

WP-4 rejects a suppressed row. It does not store it, because a stored zero would tell a reader that a sector has no employment. Each rejection goes into `refresh_log.message`, with the county and the reason.

Measured on the 158 counties of the demo scope:

| Quarter | Rows stored | Counties with suppression notes |
| --- | --- | --- |
| 2025 Q4 (16 August 2026) | 2,077 | 146 |
| 2026 Q2 (28 December 2026) | 2,069 | 141 |

---

## Table: acs_measure

Source: the ACS 5-Year API of the Census Bureau. WP-5 writes this table.

The Census Bureau publishes the data one time each year. The monthly data refresh gets the newest year that the API serves. The newest 5-Year end year was **2024** on 16 August 2026 and on 28 December 2026. The Census Bureau plans to release the 2021–2025 estimates on 21 January 2027.

| Field | Type | Source | Unit | Vintage | Verified |
| --- | --- | --- | --- | --- | --- |
| `fips` | CHAR(5) | Census `state` + `county` | Code | Each run | 16 Aug 2026 |
| `year` | INTEGER | The ACS 5-Year end year | Calendar year | Each run | 16 Aug 2026 |
| `variable_id` | TEXT | The Census variable name | Code | Each run | 16 Aug 2026 |
| `label` | TEXT | Set in `ingest/acs.py` | Text | Each run | 16 Aug 2026 |
| `value` | NUMERIC | The Census estimate variable, suffix `E` | See the variables below | Each run | 16 Aug 2026 |
| `margin_of_error` | NUMERIC, nullable | The Census margin variable, suffix `M` | The unit of the estimate | Each run | 16 Aug 2026 |
| `vintage_date` | DATE | The data load sets it | Date | Each run | — |

Primary key: `fips`, `year`, `variable_id`.

### Variables (Specification section 5.4)

| Variable | Label | Unit |
| --- | --- | --- |
| `B01003_001E` | Total population | Persons |
| `B19013_001E` | Median household income | US dollars each year |
| `B23025_005E` | Civilian labor force, unemployed | Persons |
| `B15003_022E` | Population 25 years and over with a bachelor degree | Persons |

### Jam values in the margin of error

If the Census API cannot calculate a margin of error, it sends a negative sentinel value, which is a jam value. Confirmed for Fairfax County (51059), ACS 2024, on 16 August 2026:

| Variable | Estimate | Margin of error from the API |
| --- | --- | --- |
| `B01003_001E` | 1,147,837 | `-555555555` |
| `B19013_001E` | 153,637 | 1,635 |
| `B23025_005E` | 27,047 | 1,450 |
| `B15003_022E` | 253,242 | 3,726 |

The Census Bureau controls the population counts to independent totals, so these counts have no margin of error.

| Jam value | Meaning |
| --- | --- |
| `-555555555` | The estimate is controlled. A statistical test is not applicable. |
| `-222222222` | The margin of error could not be calculated. |
| `-666666666` | The estimate could not be calculated, because there are too few samples. |
| `-999999999` | Not available |
| `-888888888` | Not applicable |

### Prevalence

Measured across all 133 Virginia counties in `tests/fixtures/census_acs_response.json`:

| Variable | Counties with a jam value as the margin of error |
| --- | --- |
| `B01003_001E` Total population | 133 of 133: each county, always |
| `B19013_001E` Median household income | 0 |
| `B23025_005E` Civilian labor force, unemployed | 0 |
| `B15003_022E` Population with a bachelor degree | 0 |

One variable of four always has a jam value. For this reason, approximately one quarter of the rows that WP-5 writes have no margin of error that the application can use.

### Storage rule

**Approved by the lead on 16 August 2026.**

WP-5 stores NULL for each jam value. It never stores a jam value as a number. When the value is NULL, WP-8 shows no margin of error.

The WP-5 acceptance criterion changed to this text:

> Every stored estimate has a matching margin of error value, or NULL where the Census API returns a jam value. No jam value is ever stored as a number.

The first text of the criterion said that each estimate must have a margin of error. A controlled estimate cannot meet that criterion, because it has no margin of error. Specification v1.2 records this amendment (C.9).

### Jam values in an estimate

A jam value can also occur in the estimate column, usually `-666666666` (too few samples) for a very small county.

The two cases have different rules, because their results are different:

| Where the jam value occurs | Rule | Reason |
| --- | --- | --- |
| Margin of error | Store NULL, and keep the estimate. | The estimate is correct. Only its precision is not available. |
| Estimate | Reject the measure for that county, and record the reason. | A margin of error can be absent. A measurement that does not exist cannot be shown. |

If WP-5 rejects one measure of a county, it keeps the other three measures.

### Confirmed on the live demo scope

ACS 5-Year 2024, states 11, 24 and 51. The data loads of 16 August 2026 and 28 December 2026 gave the same results:

| Check | Result |
| --- | --- |
| Rows written | 632 (158 counties x 4 variables) |
| Jam values stored in `value` | 0 |
| Jam values stored in `margin_of_error` | 0 |
| NULL margins of error | 158, exactly one for each county, all `B01003_001E` |
| Labels in the database | 4 of 4 |

---

## Table: refresh_log

Source: each data load writes one row. Each page reads this table.

| Field | Type | Source | Unit | Vintage | Verified |
| --- | --- | --- | --- | --- | --- |
| `id` | INTEGER | `GENERATED ALWAYS AS IDENTITY` | Identifier | Each row | 16 Aug 2026 |
| `source` | TEXT | `laus`, `qcew` or `acs` | Code | Each row | — |
| `started_at` | TIMESTAMP | The data load sets it | Timestamp | Each row | — |
| `finished_at` | TIMESTAMP, nullable | The data load sets it | Timestamp | Each row | — |
| `status` | TEXT | `success`, `partial` or `failed` | Code | Each row | — |
| `rows_written` | INTEGER, nullable | The number of rows that the run wrote | Count | Each row | — |
| `message` | TEXT, nullable | The error text, when the status is not `success` | Text | Each row | — |

Primary key: `id`. The identity column is `GENERATED ALWAYS`, not `SERIAL`, because only PostgreSQL has `SERIAL`.

Each page shows the date of the last **successful** refresh of each source. A failure after a success does not hide the success.

---

## The data snapshot

The static site has no database server between two runs. The monthly data refresh exports each table to a CSV file with `python -m tools.snapshot export`. Then it publishes the files as `snapshot.tar.gz` in the `data-snapshot` release of the repository. The site workflow imports the files into a new PostgreSQL database, and makes the pages from that database.

| File | Contents |
| --- | --- |
| `county.csv` | All columns of `county` |
| `laus_observation.csv` | All columns of `laus_observation` |
| `qcew_industry.csv` | All columns of `qcew_industry` |
| `acs_measure.csv` | All columns of `acs_measure` |
| `refresh_log.csv` | All columns of `refresh_log` except `id`, in the sequence of `id` |
| `manifest.json` | The number of rows in each table. The import compares the rows with these numbers. |

The import does not copy `id`, because the column is `GENERATED ALWAYS`. PostgreSQL gives new values in the same sequence.

The snapshot of 28 December 2026 has a size of approximately 1 MB. It has 3,222 counties, 20,860 LAUS rows, 2,069 QCEW rows, 632 ACS rows and 3 refresh rows.

The data is public. Before the publish, the leak check examines each file for the values of the API keys.

---

## Appendix B verification log

Specification Appendix B tells the team to check each item before Day 1, and to record the date of each check here.

| # | Item | Result | Date |
| --- | --- | --- | --- |
| 1 | Register for the BLS Public Data API v2 key | Registered. A live call returns `REQUEST_SUCCEEDED`. | 16 Aug 2026 |
| 2 | Register for the Census Data API key | Registered. A live call returns JSON. | 16 Aug 2026 |
| 3 | Verify the LAUS series identifier pattern | `LAUCN510590000000003` returns data. | 16 Aug 2026 |
| 4 | Verify the QCEW CSV endpoint pattern | Confirmed. The newest quarter was 2025 Q4. | 16 Aug 2026 |
| 5 | Verify the current ACS 5-Year end year | 2024 is the newest. | 16 Aug 2026 |
| 6 | Verify the current USWDS 3.x release version | 3.13.0, pinned in `package.json` | 16 Aug 2026 |
| 7 | Verify the PostgreSQL 17 minor version | 17.11, from the EDB installer | 16 Aug 2026 |
| 8 | Verify the major versions that cloud.gov supports | **Not applicable to the demo.** QDT cannot get a cloud.gov account. The runbook gives the steps for an agency. | 28 Dec 2026 |
| 9 | Enrol in DHS Trusted Tester training | **Not done yet.** WP-11 needs it. | — |
| 10 | Confirm that the demo host supports HTTPS and HSTS | GitHub Pages serves `github.io` only on HTTPS, and `github.io` is on the HSTS preload list. | 28 Dec 2026 |

## Deviations from the specification

The Quality Control Plan and the Transition-Out Plan both refer to this list. Specification v1.3, Appendix C, gives the full reasons.

| Area | The specification says | This build uses | Reason |
| --- | --- | --- | --- |
| Python | 3.12 | 3.13 | The only compiled dependency has a cp313 Windows wheel. |
| Name of a variable | `DATABASE_URL` | `POSTGRES_DATABASE_URL` | No collision with SQL Server, or with the value that Cloud Foundry adds |
| Names of variables | `BLS_API_KEY`, `CENSUS_API_KEY` | `QDT_BLS_API_KEY`, `QDT_CENSUS_API_KEY` | No collision with personal key registrations. In GitHub, the secrets keep the names `BLS_API_KEY` and `CENSUS_API_KEY`. |
| pandas | The latest stable version | Not used | `csv.DictReader` reads the QCEW files. pandas would add approximately 95 MB to the install and to the SBOM. |
| TLS | No rule | `truststore` as a runtime dependency | Antivirus software that examines TLS traffic stops the verification with certifi. |
| `FLASK_ENV` | Necessary | Kept, but only as an application value | Flask 2.3 removed the variable. |
| WP-2 SSL | The connection uses SSL. | Only on the deployed server | The local EDB PostgreSQL server has SSL off. |
| Sections 6.3 and 6.4 | No primary key | Natural keys | The WP-4 and WP-5 upserts need them. |
| Section 6.4 | Each estimate has a margin of error. | NULL where the API sends a jam value | A controlled estimate has no margin of error. |
| Section 5.2 | A filler of 7 zeros (identifier of 19 characters) | A filler of 8 zeros (identifier of 20 characters) | The form with 19 characters does not exist. The worked example in the same section is correct. |
| Section 6.3 | `industry_title` from the QCEW CSV | From the BLS reference file of industry titles | The county CSV has no title column. |
| Section 2.1 | Industry employment and wages | Private sector industry employment and wages | A county file has no NAICS breakdown for all types of ownership together. |
| Section 4.3 | `uswds-compile` | `@uswds/compile` 1.3.2 | The package name without a scope does not exist on the npm registry. |
| Section 12.6 | Each chart and table shows when JavaScript is off. | Each chart shows. Each table is present and the reader can get to it. | The tables are in a native `<details>` element, which needs no JavaScript. Approved by the lead on 16 August 2026. |
| WP-7 tasks | `base.html` with the USWDS banner | A plain notice, with no banner | The banner says that the site is an official website of the United States government. Changed on 28 December 2026 (C.21). |
| Section 4.4 and WP-9 | Production target: cloud.gov | Static site on GitHub Pages | QDT cannot get a cloud.gov account (C.18). |
| WP-8 contract | `GET /county/<fips>` and `GET /health` | `/county/<fips>/` and `/health.json` | GitHub Pages serves files, and a file without an extension does not show as a page (C.19). |
| WP-9 tasks | pa11y-ci and `@axe-core/cli` | pa11y-ci with the axe and HTML_CodeSniffer engines | The reusable workflow of the template does the check (C.20). |
| Section 9 | Separate data loads on the release calendar | One monthly refresh of all three sources | Each refresh keeps the last good data of a failed source (C.23). |
