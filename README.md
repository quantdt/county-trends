# County Trends

Labor market and population data for each county in Virginia, Maryland and the District of Columbia, on one accessible page for each county.

> Built by QDT with public data. Not affiliated with or endorsed by any government agency.

**Live demo:** [quantdt.github.io/county-trends](https://quantdt.github.io/county-trends/)

## What it shows

Each county profile has four sections:

- The unemployment rate for the last 18 months (BLS LAUS)
- The size of the labor force for the same months (BLS LAUS)
- The largest private sector industries, with their employment and their average weekly wage (BLS QCEW)
- The population, the income and the education level, with margins of error (Census ACS 5-Year)

The top of each profile shows the key figures. These are the latest unemployment rate and labor force, with the change in 12 months. They also include the population, the median household income and the largest private industry. The four sections are cards, two in each row on a desktop.

Each chart has a data table with the exact values. On a chart, a pointer or the arrow keys show the value of each month or bar. Each section shows the date of its last data update. If a month has no value, for example October 2025, the chart shows a gap, and a note gives the reason.

The demo shows these methods and standards:

- **USWDS 3.13** for the page design (21st Century IDEA).
- **Section 508 and WCAG 2.1 AA.** Each build checks the pages with pa11y-ci, with the axe engine and the HTML_CodeSniffer engine. It also checks two pages at 320 and 640 pixels wide. The manual Trusted Tester test (WP-11) is the next step.
- **An SBOM** in CycloneDX 1.6 ([`docs/sbom.json`](docs/sbom.json)).
- **A set of federal documents:** a data dictionary, a runbook, a quality control plan and a transition-out plan. The set also has a vulnerability disclosure policy, and a secure development attestation, which is optional under OMB M-26-05. See [`docs/README.md`](docs/README.md).
- **Store, then serve.** No page calls a federal API. A monthly job loads the data, and the site shows the stored copy.
- **cloud.gov-ready.** The same Flask app can run as a live server on cloud.gov. See the [runbook](docs/runbook.md).

## Data sources

| Source | Data | Notice |
| --- | --- | --- |
| BLS Local Area Unemployment Statistics (LAUS), through the [BLS Public Data API v2](https://www.bls.gov/developers/) | The monthly unemployment rate and labor force | BLS.gov cannot vouch for the data or analyses derived from these data after the data have been retrieved from BLS.gov. |
| BLS Quarterly Census of Employment and Wages (QCEW), through the [QCEW open data files](https://www.bls.gov/cew/additional-resources/open-data/) | Private sector employment and wages by industry | The BLS notice above |
| Census Bureau American Community Survey 5-Year, through the [Census Data API](https://www.census.gov/data/developers.html) | Population, income and education, with margins of error | This product uses the Census Bureau Data API but is not endorsed or certified by the Census Bureau. |

## Stack

| Part | Tools |
| --- | --- |
| Data load | Python 3.13, httpx, SQLAlchemy Core 2, psycopg 3, Alembic, PostgreSQL 17 |
| Pages | Flask 3, Jinja, hand-written SVG charts, USWDS 3.13 (compiled with `@uswds/compile` on Node.js 24) |
| Static site | Frozen-Flask writes one HTML file for each page. GitHub Pages serves the files. |
| Checks | pytest, pa11y-ci, gitleaks, the STE check, CycloneDX |

## Run it on your computer

You must have Python 3.13, PostgreSQL 17, Node.js 24, and the two free API keys of BLS and Census. The commands are for Windows. The [runbook](docs/runbook.md) gives all the steps, and the commands for Linux and macOS.

1. Make a virtual environment, and install the dependencies:
   ```
   python -m venv .venv
   .venv\Scripts\python.exe -m pip install -e ".[dev]"
   npm ci --ignore-scripts
   npm run build
   ```
2. On the local PostgreSQL 17 server, make a database with the name `county_trends`.
3. Copy `.env.example` to `.env`. Write your keys and the database address in `.env`. Git ignores `.env`. Never commit a key.
4. Make the tables, and load the data for Virginia, Maryland and the District of Columbia:
   ```
   .venv\Scripts\python.exe -m alembic upgrade head
   .venv\Scripts\python.exe -m ingest.refresh
   ```
5. Write the static site, and start the local server:
   ```
   .venv\Scripts\python.exe -m tools.freeze
   .venv\Scripts\python.exe -m tools.serve
   ```
6. Open `http://localhost:8000/county-trends/` in a browser.
7. Run the tests:
   ```
   .venv\Scripts\python.exe -m pytest
   ```

## How the data gets updated

| Workflow | When it runs | What it does |
| --- | --- | --- |
| `data-refresh.yml` | On the 5th day of each month, and when you start it | Gets the newest LAUS, QCEW and ACS data. Publishes the data as the [`data-snapshot`](https://github.com/quantdt/county-trends/releases/tag/data-snapshot) release. Then starts the site workflow. Only this workflow gets the API keys. |
| `site.yml` | Each Monday, after each data refresh, at each push to `main`, and when you start it | Loads the snapshot into PostgreSQL, and writes the static site. Checks the page text, the secrets and the accessibility. Then deploys the site to GitHub Pages. |
| `tests.yml` | At each push and each pull request | Runs the tests with PostgreSQL 17 |
| `docs-style.yml`, `secret-scan.yml`, `sbom.yml` | At each push. The secret scan also runs each Monday. | Check the documents against the STE rules, scan the git history for secrets, and make an SBOM |

If a source fails, the snapshot keeps the last good data of that source. The run fails, so GitHub sends an email.

## Documents

[`docs/README.md`](docs/README.md) lists the documents. The [build record](docs/build-record.html) gives the evidence for each acceptance criterion. All documents use ASD-STE100 Simplified Technical English ([`STYLE.md`](STYLE.md)).

## License

Apache License 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
