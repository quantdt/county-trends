"""Tests for the demo ingestion scope.

`target_counties()` gives the three ingestion work packages one shared
definition of what is in scope, without changing any frozen signature. The
scope decision lives in the caller; run(fips_list, ...) is untouched.

No test makes a network call.
"""

from __future__ import annotations

import pytest
import sqlalchemy as sa

from app.db import county, metadata
from ingest.common import target_counties

COUNTIES = [
    ("51059", "51", "Virginia"),
    ("51013", "51", "Virginia"),
    ("24031", "24", "Maryland"),
    ("11001", "11", "District of Columbia"),
    ("06037", "06", "California"),
    ("48201", "48", "Texas"),
]


@pytest.fixture
def engine():
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {
                    "fips": fips,
                    "name": f"County {fips}",
                    "state_fips": state_fips,
                    "state_name": state_name,
                }
                for fips, state_fips, state_name in COUNTIES
            ],
        )
    yield engine
    engine.dispose()


@pytest.fixture
def env(monkeypatch):
    for name, value in {
        "QDT_BLS_API_KEY": "0" * 32,
        "QDT_CENSUS_API_KEY": "0" * 40,
        "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/test_db",
        "FLASK_ENV": "development",
    }.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_scope_limits_to_the_named_states(env, engine):
    env.setenv("QDT_INGEST_STATES", "51,24,11")

    assert target_counties(engine) == ["11001", "24031", "51013", "51059"]


def test_scope_of_one_state(env, engine):
    env.setenv("QDT_INGEST_STATES", "51")

    assert target_counties(engine) == ["51013", "51059"]


def test_empty_scope_returns_every_county(env, engine):
    env.setenv("QDT_INGEST_STATES", "")

    assert len(target_counties(engine)) == len(COUNTIES)


def test_an_unseeded_state_yields_nothing(env, engine):
    """A scope naming a state with no seeded counties returns an empty list."""
    env.setenv("QDT_INGEST_STATES", "02")

    assert target_counties(engine) == []


def test_results_are_ordered(env, engine):
    env.setenv("QDT_INGEST_STATES", "51,24,11")

    fips = target_counties(engine)
    assert fips == sorted(fips)
