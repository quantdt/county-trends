# Runbook — County Trends

Document 4 of the documentation set (Specification section 11).

Version 2.1 · 31 December 2026 · Owner: Application engineer · Quantitative Data Technologies, LLC

## Purpose

This runbook tells you how to deploy the site, refresh its data, and recover from a failure. A person who did not see the project before can follow it without help.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | First issue (WP-9) |
| 1.1 | 16 August 2026 | Node 24. Branch protection was not available on a private repository. |
| 2.0 | 28 December 2026 | Static site on GitHub Pages. Monthly data refresh in GitHub Actions. Written in STE. |
| 2.1 | 31 December 2026 | The site workflow runs each Monday, not each night. The data refresh starts it. |

---

## 1. What this application is

County Trends is a Flask application. It reads a PostgreSQL database, and it makes one profile page for each county. On GitHub Pages, Frozen-Flask writes each page to a file, and no server runs.

| Layer | Function | Location |
| --- | --- | --- |
| Data load | Calls BLS and Census, and writes rows | `ingest/` |
| Storage | Holds the data | PostgreSQL 17 |
| Snapshot | Holds a copy of each table as CSV, between two runs | The `data-snapshot` release |
| Presentation | Reads the database, and makes HTML and SVG | `app/` |
| Static site | Writes each page to a file | `tools/freeze.py` |

No page calls a federal API. If the two federal APIs stop, the site continues to show the last good data, and each section shows the date of its last update.

---

## 2. First-time setup on a computer

### Prerequisites

| Component | Version | Notes |
| --- | --- | --- |
| Python | 3.13 | |
| PostgreSQL | 17 | On Windows, use the EDB installer. |
| Node.js | 24 LTS | For the USWDS build |

### Steps

Do these steps in a terminal, in the root folder of the repository. The commands are for Windows. On Linux or macOS, use `.venv/bin/python` instead of `.venv\Scripts\python.exe`.

1. Clone the repository, and go into its folder:
   ```
   git clone https://github.com/quantdt/county-trends.git
   cd county-trends
   ```
