# Secure Software Development Attestation — County Profile

Document 8 of the documentation set (Specification section 11).

Version 2.0 · 28 December 2026 · Owner: **Owner of the company** · Quantitative Data Technologies, LLC

QDT prepared this document against the CISA Secure Software Development Attestation Common Form. The form implemented OMB Memoranda M-22-18 and M-23-16.

**This document is optional.** On 23 January 2026, OMB M-26-05 rescinded M-22-18 and M-23-16. The CISA form is now optional, and an agency can ask for an SBOM instead. QDT keeps this draft for an agency that asks for the form.

---

> ## THIS DOCUMENT IS NOT SIGNED
>
> It is a prepared draft. It contains no attestation. Do not send it to an agency in this state.
>
> **The owner of the company signs it personally.** Before the owner of the company signs, the owner reads the CISA Common Form and makes sure that each statement is true. No engineer can sign it. No tool can generate the signature. Nothing in this repository can supply it.
>
> The evidence below lets the signer check each statement. The engineers collect the evidence. The engineers do not decide if the evidence is sufficient.

---

## Version history

| Version | Date | Change |
| --- | --- | --- |
| 1.0 | 16 August 2026 | Prepared, not signed (WP-10) |
| 2.0 | 28 December 2026 | Optional under OMB M-26-05. The evidence agrees with the GitHub Actions build. Written in STE. |

---

## 1. Software covered

| Field | Value |
| --- | --- |
| Producer | Quantitative Data Technologies, LLC |
| Software | County Profile (Demo A1) |
| Version | 0.1.0 |
| Description | A Flask application that shows county labor market and population data from PostgreSQL. It is deployed as a static site on GitHub Pages. |

## 2. The attestation statements, and the evidence for each

The Common Form asks the producer to attest to four groups of practices. Each group follows in short form, with the evidence that this project can show.

### 2.1 The producer develops and builds the software in secure environments, with administratively separate roles

| Evidence | Status |
| --- | --- |
| The source is in version control. Each unit of work is a separate commit. | Yes |
| A build from a new clone gives the same result. | Yes. `pip install -e ".[dev]"`, `npm ci`, `npm run build` |
| Each dependency version is pinned, with no version ranges. | Yes. Specification section 4.3 tells this, and `tools/check_versions.py` examines it. |
| The deployed site comes from GitHub-hosted runners, not from a developer computer. | Yes. The **Site** workflow builds and deploys each release. |
| Multi-factor authentication on the code repository | **The signer must confirm this.** The repository does not show it. |
| An administratively separate build environment | **No.** One developer makes this demonstration project. The GitHub runners are separate machines, but the same person controls the repository and the workflows. |

**The signer must read the last row.** A demonstration project that one person makes does not have administratively separate build roles. If the signer sends the Common Form, the signer cannot attest to this practice without a qualification.

### 2.2 The producer makes a good-faith effort to keep the source code supply chain trusted

| Evidence | Status |
| --- | --- |
| A Software Bill of Materials from the build | Yes. [`sbom.json`](sbom.json), CycloneDX 1.6 |
| A tool makes the SBOM. Nobody writes it by hand. | Yes. `tools/generate_sbom.py`, and the **SBOM** workflow at each push to `main` |
| A review of the dependencies on a schedule | Yes. Each month, as specification section 10.2 tells. Dependabot also looks for new versions of the GitHub Actions, pip and npm dependencies each week. |
| The project finds and corrects components with known vulnerabilities. | Partial. See below. |
| The project removes dependencies that it does not use. | Yes. QDT removed pandas on 16 August 2026, and the scanner packages on 28 December 2026. |
| Each third-party action is pinned to a full commit ID. | Yes. A test makes sure of this. |

**The signer must know why this is partial.** The build does not run a vulnerability scanner, for example `pip-audit` or `npm audit`. The project checks if the dependencies are current. That is not the same check: a package can be current and also have a vulnerability.

`tools/check_versions.py` and Dependabot report new versions and the end of support of the runtimes. They do not report CVEs. GitHub can send Dependabot alerts for CVEs. For this, the owner of the repository must select **Enable** for **Dependabot alerts** in the settings of the repository.

### 2.3 The producer keeps the provenance of the internal code and the third-party components

| Evidence | Status |
| --- | --- |
| The provenance of the third-party components | Yes. The SBOM records the name, the version, the license and the package URL of each component. |
| What ships, and what is only a build tool | Yes. The SBOM marks each component that ships, and each component that is only for the build or the tests. |
| The provenance of the internal code | Yes. The full git history, with one commit for each unit of work |

### 2.4 The producer uses automatic tools to find security vulnerabilities and to correct them

| Evidence | Status |
| --- | --- |
| Automatic tests at each push and each pull request | Yes. 304 tests in the **Tests** workflow |
| Automatic accessibility checks | Yes. pa11y-ci with the axe and HTML_CodeSniffer engines. If a check fails, the workflow does not deploy. |
| Security headers on the server, and the same policies as meta elements on the static site | Yes. CSP, HSTS, nosniff, frame-deny and referrer policy. Tests examine them. |
| No secrets in version control | Yes. Git ignores `.env`, and `.env.example` holds only names. gitleaks scans each commit and the full history. |
| No secrets in the published data | Yes. The leak check examines the data snapshot before each publish. |
| A policy for vulnerability reports | Yes. [Vulnerability Disclosure Policy](vulnerability-disclosure-policy.md) |
| An automatic scan of the dependencies for vulnerabilities | **No.** See 2.2. |
| The checks stop a merge | **Not yet.** See below. |

**The checks report, but they cannot block a merge yet.** The repository is public, so GitHub allows a ruleset that makes the checks necessary. The owner of the repository has not set this ruleset yet (runbook, section 5). Until then, a pull request with a failed check can merge.

## 3. Items that the signer must decide before the signature

This section is honest, because this document must let the signer make a decision with all the facts.

- **There is no administratively separate build environment.** One developer controls the repository and the workflows. The signer cannot attest to section 2.1 without a qualification.
- **There is no automatic vulnerability scanning in the build.** The project checks if the versions are current, but it does not check for CVEs.
- **The checks cannot block a merge yet.** The owner of the repository has not set the ruleset on `main`.
- **There is no Section 508 conformance test yet.** WP-11 did not run. This item is not part of the secure development attestation. But a producer that attests to one federal requirement must know about a different requirement that is not complete.
- **Multi-factor authentication on the repository.** The repository does not show it. The signer must confirm it.

The documentation set does not hide these items. Each item is also in the build record and in the list of known gaps of the Quality Control Plan.

## 4. Attestation

*The owner of the company completes this section, and only after the checks of section 3.*

I attest that the software identified in section 1 is developed in conformity with the secure software development practices referenced above. This attestation is subject to any qualifications recorded in section 3.

| Field | |
| --- | --- |
| Name | |
| Title | |
| Company | Quantitative Data Technologies, LLC |
| Signature | |
| Date | |

---

## 5. For the engineers

Do not complete section 4. Do not add a name, a date, a typed signature or an image of a signature. Do not remove the notice at the top of this document.

If the signer asks for more evidence, add it to section 2, with a link to where the signer can verify it. Do not write a summary that makes a gap look complete.
