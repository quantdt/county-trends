"""WP-1 contract and unit tests.

Covers the two interfaces frozen in section 7:
    ingest.common.get_config()
    ingest.common.http_client()

No test in this file makes a network call (Spec section 12.1), and no test
needs a real API key. The suite runs on a fresh clone with no .env file, which
is what the WP-1 acceptance criteria require.
"""

from __future__ import annotations

import csv
import json

from pathlib import Path

import httpx
import pytest

from ingest.common import (
    HTTP_RETRIES,
    HTTP_TIMEOUT_SECONDS,
    REQUIRED_VARS,
    Config,
    ConfigError,
    get_config,
    http_client,
    parse_ingest_states,
)

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "fixtures"

FAKE_ENV = {
    "QDT_BLS_API_KEY": "0" * 32,
    "QDT_CENSUS_API_KEY": "0" * 40,
    "POSTGRES_DATABASE_URL": "postgresql+psycopg://u:p@localhost:5432/test_db",
    "FLASK_ENV": "development",
    "CACHE_MAX_AGE_HOURS": "720",
    "QDT_INGEST_STATES": "",
}


@pytest.fixture
def env(monkeypatch):
    """Known-good environment values, so no test depends on a real key."""
    for name, value in FAKE_ENV.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


# --- Contract: get_config() ------------------------------------------------


def test_get_config_returns_config_with_every_environment_value(env):
    config = get_config()

    assert isinstance(config, Config)
    assert isinstance(config.bls_api_key, str)
    assert isinstance(config.census_api_key, str)
    assert isinstance(config.postgres_database_url, str)
    assert isinstance(config.flask_env, str)
    assert isinstance(config.cache_max_age_hours, int)


@pytest.mark.parametrize("missing", REQUIRED_VARS)
def test_get_config_names_the_missing_variable(env, missing):
    """The failure message must name the variable, not just say 'bad config'."""
    env.delenv(missing, raising=False)

    with pytest.raises(ConfigError) as exc:
        get_config()

    assert missing in str(exc.value)


def test_get_config_rejects_a_non_numeric_cache_max_age(env):
    env.setenv("CACHE_MAX_AGE_HOURS", "soon")

    with pytest.raises(ConfigError) as exc:
        get_config()

    assert "CACHE_MAX_AGE_HOURS" in str(exc.value)


def test_cache_max_age_defaults_to_720_hours(env):
    env.delenv("CACHE_MAX_AGE_HOURS", raising=False)

    assert get_config().cache_max_age_hours == 720


# --- Contract: http_client() -----------------------------------------------


def test_http_client_returns_a_configured_client():
    with http_client() as client:
        assert isinstance(client, httpx.Client)
        assert client.timeout.connect == HTTP_TIMEOUT_SECONDS
        assert client.timeout.read == HTTP_TIMEOUT_SECONDS
        assert isinstance(client._transport, httpx.HTTPTransport)


def test_http_client_retries_are_configured():
    """Three retries with backoff, per WP-1."""
    assert HTTP_RETRIES == 3
    with http_client() as client:
        assert client._transport._pool._retries == HTTP_RETRIES


# --- WP-1 task 5: one fixture per source -----------------------------------


def test_every_source_has_a_fixture():
    for name in (
        "bls_laus_response.json",
        "bls_qcew_response.csv",
        "census_acs_response.json",
    ):
        assert (FIXTURES / name).is_file(), f"missing fixture {name}"


def test_laus_fixture_parses_and_holds_observations():
    body = json.loads((FIXTURES / "bls_laus_response.json").read_text(encoding="utf-8"))

    assert body["status"] == "REQUEST_SUCCEEDED"
    series = body["Results"]["series"]
    assert series and all("seriesID" in s for s in series)
    assert all(s["seriesID"].startswith("LAUCN") for s in series)


def test_qcew_fixture_parses_and_holds_the_expected_columns():
    with (FIXTURES / "bls_qcew_response.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))

    assert rows
    for column in (
        "area_fips",
        "industry_code",
        "qtrly_estabs",
        "month3_emplvl",
        "avg_wkly_wage",
        "year",
        "qtr",
    ):
        assert column in rows[0], f"missing QCEW column {column}"


def test_acs_fixture_parses_and_pairs_estimates_with_margins():
    body = json.loads((FIXTURES / "census_acs_response.json").read_text(encoding="utf-8"))

    header = body[0]
    assert body[1:], "fixture holds no county rows"
    for estimate in ("B01003_001E", "B19013_001E", "B23025_005E", "B15003_022E"):
        assert estimate in header
        assert estimate[:-1] + "M" in header, f"no margin of error for {estimate}"


def test_no_fixture_contains_a_real_api_key():
    """Fixtures are committed. A real key must never reach the repository.

    Reads the local .env directly rather than the process environment, so the
    check still runs when pytest is invoked with a scrubbed environment.
    Skips on a fresh clone, where no .env exists.
    """
    env_file = ROOT / ".env"
    if not env_file.is_file():
        pytest.skip("no .env on this machine")

    secrets = []
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        if name.strip().endswith("API_KEY") and len(value.strip()) >= 16:
            secrets.append(value.strip())

    if not secrets:
        pytest.skip("no API keys set in .env")

    for path in FIXTURES.iterdir():
        if path.name == ".gitkeep":
            continue
        text = path.read_text(encoding="utf-8")
        for secret in secrets:
            assert secret not in text, f"API key found in fixture {path.name}"


def test_fake_env_covers_every_required_variable():
    """Guard for the WP-1 'clone and run' acceptance criterion.

    If a new required variable is added to REQUIRED_VARS without adding it to
    FAKE_ENV, the contract tests would silently start depending on the
    developer's own environment. This fails instead.
    """
    assert set(FAKE_ENV) >= set(REQUIRED_VARS)


# --- Demo ingestion scope (QDT_INGEST_STATES) ------------------------------


def test_ingest_states_parses_a_comma_separated_list():
    assert parse_ingest_states("51,24,11") == ("11", "24", "51")


def test_ingest_states_pads_and_deduplicates():
    assert parse_ingest_states(" 1, 51 ,51") == ("01", "51")


def test_ingest_states_empty_means_every_state():
    assert parse_ingest_states("") == ()
    assert parse_ingest_states("  ,  ") == ()


@pytest.mark.parametrize("bad", ["51,abc", "511", "VA"])
def test_ingest_states_rejects_a_bad_code(bad):
    with pytest.raises(ConfigError, match="QDT_INGEST_STATES"):
        parse_ingest_states(bad)


def test_config_reads_the_ingest_scope(env):
    env.setenv("QDT_INGEST_STATES", "51,24,11")

    assert get_config().ingest_states == ("11", "24", "51")


def test_config_defaults_to_every_state(env):
    env.delenv("QDT_INGEST_STATES", raising=False)

    assert get_config().ingest_states == ()
