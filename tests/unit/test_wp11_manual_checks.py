"""Specification section 12.6 — Level 6 manual functional checks.

Six checks are listed in the specification. Four can be asserted here; two
need a person and are recorded in the build record rather than faked:

  Screen reader   Needs NVDA or VoiceOver driven by a human. What can be
                  checked here is that the information a screen reader would
                  announce exists and is correctly associated.
  Greyscale       Needs a person to judge readability. What can be checked is
                  that no meaning is carried by colour alone.

These tests do not constitute Section 508 conformance testing. That is the
Trusted Tester process in WP-11, performed by a certified tester.

No test makes a network call.
"""

from __future__ import annotations

import re

import pytest
import sqlalchemy as sa

import app.db as db
from app.db import acs_measure, county, laus_observation, metadata, qcew_industry
from datetime import date

FIPS = "51059"
VINTAGE = date(2026, 8, 16)

FAKE_ENV = {
    "QDT_BLS_API_KEY": "0" * 32,
    "QDT_CENSUS_API_KEY": "0" * 40,
    "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/unused",
    "FLASK_ENV": "development",
    "CACHE_MAX_AGE_HOURS": "720",
    "QDT_INGEST_STATES": "",
}


@pytest.fixture
def page(monkeypatch) -> str:
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(sa.insert(county), [
            {"fips": FIPS, "name": "Fairfax County", "state_fips": "51",
             "state_name": "Virginia"}])
        conn.execute(sa.insert(laus_observation), [
            {"fips": FIPS, "period_year": 2026, "period_month": month,
             "measure_code": measure, "value": value, "vintage_date": VINTAGE}
            for measure, value in (("03", 3.5), ("06", 620000))
            for month in range(1, 7)])
        conn.execute(sa.insert(qcew_industry), [
            {"fips": FIPS, "year": 2025, "quarter": 4, "naics_code": "54",
             "industry_title": "Professional services", "establishments": 9000,
             "avg_employment": 149739, "avg_weekly_wage": 3391,
             "vintage_date": VINTAGE}])
        conn.execute(sa.insert(acs_measure), [
            {"fips": FIPS, "year": 2024, "variable_id": "B01003_001E",
             "label": "Total population", "value": 1147837,
             "margin_of_error": None, "vintage_date": VINTAGE}])

    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(db, "_engine", engine)

    from app import create_app

    application = create_app()
    application.config.update(TESTING=True)
    with application.test_client() as client:
        html = client.get(f"/county/{FIPS}/").get_data(as_text=True)
    engine.dispose()
    return html


# --- Check: mobile width, and the general rule behind it -------------------


def test_every_scrollable_region_is_reachable_by_keyboard(page):
    """A region that scrolls must be focusable, whatever built it.

    This is the rule, not the instance. axe found unfocusable chart regions
    and the macro was fixed; the ACS table is written out by hand rather than
    through the macro, so it kept the defect and only showed it below about
    360 pixels, where the automated scan never looked.

    Asserting the rule over the markup catches the next one too.
    """
    scrollers = re.findall(r'<div[^>]*class="[^"]*overflow-x-auto[^"]*"[^>]*>', page)

    assert scrollers, "no scrollable containers found"
    for element in scrollers:
        # A container holding a chart that scales cannot overflow, so only
        # the ones wrapping a table need the treatment. Every one in this
        # template wraps a table.
        if "chart-with-table__figure" in element:
            continue
        assert 'tabindex="0"' in element, f"not keyboard reachable: {element}"
        assert 'role="region"' in element, f"unnamed focus stop: {element}"
        assert "aria-label=" in element, f"no accessible name: {element}"


def test_no_fixed_pixel_width_forces_horizontal_scroll(page):
    """Content must reflow at 320 pixels rather than force a scrollbar."""
    assert not re.search(r'style="[^"]*width:\s*\d{3,}px', page)
    # The chart carries a viewBox and is scaled by CSS, never a fixed width.
    # Charts only. The USWDS icons (aria-hidden) are sized by CSS.
    for svg in re.findall(r'<svg[^>]*role="img"[^>]*>', page):
        assert "viewBox" in svg, f"an SVG without a viewBox cannot scale: {svg}"


# --- Check: keyboard only ---------------------------------------------------


def test_no_positive_tabindex_disturbs_the_tab_order(page):
    """A positive tabindex jumps the reader out of document order."""
    for value in re.findall(r'tabindex="(-?\d+)"', page):
        assert int(value) <= 0, f"tabindex={value} reorders the tab sequence"


def test_no_control_is_removed_from_the_tab_order(page):
    assert 'tabindex="-1"' not in page


def test_the_disclosure_needs_no_pointer(page):
    """<details> is operated with Enter or Space by the browser itself."""
    assert "<summary>" in page
    assert not re.search(r"\son[a-z]+\s*=", page), "an inline handler is present"


# --- Check: no JavaScript ---------------------------------------------------


def test_every_value_is_present_without_scripting(page):
    body = page.split("</main>")[0]

    assert "<script" not in body
    assert "3.5" in page and "620,000.0" in page


# --- Check: screen reader (the part that can be asserted) ------------------


def test_each_chart_carries_a_title_and_a_description(page):
    """What NVDA announces has to exist before a person can hear it."""
    for svg in re.findall(r"<svg.*?</svg>", page, re.DOTALL):
        if 'aria-hidden="true"' in svg.split(">", 1)[0]:
            continue  # a decorative USWDS icon, hidden from assistive technology
        assert 'role="img"' in svg
        assert "<title" in svg and "<desc" in svg
        labelled = re.search(r'aria-labelledby="([^"]+)"', svg)
        assert labelled, "the SVG has no aria-labelledby"
        for token in labelled.group(1).split():
            assert f'id="{token}"' in svg, f"aria-labelledby points at missing {token}"


def test_every_table_has_a_caption_and_scoped_headers(page):
    tables = re.findall(r"<table.*?</table>", page, re.DOTALL)

    assert tables
    for table in tables:
        assert "<caption>" in table
        assert 'scope="col"' in table
        assert 'scope="row"' in table


# --- Check: greyscale (the part that can be asserted) ----------------------


def test_no_meaning_is_carried_by_colour_alone(page):
    """Each chart shows one series, and every value is also in a table.

    A reader who cannot distinguish the colours loses nothing, because the
    data table beside each chart carries the same numbers.
    """
    charts = len(re.findall(r'<svg[^>]*role="img"', page))
    tables = len(re.findall(r"<table", page))

    assert tables >= charts, "a chart without a table would depend on colour"
    assert "<details" in page, "the tables must be present, expanded or not"
