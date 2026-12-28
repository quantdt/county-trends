# Documentation — County Profile

Version 3.0 · 28 December 2026 · Quantitative Data Technologies, LLC

This file is the list of the files in this folder. It tells what each file is and who owns it. It does not repeat their contents.

**For the full documentation, open [`build-record.html`](build-record.html).** It is the documentation set, with a section for each unit of work and the evidence for each acceptance criterion.

## Files in this folder

| File | What it is | Owner role | Version |
| --- | --- | --- | --- |
| `build-record.html` | The documentation set, with one section for each unit of work | Technical writer | 3.0 |
| `README.md` | This list | Technical writer | 3.0 |
| `data-dictionary.md` | Document 3 of the set of section 11. Each stored field, with its source, unit, vintage and verification date. | Data engineer | 2.0 |
| `runbook.md` | Document 4 of the set of section 11. Deploy, refresh, recover. | Application engineer | 2.0 |
| `quality-control-plan.md` | Document 5 of the set of section 11. What QDT checks before a release, and what occurs when a check fails. | Lead | 2.0 |
| `transition-out-plan.md` | Document 6 of the set of section 11. The handover to a successor vendor. | Lead | 2.0 |
| `sbom.md` | Document 7 of the set of section 11, in a form that a person can read. A tool makes it. | Application engineer | 2.0 |
| `sbom.json` | Document 7 in CycloneDX 1.6. `tools/generate_sbom.py` makes it. Nobody changes it by hand. | Application engineer | 2.0 |
| `secure-development-attestation.md` | Document 8 of the set of section 11. **Prepared, not signed.** Optional since OMB M-26-05. | Owner of the company | 2.0 |
| `vulnerability-disclosure-policy.md` | Document 9 of the set of section 11. OMB M-20-32. | Lead | 2.0 |

## The documentation set of section 11

Specification section 11 tells the team to write nine documents. **Seven of the nine are complete.**

| # | Document | Status |
| --- | --- | --- |
| 1 | Accessibility Conformance Report (VPAT 2.5 Rev 508) | Blocked on WP-11 |
| 2 | Section 508 test results (Trusted Tester 5.1 or later) | Blocked on WP-11 |
| 3 | Data dictionary | Complete |
| 4 | Runbook | Complete |
| 5 | Quality Control Plan | Complete |
| 6 | Transition-Out Plan | Complete |
| 7 | Software Bill of Materials | Complete |
| 8 | Secure Software Development Attestation | Prepared. Optional. Not signed. |
| 9 | Vulnerability Disclosure Policy | Complete |

Documents 1 and 2 report on tests that did not occur yet, so nobody can write them now. Nobody in the team of engineers can sign document 8.

## Rules for this folder

- Each document is a separate file. No document is part of a different document.
- Each document starts with a version number and a date.
- Each file in this folder is in the table above. A test makes sure of this, so nobody can add a document without a line in the table.
- The team updates the data dictionary when a work package changes the data, not at the end. A test compares it with the live schema.
- A tool makes the Software Bill of Materials from the build. Nobody writes it by hand. To make it again, run `python tools/generate_sbom.py`.
- The owner of the company signs the Secure Software Development Attestation. No engineer and no tool can give that signature. A test fails if a person removes its notice, or puts a value in its signature block.
- All documents use ASD-STE100 Simplified Technical English. See [`STYLE.md`](../STYLE.md) in the root of the repository. The **Docs style** workflow checks each document.