2. Make a virtual environment, and install the dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\python.exe -m pip install -e ".[dev]"
   npm ci --ignore-scripts
   npm run build
   ```
3. Make the database:
   ```
   psql -U postgres -c "CREATE DATABASE county_trends;"
   ```
4. Copy `.env.example` to `.env`. Write the four necessary values in `.env`.
5. Get the two API keys, if you do not have them:
   - BLS: <https://data.bls.gov/registrationEngine/>
   - Census: <https://api.census.gov/data/key_signup.html>

   Each key comes by email. Neither service has a page where you can see a key again, so keep a copy in a safe place.
6. Make the tables:
   ```
   .venv\Scripts\python.exe -m alembic upgrade head
   ```
7. Load the data:
   ```
   .venv\Scripts\python.exe -m ingest.refresh
   ```

### Check the setup

1. Run the tests:
   ```
   .venv\Scripts\python.exe -m pytest
   ```
2. Write the static site, and start the local server:
   ```
   .venv\Scripts\python.exe -m tools.freeze
   .venv\Scripts\python.exe -m tools.serve
   ```
3. Open <http://localhost:8000/county-trends/health.json>. Each source must show a date.

---

## 3. Run the application as a server

The static site is the deployed form. The same application can also run as a live Flask server, for example on cloud.gov:

```
.venv\Scripts\python.exe -m flask --app app:create_app run --port 5000
```

**After you change a template, start the server again.** If Flask is not in debug mode, it keeps a copy of each Jinja template. If a page does not change after an edit, this is usually the cause.

---

## 4. Refresh the data

### The monthly refresh

The **Data refresh** workflow (`.github/workflows/data-refresh.yml`) runs on the 5th day of each month at 09:17 UTC. BLS publishes the county LAUS data for a month near the end of the next month, so this time agrees with the release calendar. The workflow does these steps:

1. It loads the last snapshot from the `data-snapshot` release into a new PostgreSQL database.
2. It runs `python -m ingest.refresh`. This command adds new counties, and then gets:
   - LAUS: the last three calendar years
   - QCEW: the newest quarter that BLS published
   - ACS 5-Year: the newest year that the Census Bureau published
3. It exports each table to CSV (`python -m tools.snapshot export`).
4. It makes sure that the snapshot has data, and that the snapshot contains no API key.
5. It publishes the snapshot as the `data-snapshot` release, and starts the **Site** workflow.

Each source runs separately. If one source fails, the other sources continue, and the snapshot keeps the last good data of the failed source. The workflow then fails, so GitHub sends an email to the owner of the repository.

To refresh the data at a different time, start the workflow by hand:

1. On GitHub, open the **Actions** tab of the repository.
2. Select **Data refresh**.
3. Select **Run workflow**. To refresh only some sources, change the **Sources** value, for example `laus`.

### Scope

`QDT_INGEST_STATES` sets the states that the refresh loads. The demo uses `51,24,11`: Virginia, Maryland and the District of Columbia, with 158 counties. If the value is empty, the refresh loads all states. Before you do this, compare the cost:

| | Demo scope | All states |
| --- | --- | --- |
| Counties | 158 | 3,222 |
| LAUS queries | 13 of the daily limit of 500 | 258 |
| QCEW | 158 requests, 56 MB, approximately 1 minute | 3,222 requests, 1.15 GB, approximately 24 minutes |
| ACS calls | 3 | 52 |

### After each refresh

Make sure that the data arrived. A run can end without an error but load only part of the scope. This occurred one time in this project.

1. Open the log of the **Refresh the data** step. Each source must show `ok`.
2. Read the row counts in the **Make sure that the snapshot has data** step.
3. On your computer, compare the number of counties with data and the number of counties in scope:
   ```
   select count(distinct fips) from laus_observation;
   ```

---

## 5. Deploy

### The site workflow

The **Site** workflow (`.github/workflows/site.yml`) runs each Monday at 07:23 UTC, and after each data refresh. It also runs at each push to `main`, and when you start it by hand. It does these steps:

1. It gets the `data-snapshot` release, and loads it into a new PostgreSQL database.
2. It builds the USWDS assets, and writes the static site (`python -m tools.freeze`).
3. It checks the page text against the STE rules.
4. It calls the reusable workflow of the `showcase-template` repository. That workflow scans the site for secrets, and checks the accessibility of the pages with pa11y-ci (axe and HTML_CodeSniffer). It checks 40 pages. Then it checks the index page and the Fairfax County page again at 320 and 640 pixels wide.
5. If all checks pass, it deploys the site to GitHub Pages at <https://quantdt.github.io/county-trends/>.

A pull request runs the same build and checks, but it does not deploy.

When the data refresh publishes a snapshot, it starts the site workflow. So the new data goes live at once. The weekly run adds the notice that the data is possibly not current, when that is necessary. The site build gets no API keys.

### Other workflows

| Workflow | When it runs | What it does |
| --- | --- | --- |
| **Tests** (`tests.yml`) | At each push and each pull request | Runs pytest with a PostgreSQL 17 service |
| **Docs style** (`docs-style.yml`) | At each push and each pull request | Checks the Markdown documents against the STE rules |
| **Secret scan** (`secret-scan.yml`) | At each push and each pull request, and each Monday | Scans the full git history with gitleaks |
| **SBOM** (`sbom.yml`) | At each push to `main` | Makes a CycloneDX SBOM of the repository |

### Make the checks necessary for a merge

The repository is public, so GitHub lets you make a check necessary for a merge. Do these steps one time:

1. Push one time, so that each check runs and GitHub knows its name.
2. Open **Settings > Rules > Rulesets**, and select **New ruleset > New branch ruleset**.
3. Set **Enforcement status** to **Active**, and add the branch `main` as the target.
4. Select **Require status checks to pass**. Add the checks **pytest**, **freeze**, **pages / build**, **ste-check** and **gitleaks**.
5. Select **Block force pushes**, and save the ruleset.

### Deploy to cloud.gov

QDT does not host the demo on cloud.gov, because a cloud.gov account must have a government email address. An agency can deploy the application as a live server with the `manifest.yml` file:

```
cf login -a api.fr.cloud.gov --sso
cf create-service aws-rds micro-psql county-trends-db -c '{"version": "17.11"}'
cf push
```

Give version 17. If you do not give a version, the cloud.gov broker makes a PostgreSQL 18 instance. These two conditions apply on AWS RDS:

- PostgreSQL 15 and later versions must have SSL for each connection. `build_engine()` sets `sslmode=require` when `FLASK_ENV` is `production`.
- PostgreSQL 16.1 and later versions use a FIPS-validated cryptographic library.

Cloud Foundry adds its own `DATABASE_URL`. This application reads `POSTGRES_DATABASE_URL`, so the two names do not collide. Set `POSTGRES_DATABASE_URL` from the credentials of the bound service. Set the two API keys in the settings of the host, not in `manifest.yml`.

### Security settings

On the server, `app/security.py` adds these headers to each response:

| Header | Value |
| --- | --- |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains; preload` |
| `Content-Security-Policy` | `default-src 'self'`, with no unsafe source |
| `X-Content-Type-Options` | `nosniff` |
| `X-Frame-Options` | `DENY` |
| `Referrer-Policy` | `no-referrer` |

