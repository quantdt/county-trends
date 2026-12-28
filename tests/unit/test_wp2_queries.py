"""WP-2 contract and unit tests.

Covers the five interfaces frozen in section 7:
    get_county, get_laus_series, get_qcew_top_industries,
    get_acs_measures, get_last_refresh

These tests run against SQLite, not PostgreSQL. That is deliberate: it proves
the WP-2 acceptance criterion that the query layer holds no PostgreSQL-specific
SQL and the same code runs against another engine.

No test makes a network call (Spec section 12.1).
"""

from __future__ import annotations

from datetime import date, datetime

import pytest
import sqlalchemy as sa

from app.db import (
    acs_measure,
    county,
    laus_observation,
    metadata,
    qcew_industry,
    refresh_log,
)
from app.queries import (
    get_acs_measures,
    get_county,
    get_last_refresh,
    get_laus_series,
    get_qcew_top_industries,
    list_counties,
)

VINTAGE = date(2026, 8, 16)


@pytest.fixture
def engine():
    """A SQLite database built from the same metadata as PostgreSQL."""
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)

    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {
                    "fips": "51059",
                    "name": "Fairfax County",
                    "state_fips": "51",
                    "state_name": "Virginia",
                },
                {
                    "fips": "51013",
                    "name": "Arlington County",
                    "state_fips": "51",
                    "state_name": "Virginia",
                },
            ],
        )
        conn.execute(
            sa.insert(laus_observation),
            [
                {
                    "fips": "51059",
                    "period_year": 2026,
                    "period_month": month,
                    "measure_code": "03",
                    "value": 3.0 + month / 10,
                    "vintage_date": VINTAGE,
                }
                for month in range(1, 7)
            ],
        )
        conn.execute(
            sa.insert(qcew_industry),
            [
                {
                    "fips": "51059",
                    "year": 2025,
                    "quarter": 4,
                    "naics_code": "10",
                    "industry_title": "Total, all industries",
                    "establishments": 40000,
                    "avg_employment": 600000,
                    "avg_weekly_wage": 1800,
                    "vintage_date": VINTAGE,
                },
                {
                    "fips": "51059",
                    "year": 2025,
                    "quarter": 4,
                    "naics_code": "54",
                    "industry_title": "Professional and technical services",
                    "establishments": 9000,
                    "avg_employment": 120000,
                    "avg_weekly_wage": 2500,
                    "vintage_date": VINTAGE,
                },
                # An older quarter that must not appear in the newest-quarter result.
                {
                    "fips": "51059",
                    "year": 2025,
                    "quarter": 1,
                    "naics_code": "10",
                    "industry_title": "Total, all industries",
                    "establishments": 39000,
                    "avg_employment": 590000,
                    "avg_weekly_wage": 1750,
                    "vintage_date": VINTAGE,
                },
            ],
        )
        conn.execute(
            sa.insert(acs_measure),
            [
                {
                    "fips": "51059",
                    "year": 2024,
                    "variable_id": "B01003_001E",
                    "label": "Total population",
                    "value": 1147837,
                    # No margin of error exists for a controlled estimate.
                    "margin_of_error": None,
                    "vintage_date": VINTAGE,
                },
                {
                    "fips": "51059",
                    "year": 2024,
                    "variable_id": "B19013_001E",
                    "label": "Median household income",
                    "value": 153637,
                    "margin_of_error": 1635,
                    "vintage_date": VINTAGE,
                },
            ],
        )
        conn.execute(
            sa.insert(refresh_log),
            [
                {
                    "source": "laus",
                    "started_at": datetime(2026, 8, 15, 9, 0),
                    "finished_at": datetime(2026, 8, 15, 9, 5),
                    "status": "success",
                    "rows_written": 120,
                    "message": None,
                },
                {
                    "source": "laus",
                    "started_at": datetime(2026, 8, 16, 9, 0),
                    "finished_at": datetime(2026, 8, 16, 9, 1),
                    "status": "failed",
                    "rows_written": 0,
                    "message": "timeout",
                },
                {
                    "source": "qcew",
                    "started_at": datetime(2026, 8, 10, 9, 0),
                    "finished_at": datetime(2026, 8, 10, 9, 2),
                    "status": "success",
                    "rows_written": 51,
                    "message": None,
                },
            ],
        )
    yield engine
    engine.dispose()


# --- Contract: get_county --------------------------------------------------


def test_get_county_returns_a_dict(engine):
    row = get_county("51059", engine=engine)

    assert isinstance(row, dict)
    assert set(row) == {"fips", "name", "state_fips", "state_name"}


def test_get_county_returns_none_for_an_unknown_fips(engine):
    assert get_county("99999", engine=engine) is None


# --- Contract: get_laus_series ---------------------------------------------


