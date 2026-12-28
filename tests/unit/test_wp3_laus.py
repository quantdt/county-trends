"""WP-3 contract and unit tests.

Interface under test (frozen — Spec section 7):
    ingest.laus.run(fips_list, start_year, end_year) -> int

No test makes a network call. Requests are served by httpx.MockTransport, and
the response shape comes from the WP-1 fixture captured from the live API
(Spec section 12.1).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa

from app.db import county, laus_observation, metadata, refresh_log
from ingest import laus
from ingest.laus import (
    MEASURE_CODES,
    SERIES_LENGTH,
    LausIngestError,
    build_series_id,
    parse_response,
    parse_series_id,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "bls_laus_response.json"
VINTAGE = date(2026, 8, 16)

# 4 measures per county, 50 series per query. Ten counties fit one batch;
# twenty need two, which is what exercises batching and the query budget.
TWENTY_COUNTIES = [f"51{n:03d}" for n in range(1, 21)]
TEN_COUNTIES = TWENTY_COUNTIES[:10]
MONTHS_PER_SERIES = 12


@pytest.fixture
def engine():
    """SQLite database with the counties seeded, so the foreign key resolves."""
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {
                    "fips": fips,
                    "name": f"County {fips}",
                    "state_fips": fips[:2],
                    "state_name": "Virginia",
                }
                for fips in TWENTY_COUNTIES
            ],
        )
    yield engine
    engine.dispose()


def _series_payload(series_id: str, months: int = MONTHS_PER_SERIES) -> dict:
    """One series worth of data, shaped like the live API response."""
    return {
        "seriesID": series_id,
        "data": [
            {
                "year": "2026",
                "period": f"M{month:02d}",
                "periodName": "Month",
                "value": f"{3 + month / 10:.1f}",
                "footnotes": [{}],
            }
            for month in range(1, months + 1)
        ],
    }


def _ok_response(series_ids: list[str]) -> dict:
    return {
        "status": "REQUEST_SUCCEEDED",
        "responseTime": 100,
        "message": [],
        "Results": {"series": [_series_payload(s) for s in series_ids]},
    }


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def calls():
    return []


@pytest.fixture
def ok_client(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body["seriesid"])
        return httpx.Response(200, json=_ok_response(body["seriesid"]))

    with _client(handler) as client:
        yield client


def _count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(
            sa.select(sa.func.count()).select_from(laus_observation)
        ).scalar_one()


def _log(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(sa.select(refresh_log)).mappings()]


# --- Series identifier (Spec section 5.2) ----------------------------------


def test_series_identifier_is_twenty_characters():
    """Section 5.2's table implies 19. Only the 20-character form exists."""
    series_id = build_series_id("51059", "03")

    assert series_id == "LAUCN510590000000003"
    assert len(series_id) == SERIES_LENGTH == 20


@pytest.mark.parametrize("measure_code", sorted(MEASURE_CODES))
def test_series_identifier_round_trips(measure_code):
    series_id = build_series_id("51059", measure_code)

    assert parse_series_id(series_id) == ("51059", measure_code)


def test_series_identifier_rejects_a_bad_fips():
    with pytest.raises(ValueError):
        build_series_id("510", "03")
    with pytest.raises(ValueError):
        build_series_id("abcde", "03")


def test_series_identifier_rejects_an_unknown_measure():
    with pytest.raises(ValueError):
        build_series_id("51059", "99")


# --- Response parsing, driven by the captured fixture ----------------------


def test_the_captured_fixture_parses():
    """Acceptance: unit tests use the fixture file."""
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))

    rows = parse_response(payload, VINTAGE)

    assert rows
    assert {row["fips"] for row in rows} == {"51059"}
    assert {row["measure_code"] for row in rows} <= set(MEASURE_CODES)
    for row in rows:
        assert 1 <= row["period_month"] <= 12
        assert row["vintage_date"] == VINTAGE


def test_annual_average_is_skipped():
    """M13 is the annual average, not a month."""
    payload = _ok_response(["LAUCN510590000000003"])
    payload["Results"]["series"][0]["data"].append(
        {"year": "2025", "period": "M13", "periodName": "Annual", "value": "3.5"}
    )

    rows = parse_response(payload, VINTAGE)

    assert all(row["period_month"] <= 12 for row in rows)
    assert len(rows) == MONTHS_PER_SERIES


