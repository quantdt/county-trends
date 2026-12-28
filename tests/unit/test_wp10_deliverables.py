"""WP-10 documentation set tests.

Specification section 11 requires nine documents. These tests cover the ones
WP-10 produces, and guard the two properties that matter most:

  The SBOM is generated from the build, never written by hand.
  The attestation is never signed by anything in this repository.

No test makes a network call.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"

SBOM_JSON = DOCS / "sbom.json"
SBOM_MD = DOCS / "sbom.md"
ATTESTATION = DOCS / "secure-development-attestation.md"


# --- Document 7: Software Bill of Materials --------------------------------


@pytest.fixture(scope="module")
def sbom() -> dict:
    assert SBOM_JSON.is_file(), "run `python tools/generate_sbom.py`"
    return json.loads(SBOM_JSON.read_text(encoding="utf-8"))


def test_the_sbom_is_cyclonedx(sbom):
    assert sbom["bomFormat"] == "CycloneDX"
    assert sbom["specVersion"] == "1.6"


def test_the_sbom_records_the_tools_that_made_it(sbom):
    """Section 11: generated from the build, never written by hand.

    A reader must be able to tell which generator produced it and reproduce
    the result, so the tool chain is part of the document.
    """
    names = {t["name"] for t in sbom["metadata"]["tools"]["components"]}

    assert "cyclonedx-bom" in names
    assert "@cyclonedx/cyclonedx-npm" in names
    assert "tools/generate_sbom.py" in names


def test_the_sbom_names_the_supplier_and_the_subject(sbom):
    assert sbom["metadata"]["supplier"]["name"].startswith("Quantitative Data")
    assert sbom["metadata"]["component"]["name"] == "county-trends"


def test_every_component_declares_whether_it_ships(sbom):
    """Listing build tooling as delivered would overstate the surface."""
    for component in sbom["components"]:
        scopes = [p["value"] for p in component["properties"] if p["name"] == "qdt:scope"]
        assert scopes, f"{component['name']} has no qdt:scope"
        assert scopes[0] in {"ships", "build"}


def test_the_shipping_components_are_the_runtime_dependencies(sbom):
    ships = {
        c["name"].lower()
        for c in sbom["components"]
        if c["properties"][0]["value"] == "ships"
    }

    # Declared runtime dependencies must all be present.
    for required in ("flask", "sqlalchemy", "psycopg", "httpx", "alembic",
                     "jinja2", "python-dotenv", "truststore"):
        assert required in ships, f"{required} is missing from the shipping set"

    # Development tooling must not be.
    for excluded in ("pytest", "pyyaml", "pa11y-ci", "chromedriver"):
        assert excluded not in ships, f"{excluded} is marked as shipping"


def test_uswds_ships_because_its_output_is_deployed(sbom):
    """The compiled CSS and JavaScript are copied into app/static."""
    ships = {
        c["name"]
        for c in sbom["components"]
        if c["properties"][0]["value"] == "ships"
    }

    assert "@uswds/uswds" in ships


def test_pandas_is_absent_from_the_sbom(sbom):
    """Removed on 16 August 2026: nothing imported it."""
    names = {c["name"].lower() for c in sbom["components"]}

    assert "pandas" not in names
    assert "numpy" not in names


def test_the_readable_sbom_says_it_is_generated(sbom):
    text = SBOM_MD.read_text(encoding="utf-8")

    # Written in STE since 28 December 2026: "A tool makes this document."
    assert "a tool makes this document" in text.lower()
    assert "do not change it by hand" in text.lower()
    assert "tools/generate_sbom.py" in text


# --- Document 8: the attestation, which must stay unsigned -----------------


@pytest.fixture(scope="module")
def attestation() -> str:
    assert ATTESTATION.is_file()
    return ATTESTATION.read_text(encoding="utf-8")


def test_the_attestation_declares_itself_unsigned(attestation):
    assert "THIS DOCUMENT IS NOT SIGNED" in attestation


def test_the_attestation_says_who_alone_can_sign_it(attestation):
    # Normalised, because the sentence wraps inside a blockquote and the
    # test is about what the document says, not how it is laid out.
    flat = " ".join(attestation.replace(">", " ").split()).lower()

    assert "owner of the company" in flat
    assert "no engineer can sign it" in flat
    assert "no tool can generate the signature" in flat


def test_the_signature_block_is_empty(attestation):
    """The one property of this document that must never drift.

    A filled signature block is a legal claim. Nothing in this repository is
    permitted to make it, so the test reads the block rather than trusting
    the notice at the top.
    """
    block = attestation[attestation.index("| Field | |"):]
    rows = [line for line in block.splitlines() if line.startswith("|")]

    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if len(cells) < 2:
            continue
        label, value = cells[0], cells[1]
        if label.lower() in {"name", "title", "signature", "date"}:
            assert value == "", f"the {label} field has been filled in: {value!r}"


def test_the_attestation_records_the_gaps_rather_than_hiding_them(attestation):
    """A signer who cannot see the gaps cannot make an informed decision."""
    section = attestation[attestation.index("## 3."):attestation.index("## 4.")]

    for gap in ("administratively separate", "vulnerability scanning",
                "block a merge", "508"):
        assert gap in section, f"section 3 does not mention {gap}"


# --- Documents 5, 6 and 9 --------------------------------------------------


@pytest.mark.parametrize(
    "filename,owner",
    [
        ("quality-control-plan.md", "Lead"),
        ("transition-out-plan.md", "Lead"),
        ("vulnerability-disclosure-policy.md", "Lead"),
        ("secure-development-attestation.md", "Owner of the company"),
        ("sbom.md", "Application engineer"),
    ],
)
def test_each_document_names_its_owner(filename, owner):
    text = (DOCS / filename).read_text(encoding="utf-8")

    assert owner.lower() in text[:600].lower(), f"{filename} does not name its owner"


@pytest.mark.parametrize(
    "filename",
    ["quality-control-plan.md", "transition-out-plan.md",
     "vulnerability-disclosure-policy.md", "secure-development-attestation.md",
     "sbom.md"],
)
def test_each_document_carries_a_version_and_a_version_history(filename):
    text = (DOCS / filename).read_text(encoding="utf-8")

    assert re.search(r"Version \d+\.\d+", text), "no version"
    assert "Version history" in text, "no version history table"


def test_the_disclosure_policy_states_a_response_time():
    """OMB M-20-32 asks for a commitment, not an intention."""
    text = (DOCS / "vulnerability-disclosure-policy.md").read_text(encoding="utf-8")

    assert "3 business days" in text
    assert re.search(r"scope", text, re.I)
    # The contact is GitHub's private vulnerability report, or an address.
    assert "Report a vulnerability" in text or "@" in text, "no contact method"


def test_the_quality_plan_lists_its_own_gaps():
    """A quality plan that claims no gaps is not describing a real project."""
    text = (DOCS / "quality-control-plan.md").read_text(encoding="utf-8")

    assert "Known gaps" in text
    assert "Trusted Tester" in text


def test_the_transition_plan_says_what_is_not_handed_over():
    text = (DOCS / "transition-out-plan.md").read_text(encoding="utf-8")

    assert "what qdt does not give" in text.lower()
    assert "API keys" in text or "api keys" in text.lower()


# --- The set as a whole ----------------------------------------------------


def test_the_manifest_records_seven_of_the_nine_as_complete():
    manifest = (DOCS / "README.md").read_text(encoding="utf-8")

    assert "Seven of the nine are\ncomplete" in manifest or "Seven of the nine" in manifest
    # The two that cannot be written yet must still be listed, as blocked.
    assert manifest.count("Blocked on WP-11") == 2


def test_no_document_claims_section_508_conformance():
    """The claim WP-11 has not yet earned.

    Automated scans pass, but they find a fraction of defects. A conformance
    claim made on a scan alone is the specific failure this process exists to
    prevent, so no document may imply one.
    """
    pattern = re.compile(
        r"(is|are)\s+(fully\s+)?(section\s+508|WCAG)\s+conformant", re.I
    )
    for path in DOCS.glob("*.md"):
        text = path.read_text(encoding="utf-8")
        assert not pattern.search(text), f"{path.name} claims conformance"
