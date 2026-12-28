"""WP-5 contract and unit tests.

Interface under test (frozen — Spec section 7):
    ingest.acs.run(state_fips_list, year) -> int

The acceptance criterion is the amended one approved on 16 August 2026: every
stored estimate has a matching margin of error value, or NULL where the Census
API returns a jam value. No jam value is ever stored as a number.

No test makes a network call. The response comes from the WP-1 fixture
captured from the live API (Spec section 12.1).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa

from app.db import acs_measure, county, metadata, refresh_log
from ingest import acs
from ingest.acs import (
    JAM_VALUES,
    VARIABLES,
    AcsIngestError,
    margin_variable,
    parse_response,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "census_acs_response.json"
VINTAGE = date(2026, 8, 16)
YEAR = 2024


@pytest.fixture
def payload() -> list[list]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def engine(payload):
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    header, *records = payload
    position = {n: i for i, n in enumerate(header)}
    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {
                    "fips": f"{r[position['state']]}{r[position['county']]}",
                    "name": r[position["NAME"]].split(",")[0],
                    "state_fips": r[position["state"]],
                    "state_name": "Virginia",
                }
                for r in records
            ],
        )
    yield engine
    engine.dispose()


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def ok_client(payload):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=payload, headers={"content-type": "application/json"}
        )

    with _client(handler) as client:
        yield client


def _rows(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(sa.select(acs_measure)).mappings()]


def _log(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(sa.select(refresh_log)).mappings()]


# --- Variable pairing ------------------------------------------------------


@pytest.mark.parametrize("estimate", sorted(VARIABLES))
def test_every_estimate_has_a_margin_variable(estimate):
    assert margin_variable(estimate) == estimate[:-1] + "M"


def test_margin_variable_rejects_a_non_estimate():
    with pytest.raises(ValueError):
        margin_variable("B19013_001M")


def test_the_fixture_carries_both_variables_for_each_measure(payload):
    header = payload[0]
    for estimate in VARIABLES:
        assert estimate in header
        assert margin_variable(estimate) in header


# --- Acceptance criterion 1: estimate paired with margin, or NULL ----------


def test_every_stored_estimate_has_a_margin_or_null(payload):
    rows, _ = parse_response(payload, YEAR, VINTAGE)

    assert rows
    for row in rows:
        assert row["value"] is not None
        assert row["margin_of_error"] is None or isinstance(
            row["margin_of_error"], float
        )


def test_no_jam_value_is_ever_stored_as_a_number(payload):
    rows, _ = parse_response(payload, YEAR, VINTAGE)

    jam_numbers = {float(v) for v in JAM_VALUES}
    for row in rows:
        assert row["value"] not in jam_numbers
        assert row["margin_of_error"] not in jam_numbers


def test_a_controlled_population_margin_becomes_null(payload):
    """B01003_001M is -555555555 for every county. It must store as NULL."""
    rows, rejections = parse_response(payload, YEAR, VINTAGE)

    population = [r for r in rows if r["variable_id"] == "B01003_001E"]
    assert population, "no population rows parsed"
    assert all(r["margin_of_error"] is None for r in population)
    assert all(r["value"] is not None for r in population)
    assert any("no margin of error" in r for r in rejections)


def test_a_real_margin_is_kept(payload):
    rows, _ = parse_response(payload, YEAR, VINTAGE)

    income = [r for r in rows if r["variable_id"] == "B19013_001E"]
    assert income
    assert all(r["margin_of_error"] is not None for r in income)
    assert all(r["margin_of_error"] > 0 for r in income)


def test_a_jam_estimate_rejects_the_measure(payload):
    """A margin may be absent. An estimate that does not exist cannot be shown."""
    header, *records = payload
    position = {n: i for i, n in enumerate(header)}
    records[0][position["B19013_001E"]] = "-666666666"

    rows, rejections = parse_response([header, *records], YEAR, VINTAGE)

    fips = f"{records[0][position['state']]}{records[0][position['county']]}"
    stored = [
        r for r in rows if r["fips"] == fips and r["variable_id"] == "B19013_001E"
    ]
    assert stored == [], "a jam estimate was stored"
    assert any("estimate unavailable" in r for r in rejections)
    # The other measures for that county survive.
    assert [r for r in rows if r["fips"] == fips]


def test_a_non_numeric_estimate_is_rejected(payload):
    header, *records = payload
    position = {n: i for i, n in enumerate(header)}
    records[0][position["B23025_005E"]] = "n/a"

    rows, rejections = parse_response([header, *records], YEAR, VINTAGE)

    assert any("not numeric" in r for r in rejections)
    fips = f"{records[0][position['state']]}{records[0][position['county']]}"
    assert not [
        r for r in rows if r["fips"] == fips and r["variable_id"] == "B23025_005E"
    ]


# --- Acceptance criterion 2: the label is in the database ------------------


def test_the_label_is_stored_in_the_database(engine, ok_client):
    acs.run(["51"], YEAR, engine=engine, client=ok_client)

    labels = {r["variable_id"]: r["label"] for r in _rows(engine)}
    assert labels == VARIABLES, "labels are missing or wrong in the database"
    for label in labels.values():
        assert label and not label.startswith("B"), "the label is a code, not plain language"


# --- Response handling -----------------------------------------------------


def test_an_empty_response_does_not_crash():
    rows, rejections = parse_response([], YEAR, VINTAGE)
    assert rows == [] and rejections

    rows, rejections = parse_response([["NAME", "state", "county"]], YEAR, VINTAGE)
    assert rows == [] and rejections


def test_a_response_without_a_county_column_is_rejected():
    rows, rejections = parse_response(
        [["NAME", "state"], ["Virginia", "51"]], YEAR, VINTAGE
    )

    assert rows == []
    assert any("county" in r for r in rejections)


def test_an_html_missing_key_page_is_detected(engine):
    """The Census API answers 200 with HTML when the key is absent."""

    def html(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, text="<html><title>Missing Key</title></html>",
            headers={"content-type": "text/html"},
        )

    with _client(html) as client:
        with pytest.raises(AcsIngestError, match="not JSON"):
            acs.run(["51"], YEAR, engine=engine, client=client)

    entry = _log(engine)[-1]
    assert entry["status"] == "failed"
    assert "QDT_CENSUS_API_KEY" in entry["message"]


# --- run(): writes, idempotence, failures ----------------------------------


def test_run_writes_rows_and_one_log_entry(engine, ok_client, payload):
    written = acs.run(["51"], YEAR, engine=engine, client=ok_client)

    counties = len(payload) - 1
    assert written == counties * len(VARIABLES)
    entries = _log(engine)
    assert len(entries) == 1
    assert entries[0]["source"] == "acs"
    assert entries[0]["status"] == "success"
    assert entries[0]["rows_written"] == written


def test_a_second_run_changes_no_row_count(engine, ok_client):
    acs.run(["51"], YEAR, engine=engine, client=ok_client)
    first = len(_rows(engine))

    acs.run(["51"], YEAR, engine=engine, client=ok_client)

    assert len(_rows(engine)) == first


def test_one_state_failing_is_partial_not_total(engine, payload):
    def flaky(request: httpx.Request) -> httpx.Response:
        # httpx percent-encodes the colon: in=state%3A24
        if "state%3A24" in str(request.url):
            return httpx.Response(404, text="no such state")
        return httpx.Response(
            200, json=payload, headers={"content-type": "application/json"}
        )

    with _client(flaky) as client:
        written = acs.run(["51", "24"], YEAR, engine=engine, client=client)

    assert written > 0
    entry = _log(engine)[-1]
    assert entry["status"] == "partial"
    assert "24" in entry["message"]


def test_a_failure_leaves_previous_data_in_place(engine, ok_client, payload):
    acs.run(["51"], YEAR, engine=engine, client=ok_client)
    before = len(_rows(engine))

    def failing(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("simulated timeout")

    with _client(failing) as broken:
        with pytest.raises(AcsIngestError):
            acs.run(["51"], YEAR, engine=engine, client=broken)

    assert len(_rows(engine)) == before
    assert _log(engine)[-1]["status"] == "failed"


def test_one_call_per_state_not_per_county(payload):
    """Spec section 5.4: request all counties in one state per call."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(
            200, json=payload, headers={"content-type": "application/json"}
        )

    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with _client(handler) as client:
        acs.run(["51", "24", "11"], YEAR, engine=engine, client=client)
    engine.dispose()

    assert len(calls) == 3, "expected one request per state"
    assert all("for=county%3A%2A" in c for c in calls), calls[0]
    assert {"11", "24", "51"} == {c.split("in=state%3A")[1].split("&")[0] for c in calls}