def test_missing_values_are_skipped_not_stored_as_zero():
    payload = _ok_response(["LAUCN510590000000003"])
    payload["Results"]["series"][0]["data"][0]["value"] = "-"
    payload["Results"]["series"][0]["data"][1]["value"] = ""

    rows = parse_response(payload, VINTAGE)

    assert len(rows) == MONTHS_PER_SERIES - 2
    assert all(row["value"] is not None for row in rows)


def test_a_failed_status_raises():
    payload = {"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold"]}

    with pytest.raises(LausIngestError, match="daily threshold"):
        parse_response(payload, VINTAGE)


# --- Acceptance criterion 1: expected row count for ten counties -----------


def test_a_run_for_ten_counties_writes_the_expected_row_count(engine, ok_client):
    written = laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    expected = len(TEN_COUNTIES) * len(MEASURE_CODES) * MONTHS_PER_SERIES
    assert written == expected
    assert _count(engine) == expected


def test_a_run_writes_one_refresh_log_row(engine, ok_client):
    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    entries = _log(engine)
    assert len(entries) == 1
    assert entries[0]["source"] == "laus"
    assert entries[0]["status"] == "success"
    assert entries[0]["rows_written"] == _count(engine)
    assert entries[0]["finished_at"] is not None


# --- Acceptance criterion 2: a second run changes no row count -------------


def test_a_second_run_changes_no_row_count(engine, ok_client):
    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)
    after_first = _count(engine)

    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    assert _count(engine) == after_first
    assert len(_log(engine)) == 2, "each run still logs"


def test_a_second_run_updates_the_vintage_rather_than_duplicating(engine, ok_client):
    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    with engine.begin() as conn:
        conn.execute(
            sa.update(laus_observation).values(value=0, vintage_date=date(2000, 1, 1))
        )

    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    with engine.connect() as conn:
        stale = conn.execute(
            sa.select(sa.func.count())
            .select_from(laus_observation)
            .where(laus_observation.c.vintage_date == date(2000, 1, 1))
        ).scalar_one()
    assert stale == 0, "the upsert did not refresh existing rows"


# --- Acceptance criterion 3: a failure leaves previous data in place --------


def test_an_api_failure_leaves_the_previous_data_in_place(engine, ok_client):
    laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=ok_client)
    before = _count(engine)

    def failing(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout")

    with _client(failing) as broken:
        with pytest.raises(LausIngestError):
            laus.run(TEN_COUNTIES, 2026, 2026, engine=engine, client=broken)

    assert _count(engine) == before, "existing observations were lost"
    entries = _log(engine)
    assert entries[-1]["status"] == "failed"
    assert "ConnectTimeout" in entries[-1]["message"]


def test_a_partial_failure_keeps_what_succeeded(engine):
    """One batch fails, the rest are kept, and the run is logged as partial."""
    seen = {"n": 0}

    def flaky(request: httpx.Request) -> httpx.Response:
        seen["n"] += 1
        if seen["n"] == 1:
            raise httpx.ConnectTimeout("first batch fails")
        body = json.loads(request.content)
        return httpx.Response(200, json=_ok_response(body["seriesid"]))

    with _client(flaky) as client:
        written = laus.run(TWENTY_COUNTIES, 2026, 2026, engine=engine, client=client)

    assert written > 0
    assert _count(engine) == written
    assert _log(engine)[-1]["status"] == "partial"


def test_an_http_error_status_is_recorded_not_raised_past_the_log(engine):
    def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="upstream is down")

    with _client(server_error) as client:
        with pytest.raises(LausIngestError):
            laus.run(["51001"], 2026, 2026, engine=engine, client=client)

    assert _log(engine)[-1]["status"] == "failed"


# --- Batching and the daily query limit (Spec section 5.1) -----------------


def test_requests_are_batched_at_fifty_series(engine, ok_client, calls):
    # 20 counties x 4 measures = 80 series -> 50 + 30
    laus.run(TWENTY_COUNTIES, 2026, 2026, engine=engine, client=ok_client)

    assert [len(batch) for batch in calls] == [50, 30]
    assert all(len(batch) <= 50 for batch in calls)


def test_the_daily_query_limit_stops_the_run_and_logs_it(engine, ok_client, calls):
    laus.run(
        TWENTY_COUNTIES, 2026, 2026, engine=engine, client=ok_client, query_budget=1
    )

    assert len(calls) == 1, "the budget was exceeded"
    entry = _log(engine)[-1]
    assert entry["status"] == "partial"
    assert "daily limit" in entry["message"]


def test_a_query_wider_than_twenty_years_is_refused(engine, ok_client):
    with pytest.raises(ValueError, match="20 years"):
        laus.run(TEN_COUNTIES, 2000, 2026, engine=engine, client=ok_client)
