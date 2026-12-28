"""Snapshot round trip: export every table to CSV, import it into an empty
database, and get the same rows back.

Runs against scratch PostgreSQL databases that the test makes and drops, so it
never touches the development database. Skips when PostgreSQL is not
reachable, like the WP-2 migration test.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

from app.db import acs_measure, county, laus_observation, qcew_industry, refresh_log
from tools.snapshot import TABLES, export_tables, import_tables

ROOT = Path(__file__).resolve().parents[2]
SOURCE_DB = "county_trends_snapshot_source"
TARGET_DB = "county_trends_snapshot_target"


def _base_url():
    url = os.environ.get("POSTGRES_DATABASE_URL")
    if not url:
        pytest.skip("POSTGRES_DATABASE_URL is not set")
    return make_url(url)


@pytest.fixture
def databases():
    base = _base_url()
    admin = base.set(database="postgres")
    try:
        engine = sa.create_engine(admin, isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            for name in (SOURCE_DB, TARGET_DB):
                conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
                conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
        engine.dispose()
    except Exception as exc:  # noqa: BLE001 - any connection problem means skip
        pytest.skip(f"PostgreSQL not reachable: {type(exc).__name__}")

    urls = [base.set(database=name) for name in (SOURCE_DB, TARGET_DB)]
    for url in urls:
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "-x",
             f"url={url.render_as_string(hide_password=False)}", "upgrade", "head"],
            cwd=ROOT, capture_output=True, text=True,
        )
        assert result.returncode == 0, result.stderr
    engines = [sa.create_engine(url) for url in urls]
    yield engines

    for engine in engines:
        engine.dispose()
    engine = sa.create_engine(admin, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        for name in (SOURCE_DB, TARGET_DB):
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    engine.dispose()


def _rows(engine, table) -> list[tuple]:
    with engine.connect() as conn:
        columns = [c for c in table.c if c.name != "id"]
        return list(conn.execute(sa.select(*columns).order_by(*columns)))


def test_a_snapshot_round_trip_keeps_every_row(databases, tmp_path):
    source, target = databases
    today = date(2026, 12, 28)
    with source.begin() as conn:
        conn.execute(sa.insert(county), [{"fips": "51059", "name": "Fairfax County",
                                          "state_fips": "51", "state_name": "Virginia"}])
        conn.execute(sa.insert(laus_observation), [{"fips": "51059", "period_year": 2026,
                     "period_month": 10, "measure_code": "03", "value": 3.4, "vintage_date": today}])
        conn.execute(sa.insert(qcew_industry), [{"fips": "51059", "year": 2026, "quarter": 2,
                     "naics_code": "54", "industry_title": 'Text with "quotes", commas',
                     "establishments": 1, "avg_employment": 2, "avg_weekly_wage": 3.5,
                     "vintage_date": today}])
        conn.execute(sa.insert(acs_measure), [{"fips": "51059", "year": 2024,
                     "variable_id": "B01003_001E", "label": "Total population", "value": 1147837,
                     "margin_of_error": None, "vintage_date": today}])
        conn.execute(sa.insert(refresh_log), [
            {"source": "laus", "started_at": datetime(2026, 12, 1, 9), "finished_at": None,
             "status": "failed", "rows_written": 0, "message": "line one\nline two"},
            {"source": "laus", "started_at": datetime(2026, 12, 28, 9),
             "finished_at": datetime(2026, 12, 28, 9, 1), "status": "success",
             "rows_written": 1, "message": None},
        ])

    counts = export_tables(tmp_path / "snapshot", engine=source)
    assert counts == {"county": 1, "laus_observation": 1, "qcew_industry": 1,
                      "acs_measure": 1, "refresh_log": 2}
    import_tables(tmp_path / "snapshot", engine=target)

    for table in (county, laus_observation, qcew_industry, acs_measure, refresh_log):
        assert _rows(source, table) == _rows(target, table), table.name
    assert set(TABLES) == {"county", "laus_observation", "qcew_industry", "acs_measure", "refresh_log"}


def test_an_import_refuses_a_table_that_holds_rows(databases, tmp_path):
    source, target = databases
    with source.begin() as conn:
        conn.execute(sa.insert(county), [{"fips": "51059", "name": "Fairfax County",
                                          "state_fips": "51", "state_name": "Virginia"}])
    export_tables(tmp_path / "snapshot", engine=source)
    with pytest.raises(SystemExit, match="not empty"):
        import_tables(tmp_path / "snapshot", engine=source)