The server sends HSTS only on HTTPS. Browsers ignore HSTS on HTTP, and HSTS on localhost would force HTTPS for all projects on that computer.

GitHub Pages cannot send these headers. For this reason, each page also has the Content Security Policy and the referrer policy in meta elements. A meta policy cannot contain `frame-ancestors`, so the static site does not have it. GitHub Pages serves `github.io` addresses only on HTTPS, and `github.io` is on the HSTS preload list of the browsers.

---

## 6. Accessibility checks

The **Site** workflow checks the pages each time that it runs. To do the same check on your computer:

1. Write the site and start the local server, as in section 2.
2. Run pa11y-ci with the settings in `.pa11yci.json`. These settings use the axe engine and the HTML_CodeSniffer engine. They check two pages again at 320 and 640 pixels wide:
   ```
   npx pa11y-ci@5.0.0 --config .pa11yci.json
   ```
3. If pa11y-ci cannot find a browser, add `"executablePath"` with the path to Chrome or Edge to `chromeLaunchConfig` in `.pa11yci.json`. Do not commit this change.

Some axe results have the mark "needs review", for example the contrast of the SVG chart text. axe cannot calculate these results, so the check shows them as warnings. The WP-6 tests calculate the contrast of each chart color.

An automatic check is not a conformance claim. It finds only part of the defects. The manual Trusted Tester process (WP-11) is necessary, and it must also examine the results that need review.

---

## 7. Recovery

### A page shows a notice that the data is possibly not current

This notice is correct when a refresh did not succeed for some time. The site build adds the notice when the last good refresh is older than `CACHE_MAX_AGE_HOURS`. The site workflow uses 1,080 hours (45 days), so one late monthly refresh does not cause a notice, but two late refreshes do. The site builds each Monday, so the notice comes at the first build after the 45 days.

1. Open `health.json` on the site.
2. Open the last run of the **Data refresh** workflow, and read the log of the failed source.
3. Correct the cause, and start the workflow again.

### A refresh fails

The refresh deletes no data. The snapshot keeps the previous rows. Read the log of the **Refresh the data** step, or the `message` column of the `refresh_log` row.

| The message contains | Cause | Correction |
| --- | --- | --- |
| `CERTIFICATE_VERIFY_FAILED` | Antivirus software that examines TLS traffic | `ingest/common.py` injects `truststore`. Make sure that the package is installed. |
| `not JSON` and `QDT_CENSUS_API_KEY` | There is no Census key, or the key is not valid | The Census API sends an HTML page with HTTP 200. Examine the `CENSUS_API_KEY` secret. |
| `Series does not exist` | An incorrect LAUS series identifier | The identifier has 20 characters. See the data dictionary. |
| `daily threshold` | The BLS limit of 500 queries each day | Wait until the next day. Decrease the scope in `QDT_INGEST_STATES`. |
| `status: partial` | Some batches failed | Run the refresh again. The upserts make a second run safe. |
| `no QCEW file` | BLS did not publish a quarter in the last two years | Examine the QCEW release calendar. |

If there are no keys, the refresh fails, and the **Make sure that the snapshot has data** step stops the publish. The keys are the `BLS_API_KEY` and `CENSUS_API_KEY` secrets in the `data` environment.

### The site workflow says that there is no data snapshot

The `data-snapshot` release does not exist yet. Start the **Data refresh** workflow by hand. When it succeeds, it starts the **Site** workflow.

### The database is empty or not correct

All data comes from public federal sources, so you can always load it again:

```
.venv\Scripts\python.exe -m alembic downgrade base
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m ingest.refresh
```

To use the published data instead, download `snapshot.tar.gz` from the `data-snapshot` release, extract it to a folder, and import it into the empty tables:

```
.venv\Scripts\python.exe -m tools.snapshot import <folder>
```

### There is no USWDS build output

`app/static` is build output, and git ignores it. A new clone does not have it:

```
npm ci --ignore-scripts
npm run build
```

Use `npm run build`, not `npx gulp compile`. On a new clone, `compile` fails, because its sprite step reads an icon folder that the copy step makes.

---

## 8. Service levels

| Severity | Definition | Response time |
| --- | --- | --- |
| 1 | The site is down, or the data is not correct. | 1 business day |
| 2 | A feature fails, but a workaround exists. | 3 business days |
| 3 | A cosmetic problem or a correction to the content | 10 business days |

The target for availability is 99.5 percent each month. Scheduled maintenance does not count against the target.
