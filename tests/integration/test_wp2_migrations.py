"""WP-2 migration integration test.

Acceptance criterion: the migrations run forward and backward without error.

Runs against a scratch PostgreSQL database created and dropped by the test, so
it never touches the development database. Skips when PostgreSQL is not
reachable, so the suite still passes on a machine with no server.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[2]
SCRATCH_DB = "county_trends_migration_test"

EXPECTED_TABLES = {
    "county",
    "laus_observation",
    "qcew_industry",
    "acs_measure",
    "refresh_log",
}


def _base_url():
    url = os.environ.get("POSTGRES_DATABASE_URL")
    if not url:
        pytest.skip("POSTGRES_DATABASE_URL is not set")
    return make_url(url)


@pytest.fixture
def scratch_url():
    """Create an empty scratch database, yield its URL, then drop it."""
    base = _base_url()
    admin = base.set(database="postgres")

    try:
        engine = sa.create_engine(admin, isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}"'))
            conn.execute(sa.text(f'CREATE DATABASE "{SCRATCH_DB}"'))
        engine.dispose()
    except Exception as exc:  # noqa: BLE001 - any connection problem means skip
        pytest.skip(f"PostgreSQL not reachable: {type(exc).__name__}")

    yield base.set(database=SCRATCH_DB)

    engine = sa.create_engine(admin, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{SCRATCH_DB}"'))
    engine.dispose()


def _alembic(scratch_url, *args):
    url = scratch_url.render_as_string(hide_password=False)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "-x", f"url={url}", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, (
        f"alembic {' '.join(args)} failed\n{result.stdout}\n{result.stderr}"
    )
    return result


def _tables(scratch_url) -> set[str]:
    engine = sa.create_engine(scratch_url)
    try:
        return set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_migrations_run_forward_and_backward(scratch_url):
    _alembic(scratch_url, "upgrade", "head")
    after_upgrade = _tables(scratch_url)
    assert EXPECTED_TABLES <= after_upgrade, f"missing tables: {EXPECTED_TABLES - after_upgrade}"

    _alembic(scratch_url, "downgrade", "base")
    after_downgrade = _tables(scratch_url)
    assert not (EXPECTED_TABLES & after_downgrade), (
        f"tables survived downgrade: {EXPECTED_TABLES & after_downgrade}"
    )

    # Forward again, to prove the cycle repeats.
    _alembic(scratch_url, "upgrade", "head")
    assert EXPECTED_TABLES <= _tables(scratch_url)


def test_refresh_log_id_is_generated_always_as_identity(scratch_url):
    """Spec: use GENERATED ALWAYS AS IDENTITY. Do not use SERIAL."""
    _alembic(scratch_url, "upgrade", "head")

    engine = sa.create_engine(scratch_url)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                sa.text(
                    "select is_identity, identity_generation, column_default "
                    "from information_schema.columns "
                    "where table_name = 'refresh_log' and column_name = 'id'"
                )
            ).mappings().one()
    finally:
        engine.dispose()

    assert row["is_identity"] == "YES"
    assert row["identity_generation"] == "ALWAYS"
    assert row["column_default"] is None, "a default suggests SERIAL, not IDENTITY"


def test_required_indexes_exist(scratch_url):
    _alembic(scratch_url, "upgrade", "head")

    engine = sa.create_engine(scratch_url)
    try:
        inspector = sa.inspect(engine)
        laus = {i["name"] for i in inspector.get_indexes("laus_observation")}
        qcew = {i["name"] for i in inspector.get_indexes("qcew_industry")}
    finally:
        engine.dispose()

    assert "ix_laus_observation_fips_period" in laus
    assert "ix_qcew_industry_fips_year_quarter" in qcew
