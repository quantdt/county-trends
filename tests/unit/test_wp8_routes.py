"""WP-8 contract and unit tests.

Interface contract (frozen — Spec section 3.1):
    GET /              -> county selector page
    GET /county/<fips> -> profile page; HTTP 404 when the FIPS code is unknown
    GET /health        -> HTTP 200, JSON with the last refresh date per source

Every test runs against a SQLite database, so no test needs PostgreSQL, and
none makes a network call.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta

import pytest
import sqlalchemy as sa

import app.db as db
from app.db import acs_measure, county, laus_observation, metadata, qcew_industry
from app.db import refresh_log

COMPLETE = "51059"
NO_QCEW = "51013"
NO_DATA_AT_ALL = "24031"
UNKNOWN = "99999"

# The fixture refresh is one day old, so it is never stale, whatever the date
# of the test run. The staleness tests move it back to 2020.
VINTAGE = date.today() - timedelta(days=1)
FAKE_ENV = {
    "QDT_BLS_API_KEY": "0" * 32,
    "QDT_CENSUS_API_KEY": "0" * 40,
    "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/unused",
    "FLASK_ENV": "development",
    "CACHE_MAX_AGE_HOURS": "720",
    "QDT_INGEST_STATES": "",
}


@pytest.fixture
def engine():
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)

    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {"fips": COMPLETE, "name": "Fairfax County", "state_fips": "51",
                 "state_name": "Virginia"},
                {"fips": NO_QCEW, "name": "Arlington County", "state_fips": "51",
                 "state_name": "Virginia"},
                {"fips": NO_DATA_AT_ALL, "name": "Montgomery County",
                 "state_fips": "24", "state_name": "Maryland"},
            ],
        )
        # Unemployment and labor force for both Virginia counties.
        conn.execute(
            sa.insert(laus_observation),
            [
                {"fips": fips, "period_year": 2026, "period_month": month,
                 "measure_code": measure, "value": value, "vintage_date": VINTAGE}
                for fips in (COMPLETE, NO_QCEW)
                for measure, value in (("03", 3.5), ("06", 620000))
                for month in range(1, 7)
            ],
        )
        # Industry data for Fairfax only, so NO_QCEW exercises the empty path.
        conn.execute(
            sa.insert(qcew_industry),
            [
                {"fips": COMPLETE, "year": 2025, "quarter": 4, "naics_code": "54",
                 "industry_title": "Professional, scientific, and technical services",
                 "establishments": 9000, "avg_employment": 149739,
                 "avg_weekly_wage": 3391, "vintage_date": VINTAGE},
                {"fips": COMPLETE, "year": 2025, "quarter": 4, "naics_code": "62",
                 "industry_title": "Health care and social assistance",
                 "establishments": 4000, "avg_employment": 76894,
                 "avg_weekly_wage": 1669, "vintage_date": VINTAGE},
            ],
        )
        conn.execute(
            sa.insert(acs_measure),
            [
                {"fips": COMPLETE, "year": 2024, "variable_id": "B01003_001E",
                 "label": "Total population", "value": 1147837,
                 "margin_of_error": None, "vintage_date": VINTAGE},
                {"fips": COMPLETE, "year": 2024, "variable_id": "B19013_001E",
                 "label": "Median household income", "value": 153637,
                 "margin_of_error": 1635, "vintage_date": VINTAGE},
                {"fips": NO_QCEW, "year": 2024, "variable_id": "B01003_001E",
                 "label": "Total population", "value": 238643,
                 "margin_of_error": None, "vintage_date": VINTAGE},
            ],
        )
        conn.execute(
            sa.insert(refresh_log),
            [
                {"source": source, "started_at": datetime.combine(VINTAGE, time(9, 0)),
                 "finished_at": datetime.combine(VINTAGE, time(9, 5)), "status": "success",
                 "rows_written": 10, "message": None}
                for source in ("laus", "qcew", "acs")
            ],
        )

    yield engine
    engine.dispose()


@pytest.fixture
def client(engine, monkeypatch):
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)
    # Point the query layer at the test database instead of PostgreSQL.
    monkeypatch.setattr(db, "_engine", engine)

    from app import create_app

    application = create_app()
    application.config.update(TESTING=True)
    with application.test_client() as test_client:
        yield test_client


def _text(response) -> str:
    return response.get_data(as_text=True)


# --- Contract: the four routes ---------------------------------------------


def test_the_selector_page_is_served(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "County Trends" in _text(response)


def test_the_profile_page_is_served(client):
    response = client.get(f"/county/{COMPLETE}/")

    assert response.status_code == 200
    assert "Fairfax County" in _text(response)


def test_an_unknown_fips_returns_404(client):
    assert client.get(f"/county/{UNKNOWN}/").status_code == 404


def test_health_returns_the_last_refresh_for_each_source(client):
    response = client.get("/health")

    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert set(body["sources"]) == {"laus", "qcew", "acs"}
    for source in body["sources"].values():
        assert source["last_successful_refresh"] == VINTAGE.isoformat()
        assert source["stale"] is False


# --- Acceptance criterion 1: the selector works with a keyboard alone ------


def test_the_selector_is_a_native_select_with_a_submit_button(client):
    page = _text(client.get("/"))

    assert re.search(r'<select[^>]*\sname="fips"', page)
    assert re.search(r'<button[^>]*type="submit"', page)


def test_the_selector_has_no_custom_dropdown_widget(client):
    """A native select is keyboard operable without any code of ours."""
    page = _text(client.get("/"))

    assert 'role="listbox"' not in page
    assert 'role="combobox"' not in page
    assert not re.search(r"\son[a-z]+\s*=", page), "an inline handler is present"


def test_the_select_has_an_associated_label(client):
    page = _text(client.get("/"))

    label = re.search(r'<label[^>]*\sfor="([^"]+)"', page)
    assert label, "the select has no label"
    assert f'id="{label.group(1)}"' in page


def test_submitting_the_form_reaches_the_profile_page(client):
    """The form is a plain GET, so it works with JavaScript disabled."""
    response = client.get(f"/?fips={COMPLETE}")

    assert response.status_code == 302
    assert response.headers["Location"].endswith(f"/county/{COMPLETE}/")

    followed = client.get(f"/?fips={COMPLETE}", follow_redirects=True)
    assert followed.status_code == 200
    assert "Fairfax County" in _text(followed)


def test_submitting_an_unknown_county_returns_404(client):
    assert client.get(f"/?fips={UNKNOWN}").status_code == 404


def test_the_selector_only_offers_counties_that_hold_data(client):
    page = _text(client.get("/"))

    assert f'value="{COMPLETE}"' in page
    assert f'value="{NO_QCEW}"' in page
    assert f'value="{NO_DATA_AT_ALL}"' not in page, (
        "a county with no data would lead to an empty page"
    )


# --- Acceptance criterion 2: a county with complete data -------------------


def test_the_profile_page_shows_all_four_sections(client):
    page = _text(client.get(f"/county/{COMPLETE}/"))

    for heading in (
        "Unemployment",
        "Labor force size",
        "Private sector industry employment and wages",
        "Population and income",
    ):
        assert heading in page, f"missing section: {heading}"


def test_the_industry_heading_names_the_private_sector(client):
    """The lead's decision of 16 August 2026. Without this the figure misleads."""
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert "Private sector industry employment and wages" in page
    assert "does not include government employment" in page