def test_get_laus_series_returns_year_month_value(engine):
    rows = get_laus_series("51059", "03", 12, engine=engine)

    assert isinstance(rows, list)
    assert rows
    for row in rows:
        assert set(row) == {"year", "month", "value"}
        assert isinstance(row["year"], int)
        assert isinstance(row["month"], int)
        assert isinstance(row["value"], float)


def test_get_laus_series_is_ordered_oldest_first(engine):
    rows = get_laus_series("51059", "03", 12, engine=engine)

    months = [(r["year"], r["month"]) for r in rows]
    assert months == sorted(months)


def test_get_laus_series_honours_the_month_limit(engine):
    assert len(get_laus_series("51059", "03", 3, engine=engine)) == 3


def test_get_laus_series_returns_the_most_recent_months(engine):
    rows = get_laus_series("51059", "03", 2, engine=engine)

    assert [r["month"] for r in rows] == [5, 6]


def test_get_laus_series_returns_empty_list_when_no_data(engine):
    assert get_laus_series("51013", "03", 12, engine=engine) == []
    assert get_laus_series("99999", "03", 12, engine=engine) == []
    assert get_laus_series("51059", "99", 12, engine=engine) == []


# --- Contract: get_qcew_top_industries -------------------------------------


def test_get_qcew_top_industries_returns_dicts(engine):
    rows = get_qcew_top_industries("51059", 5, engine=engine)

    assert isinstance(rows, list)
    assert rows
    for row in rows:
        assert set(row) == {
            "naics_code",
            "industry_title",
            "establishments",
            "avg_employment",
            "avg_weekly_wage",
            "year",
            "quarter",
            "vintage_date",
        }


def test_get_qcew_top_industries_uses_only_the_newest_quarter(engine):
    rows = get_qcew_top_industries("51059", 10, engine=engine)

    assert {(r["year"], r["quarter"]) for r in rows} == {(2025, 4)}


def test_get_qcew_top_industries_is_ordered_by_employment(engine):
    rows = get_qcew_top_industries("51059", 10, engine=engine)

    employment = [r["avg_employment"] for r in rows]
    assert employment == sorted(employment, reverse=True)


def test_get_qcew_top_industries_returns_empty_list_when_no_data(engine):
    assert get_qcew_top_industries("51013", 5, engine=engine) == []
    assert get_qcew_top_industries("99999", 5, engine=engine) == []


# --- Contract: get_acs_measures --------------------------------------------


def test_get_acs_measures_returns_dicts(engine):
    rows = get_acs_measures("51059", engine=engine)

    assert isinstance(rows, list)
    assert rows
    for row in rows:
        assert set(row) == {
            "variable_id",
            "label",
            "value",
            "margin_of_error",
            "year",
            "vintage_date",
        }


def test_get_acs_measures_preserves_a_null_margin_of_error(engine):
    rows = {r["variable_id"]: r for r in get_acs_measures("51059", engine=engine)}

    assert rows["B01003_001E"]["margin_of_error"] is None
    assert rows["B19013_001E"]["margin_of_error"] == pytest.approx(1635)


def test_get_acs_measures_returns_empty_list_when_no_data(engine):
    assert get_acs_measures("51013", engine=engine) == []
    assert get_acs_measures("99999", engine=engine) == []


# --- Contract: get_last_refresh --------------------------------------------


def test_get_last_refresh_returns_a_date(engine):
    assert get_last_refresh("laus", engine=engine) == date(2026, 8, 15)


def test_get_last_refresh_ignores_failed_runs(engine):
    """The newest laus run failed. The last *successful* one is the answer."""
    assert get_last_refresh("laus", engine=engine) == date(2026, 8, 15)


def test_get_last_refresh_returns_none_when_never_run(engine):
    assert get_last_refresh("acs", engine=engine) is None


# --- Supporting query ------------------------------------------------------


def test_list_counties_is_ordered_and_shaped(engine):
    rows = list_counties(engine=engine)

    assert [r["name"] for r in rows] == ["Arlington County", "Fairfax County"]
    assert set(rows[0]) == {"fips", "name", "state_fips", "state_name"}


def test_list_counties_returns_empty_list_on_an_empty_database():
    empty = sa.create_engine("sqlite://")
    metadata.create_all(empty)

    assert list_counties(engine=empty) == []
    empty.dispose()


# --- Acceptance: no function raises on missing data -------------------------


def test_no_query_raises_on_a_completely_empty_database():
    empty = sa.create_engine("sqlite://")
    metadata.create_all(empty)

    assert get_county("51059", engine=empty) is None
    assert get_laus_series("51059", "03", 12, engine=empty) == []
    assert get_qcew_top_industries("51059", 5, engine=empty) == []
    assert get_acs_measures("51059", engine=empty) == []
    assert get_last_refresh("laus", engine=empty) is None

    empty.dispose()
