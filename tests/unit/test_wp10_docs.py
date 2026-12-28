"""WP-10 documentation tests.

Automates two of the WP-10 acceptance criteria:
  - Every document has a version number and a date.
  - The data dictionary lists every field in Specification section 6.

The second check is the valuable one. The schema will change as WP-3, WP-4 and
WP-5 land, and a data dictionary that silently falls behind the schema is worse
than none at all. This test fails the build instead.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from app.db import metadata

DOCS = Path(__file__).resolve().parents[2] / "docs"
DATA_DICTIONARY = DOCS / "data-dictionary.md"

# "Version 0.2 · 16 August 2026" or "Version 0.2 | 16 August 2026"
VERSION = re.compile(r"[Vv]ersion\s+\d+\.\d+")
DATE = re.compile(r"\d{1,2}\s+\w+\s+20\d{2}")


def _all_docs() -> list[Path]:
    """Every document in the folder, markdown and HTML alike."""
    return sorted(p for p in DOCS.iterdir() if p.suffix in {".md", ".html"})


def _reader_text(path: Path) -> str:
    """The text a reader actually sees.

    For HTML, drop the style block and the tags, so a version number split by
    markup (`Version <strong>0.3</strong>`) still reads as one string.
    """
    text = path.read_text(encoding="utf-8")
    if path.suffix != ".html":
        return text
    text = re.sub(r"<style\b.*?</style>", " ", text, flags=re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return re.sub(r"\s+", " ", text)


def test_docs_folder_holds_at_least_one_document():
    assert _all_docs(), "docs/ holds no documents"


@pytest.mark.parametrize("path", _all_docs(), ids=lambda p: p.name)
def test_every_document_has_a_version_number_and_a_date(path):
    text = _reader_text(path)

    assert VERSION.search(text), f"{path.name} has no version number"
    assert DATE.search(text), f"{path.name} has no date"


def test_data_dictionary_exists():
    assert DATA_DICTIONARY.is_file(), "the data dictionary is a WP-10 deliverable"


def test_data_dictionary_names_every_table():
    text = DATA_DICTIONARY.read_text(encoding="utf-8")

    missing = [name for name in metadata.tables if name not in text]
    assert not missing, f"tables absent from the data dictionary: {missing}"


def test_data_dictionary_names_every_field():
    """Spec section 6 defines the fields. Every one must be documented."""
    text = DATA_DICTIONARY.read_text(encoding="utf-8")

    missing = []
    for table_name, table in metadata.tables.items():
        for column in table.columns:
            # Fields are written as `column_name` in the markdown tables.
            if f"`{column.name}`" not in text:
                missing.append(f"{table_name}.{column.name}")

    assert not missing, f"fields absent from the data dictionary: {missing}"


def test_data_dictionary_records_the_appendix_b_checks():
    text = DATA_DICTIONARY.read_text(encoding="utf-8")

    assert "Appendix B" in text, "the Appendix B verification log is required"
    for item in ("LAUS series identifier", "QCEW CSV endpoint", "ACS 5-Year end year"):
        assert item in text, f"Appendix B item not recorded: {item}"


# --- The HTML documentation must meet the standard it documents ------------

HTML_DOC = DOCS / "build-record.html"


def _html() -> str:
    assert HTML_DOC.is_file(), f"docs/{HTML_DOC.name} is a WP-10 deliverable"
    return HTML_DOC.read_text(encoding="utf-8")


def test_html_documentation_declares_its_language():
    """WCAG 3.1.1. The same rule WP-7 must meet on the application pages."""
    assert re.search(r"<html[^>]*\slang=\"en\"", _html())


def test_html_documentation_has_a_title():
    assert re.search(r"<title>\s*\S", _html())


def test_html_documentation_has_exactly_one_h1():
    assert len(re.findall(r"<h1[\s>]", _html())) == 1


def test_html_documentation_skips_no_heading_level():
    """Spec section 8 and WP-7: h1, then h2, then h3. No level is skipped."""
    levels = [int(m) for m in re.findall(r"<h([1-6])[\s>]", _html())]

    assert levels, "no headings found"
    assert levels[0] == 1, "the first heading is not the h1"
    for previous, current in zip(levels, levels[1:]):
        assert current <= previous + 1, (
            f"heading level jumped from h{previous} to h{current}"
        )


def test_html_documentation_has_a_skip_link_first():
    """The skip link must be the first focusable element."""
    html = _html()
    body = html[html.index("<body"):]
    first_link = re.search(r"<a\s[^>]*href=\"([^\"]+)\"", body)

    assert first_link, "no links in the document"
    assert first_link.group(1).startswith("#"), "the first link is not a skip link"
    assert "main" in first_link.group(1)


def test_every_html_table_has_a_caption():
    """WP-7 requires a caption on every data table. So does this document."""
    tables = re.findall(r"<table[\s>].*?</table>", _html(), re.DOTALL)

    assert tables, "no tables found"
    for index, table in enumerate(tables):
        assert "<caption>" in table, f"table {index + 1} has no caption"


def test_every_html_table_uses_scoped_headers():
    tables = re.findall(r"<table[\s>].*?</table>", _html(), re.DOTALL)

    for index, table in enumerate(tables):
        assert 'scope="col"' in table, f"table {index + 1} has no column headers"
        assert 'scope="row"' in table, f"table {index + 1} has no row headers"


def test_html_documentation_has_a_section_for_each_completed_unit():
    """The user-facing requirement: separate sections, one per unit of work."""
    html = _html()

    for unit in ("wp1", "wp2"):
        assert f'id="{unit}"' in html, f"no section for {unit.upper()}"


def test_html_status_is_not_conveyed_by_colour_alone():
    """WCAG 1.4.1. Every status chip carries a text label, not just a colour."""
    chips = re.findall(r"<span class=\"chip chip-\w+\">([^<]*)", _html())

    assert chips, "no status chips found"
    for label in chips:
        assert label.strip(), "a status chip carries no text label"


def test_build_record_lists_all_nine_documents():
    """The presented documentation owns the status of the section 11 set."""
    html = _html()

    for document in (
        "Accessibility Conformance Report",
        "Section 508 test results",
        "Data dictionary",
        "Runbook",
        "Quality Control Plan",
        "Transition-Out Plan",
        "Software Bill of Materials",
        "Secure Software Development Attestation",
        "Vulnerability Disclosure Policy",
    ):
        assert document in html, f"the documentation set omits: {document}"


# --- The manifest and the folder must agree --------------------------------


def test_manifest_lists_every_file_in_the_docs_folder():
    """docs/README.md is the manifest. A new document cannot go unlisted.

    This is the binding that keeps the manifest and the folder from drifting
    apart as WP-9 and WP-10 add the remaining seven documents.
    """
    manifest = (DOCS / "README.md").read_text(encoding="utf-8")

    unlisted = [
        path.name
        for path in sorted(DOCS.iterdir())
        if path.is_file() and f"`{path.name}`" not in manifest
    ]

    assert not unlisted, f"files absent from the docs manifest: {unlisted}"


def test_manifest_points_at_the_build_record():
    manifest = (DOCS / "README.md").read_text(encoding="utf-8")

    assert HTML_DOC.name in manifest, "the manifest does not link to the build record"