def test_axis_labels_name_the_measure_not_only_the_unit(client):
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert "Unemployment rate (percent of labor force)" in page
    assert "Average monthly employment (people)" in page
    assert "Average weekly wage (US dollars)" in page
    assert ">Percent<" not in page, "a bare unit tells a reader nothing"


def test_every_section_shows_a_vintage_date(client):
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert page.count(f"last update on {VINTAGE.strftime('%d %B %Y')}") >= 4


def test_a_null_margin_of_error_reads_as_not_applicable(client):
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert "Not applicable" in page
    assert "-555555555" not in page


def test_the_page_has_exactly_one_h1_and_skips_no_heading_level(client):
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert len(re.findall(r"<h1[\s>]", page)) == 1
    levels = [int(m) for m in re.findall(r"<h([1-6])[\s>]", page)]
    assert levels[0] == 1
    for previous, current in zip(levels, levels[1:]):
        assert current <= previous + 1, f"jumped from h{previous} to h{current}"


# --- Acceptance criterion 3: a county with missing QCEW data ---------------


def test_the_profile_page_renders_without_industry_data(client):
    response = client.get(f"/county/{NO_QCEW}/")

    assert response.status_code == 200
    page = _text(response)
    assert "Arlington County" in page
    assert "There is no industry data for this county." in page


