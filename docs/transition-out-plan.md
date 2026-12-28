# Transition-Out Plan — County Profile

Document 6 of the documentation set (Specification section 11).

Version 2.0 · 28 December 2026 · Owner: Lead · Quantitative Data Technologies, LLC

## Purpose

This plan tells a successor vendor how to continue the operation of this system. It assumes that the new team cannot talk to the old team, because the plan must work in that case.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | First issue (WP-10) |
| 2.0 | 28 December 2026 | Static site on GitHub Pages, monthly data refresh, data snapshot. Written in STE. |

---

## 1. What QDT gives to the successor

| Item | Location | Notes |
| --- | --- | --- |
| Source code | The git repository `quantdt/county-trends`, with its full history | A public repository under the Apache License 2.0 |
| Specification | `A1_County_Profile_Implementation_Spec.docx` | The original, with no changes. QDT gives it with the handover. It is not in the public repository. |
| Amended specification | Specification v1.3, written by a QDT tool | 27 amendments in an appendix, each with its reason. QDT gives it with the handover. |
| Documentation set | `docs/` | The nine documents of specification section 11 |
| Build record | `docs/build-record.html` | Each acceptance criterion and its evidence |
| Database schema | `migrations/versions/` | The migrations run forward and backward. |
| Data | The `data-snapshot` release, and the public APIs | The successor can load all data again. No data is lost. |
| Workflows | `.github/workflows/` | Tests, data refresh, site build and deploy, checks |

### What QDT does not give

- **API keys.** BLS and Census give each key to one person, and a key cannot move to a different person. The successor gets new keys. The two keys are free, and each key comes by email in a few minutes. Neither service has a page where you can see a key again.
- **The `.env` file.** Git ignores this file. `.env.example` gives the name of each variable.
- **The repository secrets.** The successor adds its own keys as the `BLS_API_KEY` and `CENSUS_API_KEY` secrets in the `data` environment.
- **`app/static`.** `npm run build` makes this folder. A new clone does not have it.

---

## 2. Make a new system

A successor can make a local system that operates in less than one hour. The [Runbook](runbook.md) gives the full procedure. These are the main steps:

1. Install Python 3.13, PostgreSQL 17 and Node.js 24 LTS.
2. Clone the repository. Make a virtual environment, and run `pip install -e ".[dev]"`.
3. Run `npm ci --ignore-scripts`, and then `npm run build`.
4. Get a BLS key and a Census key. Copy `.env.example` to `.env`.
5. Make the database, and run `alembic upgrade head`.
6. Run `python -m ingest.refresh`.
7. Run `pytest`. Then write the site with `python -m tools.freeze`, and look at it with `python -m tools.serve`.

To operate the system on GitHub, the successor does these steps in its own copy of the repository:

1. Set the GitHub Pages source to **GitHub Actions**.
2. Make the `data` environment for `main`, and add the two keys as secrets.
3. Start the **Data refresh** workflow. It starts the **Site** workflow when it ends.

**The checks are more important than the setup.** Before you think that the environment is correct, run `pytest` and the accessibility check of the runbook. A page that shows correctly proves less than tests that pass. This build made a page that showed correctly when 155 of 158 counties had no data.

---

## 3. What the successor must know

These items cost this team time, and the code does not show them clearly.

### The specification has 27 amendments

Read the appendix of amendments before you read the specification. The original has some statements about the federal APIs that are not correct. For example, a LAUS series identifier has 20 characters, not 19. If you follow the specification exactly, the API returns "Series does not exist".

The list of amendments shows where the document and the real system are different. Read each amendment.

### A successful run does not mean that the data is complete

A data load can end without an error and write thousands of rows, but load only part of its scope. Count the counties with data, not the rows. This was a real defect in this build. For this reason, the runbook and the Quality Control Plan both tell you to count the counties.

### Two accessibility engines are necessary

The axe engine and the HTML_CodeSniffer engine do not find the same defects. In this build, axe found a keyboard defect on three regions of each page, and pa11y passed these regions. The **Site** workflow runs both engines through pa11y-ci. Do not remove one of them.

### No page calls a federal API

Each page reads the database, and the static site reads the snapshot. Keep this rule. It lets the site continue to operate when a federal API stops. The tests make sure of this rule: they replace the HTTP client with a client that fails, and then they open each route.

### The static site needs the base path

GitHub Pages serves the site at `/county-trends/`, so each link starts with that path. `tools/freeze.py` sets the path. If the successor uses a different repository name or a custom domain, give the new address with `--base-url`, and set `base-path` in `.github/workflows/site.yml`.

### Start Flask again after you change a template

Outside debug mode, Flask keeps a copy of each Jinja template. If a template change seems to have no effect, this is usually the cause.

---

## 4. Work that is not complete

QDT gives these items as not complete, with the reason.

| Item | Status | What it needs |
| --- | --- | --- |
| WP-11 Accessibility test | Not started | The DHS Trusted Tester 5.1 certification. The course is free, and the tester sets the speed. It takes some days. Documents 1 and 2 need WP-11. |
| Accessibility Conformance Report | Not started | WP-11 |
| Section 508 test results | Not started | WP-11 |
| Secure Software Development Attestation | Prepared, not signed. Optional since OMB M-26-05. | The owner of the company signs it, if a customer asks for it. |
| Ruleset on `main` | Not set | The owner of the repository sets it (runbook, section 5). |

**QDT made no Section 508 conformance claim. Nobody can make this claim until WP-11 is complete.** The automatic checks pass, but they find only part of the defects. A conformance claim from automatic checks only is the failure that the process of this project must prevent.

---

## 5. Handover sessions

If a live handover is possible, do these sessions in this sequence:

| Session | Length | Subject |
| --- | --- | --- |
| Architecture and data flow | 2 hours | Why the data load is separate from the pages, and what depends on that |
| The federal APIs | 2 hours | Rate limits, jam values, series identifiers, release calendars, the October 2025 gap |
| Accessibility | 2 hours | Why each SVG has its own description, why the tables are in a disclosure, and what WP-11 must do |
| Build, workflows and deploy | 1 hour | The gates, the snapshot, the static site, the base path |
| The amendments | 1 hour | Each change to the specification, and its evidence |

If a handover is not possible, read these documents in this sequence: the build record, this plan, the runbook, and the appendix of amendments.

---

## 6. Access to remove

At the end of the transition, do these steps:

1. Remove the persons who leave from the repository.
2. Change all deploy credentials.
3. Revoke the BLS and Census keys of the old team, and remove them from the `data` environment.
4. Move or close the security contact in the Vulnerability Disclosure Policy.
5. Make sure that the successor can do a full data refresh with its own keys.

The last step is the real test of the transition. The handover is not complete until the successor loads live data with its own keys.

---

## 7. Data

All data comes from public federal sources, and you can load it again. There is no private data set, no personal data, and no data that the APIs cannot give again.

If the successor loses the database, these commands make it again:

```
alembic upgrade head
python -m ingest.refresh
```

At the demo scope, this takes approximately one minute. For all states, the QCEW load alone has 3,222 requests, 1.15 GB and approximately 24 minutes for each quarter.

The successor can also import the last published data from the `data-snapshot` release with `python -m tools.snapshot import <folder>`.
