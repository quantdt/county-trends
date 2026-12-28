# Quality Control Plan — County Profile

Document 5 of the documentation set (Specification section 11).

Version 2.0 · 28 December 2026 · Owner: Lead · Quantitative Data Technologies, LLC

## Purpose

This plan tells you what QDT checks before a release, who does each check, and what occurs when a check fails. It describes the process that QDT used to build this demo. It does not describe a goal.

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | First issue (WP-10) |
| 2.0 | 28 December 2026 | The gates run in GitHub Actions. Static site on GitHub Pages. Written in STE. |

---

## 1. The principle

**Do not make a claim until you check it.**

QDT shows each acceptance criterion of this build on a system that runs, or records it as not met. There is no third category. If a person marks a criterion as met only because the code looks correct, that is a claim. A reviewer looks for claims.

This rule is necessary for a work sample that must pass a federal review.

### Examples from this build

QDT found five problems in this build on a system that ran, not in a review of the code. A review of the code would not find them:

| Problem | How QDT found it | Would a review of the code find it? |
| --- | --- | --- |
| The LAUS load wrote 3 counties of 158, and the job ended without an error. | A query of the county coverage after a successful run | No. The number of rows looked correct. |
| Census sends `-555555555` for a controlled estimate. | A load of live data | No. The API documents it in a place that is difficult to find. |
| The chart regions scrolled, but the keyboard could not get to them. | axe, after pa11y passed | No. A mouse user does not see the problem. |
| The support for Node 20 had ended. | A check of the support dates, not the version numbers | No. The pin looked correct. |
| The project declared pandas, but no code imported it. | A check of the code behind a pin that was held back | No. The hold had a reason that looked correct. |

The pandas case teaches the most. The reason for the hold came from the release notes of the library. The reason was correct and specific, but it described a risk to code that did not exist. A reason that looks correct is the most dangerous type of error, because nobody looks further.

---

## 2. Checks before a release

All four gates must pass. If the lead does not apply a gate, the lead must record the reason.

### Gate 1 — Automatic tests

The **Tests** workflow runs the tests at each push and each pull request. To run them on your computer:

```
.venv\Scripts\python.exe -m pytest
```

There are 304 tests. No test makes a network call. The network tests replace the HTTP client with a client that fails, and then they open each route.

**The release stops if:** a test fails, or the number of tests decreases and the commit does not give the reason.

### Gate 2 — Automatic accessibility check

The **Site** workflow checks the built pages with pa11y-ci, with the axe engine and the HTML_CodeSniffer engine. It checks 40 pages. Then it checks the index page and the Fairfax County page again at 320 and 640 pixels wide.

**QDT uses two engines, because they do not find the same defects.** In this build, axe found a keyboard defect on three regions of each page, and pa11y passed these regions. With only one engine, the defect would be in the release.

**The release stops if:** an engine finds one violation. If the check fails, the workflow does not deploy the site. The axe results that need review are warnings. Gate 4 examines them.

An automatic check is not a conformance claim. It finds only part of the defects. Gate 4 decides conformance.

### Gate 3 — Live data verification

A successful data refresh does not prove that the data arrived.

1. Read the row counts in the log of the **Data refresh** workflow.
2. Compare the number of counties with data and the number of counties in scope:
   ```
   select count(distinct fips) from laus_observation;
   ```
3. Read the `status` and `rows_written` columns of `refresh_log`.

**The release stops if:** the coverage is less than the scope and there is no recorded reason. The release also stops if `health.json` shows a source as not current.

### Gate 4 — Manual accessibility test

A certified tester does the Trusted Tester 5.1 process (or a later version), as specification section 12 tells. The automatic checks do not replace this test.

**The release stops if:** a Level A or Level AA defect is open.

**This gate is blocked.** The tester must have the DHS Trusted Tester certification first. This is WP-11, and it is the largest open item of the project. Do not say that the site conforms to Section 508 until WP-11 is complete.

---

## 3. Roles

| Role | Owns |
| --- | --- |
| Lead | This plan, the Transition-Out Plan, the Vulnerability Disclosure Policy, the decision to release |
| Data engineer | The data load, the data dictionary, the accuracy of the data against the source |
| Application engineer | The application code, the workflows, the runbook, the SBOM |
| Accessibility tester | The Trusted Tester results, the Accessibility Conformance Report |
| Owner of the company | The Secure Software Development Attestation, if a customer asks for it |

Nobody approves their own work at Gate 4. The accessibility tester is not the person who wrote the markup.

---

## 4. Specification amendments

The specification (v1.3) has 27 recorded amendments. Each is a decision with a reason. A tool writes them into an appendix of the specification. QDT keeps the specification and the tool in a private repository, and gives them with a handover. Nobody changes the specification without a record.

**An amendment is not a defect.** A specification that a team writes before it uses the APIs will contain errors, and the work is to find them. Each change must have a record of its evidence and the approval of the lead.

There are four types of amendments:

| Type | Example | Approval |
| --- | --- | --- |
| The specification was not correct. | LAUS series identifiers have 20 characters, not 19. | Evidence from the live API |
| The environment is different from the assumption. | PostgreSQL 17, not 18, because of Windows 10 | Lead |
| The build found a better decision. | Remove pandas, because no code imports it. | Lead |
| The host changed. | Static site on GitHub Pages, because QDT cannot get a cloud.gov account (amendments C.18 to C.27, 28 December 2026) | Lead |

---

## 5. When a check fails

1. Stop. Do not merge, and do not release.
2. Make the failure occur again. Record what occurred, with the output.
3. Correct the cause, not the symptom. For example, axe found scroll regions that the keyboard could not get to. QDT made the chart fit its column. QDT did not add a tab stop to a region that must not scroll.
4. Add a test that finds the failure. Each problem in section 1 now has a test.
5. Run all the gates again, not only the gate that failed.

---

## 6. Known gaps

QDT records the gaps and does not hide them. A quality plan with no gaps does not describe a real project.

| Gap | Effect | Owner | Status |
| --- | --- | --- | --- |
| No Trusted Tester test yet | QDT cannot make a Section 508 conformance claim. | WP-11 | Open |
| The checks do not stop a merge yet | A pull request with a failed check can merge, until NG sets a ruleset on `main` (runbook, section 5). | Lead | Open. The repository is public now, so GitHub allows a ruleset. |
| No deployed host | HTTPS could not be shown on a live site. | Lead | Closed on 28 December 2026: GitHub Pages serves the site only on HTTPS. |
| `@axe-core/cli` needs Chrome | The local scans had to use the Chromium of pa11y. | Application engineer | Closed: pa11y-ci runs the axe engine (amendment C.20). |

---

## 7. Release checklist

Each line must be true. A person who is not its author can check each line.

- [ ] The **Tests** workflow passes.
- [ ] The **Site** workflow passes: STE check, secret scan, and zero accessibility violations.
- [ ] `health.json` shows a recent refresh for all three sources.
- [ ] The county coverage agrees with the scope of the data refresh.
- [ ] The data dictionary agrees with the live schema. A test makes sure of this.
- [ ] The SBOM comes from the current build.
- [ ] Each acceptance criterion is met, or the record gives the reason why it is not met.
- [ ] The Trusted Tester results show no open Level A or Level AA defect.
- [ ] The lead approved each specification amendment since the last release.