def test_a_section_with_no_data_shows_no_chart(client):
    """An empty chart reads as zero when the truth is unknown."""
    page = _text(client.get(f"/county/{NO_QCEW}/"))

    industry = page[page.index("Private sector industry employment"):]
    industry = industry[: industry.index("Population and income")]
    assert 'role="img"' not in industry
    assert "There is no industry data" in industry


def test_the_other_sections_still_render_when_one_is_empty(client):
    page = _text(client.get(f"/county/{NO_QCEW}/"))

    assert page.count('role="img"') >= 2, "unemployment and labor force should still chart"
    assert "Total population" in page


# --- Acceptance criterion 4: a helpful 404 ---------------------------------


def test_the_404_page_is_helpful_not_bare(client):
    response = client.get(f"/county/{UNKNOWN}/")
    page = _text(response)

    assert response.status_code == 404
    assert "We cannot find this page" in page
    assert 'href="/"' in page, "the 404 page should offer a way forward"
    assert "51059" in page, "the 404 page should show what a valid code looks like"


# --- Acceptance criterion 5: no route calls a federal API ------------------


def test_no_route_makes_a_network_call(client, monkeypatch):
    """Section 4.1: the presentation layer never calls a federal API.

    Any outbound HTTP during a request fails the test, rather than being
    checked by reading the code.
    """
    import httpx

    def forbidden(*args, **kwargs):
        raise AssertionError("a route made an outbound HTTP request")

    monkeypatch.setattr(httpx.Client, "send", forbidden)
    monkeypatch.setattr(httpx.Client, "request", forbidden)

    for path in ("/", f"/county/{COMPLETE}/", f"/county/{NO_QCEW}/", "/health",
                 f"/county/{UNKNOWN}/"):
        client.get(path)


def test_the_routes_module_does_not_import_an_http_client():
    import ast
    from pathlib import Path

    source = Path(__file__).resolve().parents[2] / "app" / "routes.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))

    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])

    assert "httpx" not in imported
    assert "ingest" not in imported, "the presentation layer reached into ingestion"


# --- Staleness (Spec section 10.1) -----------------------------------------


def test_stale_data_is_flagged_on_the_page(client, engine):
    with engine.begin() as conn:
        conn.execute(
            sa.update(refresh_log).values(finished_at=datetime(2020, 1, 1, 0, 0))
        )

    page = _text(client.get(f"/county/{COMPLETE}/"))
    assert "This data is possibly not current" in page


def test_stale_data_is_flagged_in_health(client, engine):
    with engine.begin() as conn:
        conn.execute(
            sa.update(refresh_log).values(finished_at=datetime(2020, 1, 1, 0, 0))
        )

    body = client.get("/health").get_json()
    assert all(source["stale"] is True for source in body["sources"].values())


def test_health_reports_a_source_that_never_ran(client, engine):
    with engine.begin() as conn:
        conn.execute(sa.delete(refresh_log).where(refresh_log.c.source == "acs"))

    body = client.get("/health").get_json()
    assert body["sources"]["acs"]["last_successful_refresh"] is None
    assert body["sources"]["acs"]["stale"] is True


# --- Data table disclosure on the profile page -----------------------------


def test_chart_tables_are_collapsed_and_the_acs_table_is_not(client):
    """A table that accompanies a chart collapses. A table that is the
    presentation stays inline.

    The three charted sections each get a disclosure. The ACS table has no
    chart beside it: it is the section's primary presentation, so collapsing
    it would hide the content rather than a duplicate of it.
    """
    page = _text(client.get(f"/county/{COMPLETE}/"))

    charts = page.count('<svg xmlns="http://www.w3.org/2000/svg" role="img"')
    assert page.count("<details") == charts == 3, "one disclosure per chart"
    assert " open" not in page[page.index("<details") : page.index("<summary>")]

    population = page[page.index("Population and income"):]
    assert "<table" in population
    assert "<details" not in population, "the ACS table should stay inline"


def test_the_data_is_reachable_without_javascript(client):
    """Every value is in the HTML, whether or not the disclosure is expanded."""
    page = _text(client.get(f"/county/{COMPLETE}/"))

    assert "<script" not in page.split("</main>")[0], "no script inside main"
    for value in ("3.5", "620,000.0"):
        assert value in page, f"{value} is not present in the served HTML"
