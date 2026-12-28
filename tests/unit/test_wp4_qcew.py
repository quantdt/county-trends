"""WP-4 contract and unit tests.

Interface under test (frozen — Spec section 7):
    ingest.qcew.run(fips_list, year, quarter) -> int

No test makes a network call. The county CSV comes from the WP-1 fixture
captured from the live service (Spec section 12.1).
"""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa

from app.db import county, metadata, qcew_industry, refresh_log
from ingest import qcew
from ingest.qcew import (
    PRIVATE_OWNERSHIP,
    SECTOR_AGGLVL,
    QcewIngestError,
    fetch_industry_titles,
    parse_csv,
)

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "bls_qcew_response.csv"
VINTAGE = date(2026, 8, 16)
FIPS = "51059"

TITLES_CSV = (
    "industry_code,industry_title\n"
    '23,NAICS 23 Construction\n'
    '54,"NAICS 54 Professional and technical services"\n'
)


@pytest.fixture
def fixture_text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


@pytest.fixture
def engine():
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            sa.insert(county),
            [
                {
                    "fips": f,
                    "name": f"County {f}",
                    "state_fips": f[:2],
                    "state_name": "Virginia",
                }
                for f in (FIPS, "51013")
            ],
        )
    yield engine
    engine.dispose()


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


@pytest.fixture
def ok_client(fixture_text):
    def handler(request: httpx.Request) -> httpx.Response:
        if "industry_titles" in str(request.url):
            return httpx.Response(200, text=TITLES_CSV)
        return httpx.Response(200, text=fixture_text)

    with _client(handler) as client:
        yield client


def _count(engine) -> int:
    with engine.connect() as conn:
        return conn.execute(
            sa.select(sa.func.count()).select_from(qcew_industry)
        ).scalar_one()


def _log(engine) -> list[dict]:
    with engine.connect() as conn:
        return [dict(r) for r in conn.execute(sa.select(refresh_log)).mappings()]


def _drop_column(text: str, column: str) -> str:
    reader = csv.DictReader(io.StringIO(text))
    fields = [f for f in reader.fieldnames if f != column]
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in reader:
        writer.writerow({f: row[f] for f in fields})
    return out.getvalue()


def _set_field(text: str, column: str, value: str, limit: int = 3) -> str:
    reader = csv.DictReader(io.StringIO(text))
    fields = list(reader.fieldnames)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    changed = 0
    for row in reader:
        if (
            changed < limit
            and row["agglvl_code"] == SECTOR_AGGLVL
            and row["own_code"] == PRIVATE_OWNERSHIP
        ):
            row[column] = value
            changed += 1
        writer.writerow(row)
    return out.getvalue()


# --- Row selection ---------------------------------------------------------


def test_only_the_naics_sector_level_is_kept(fixture_text):
    rows, _ = parse_csv(fixture_text, FIPS, 2025, 4, VINTAGE)

    assert rows
    codes = [r["naics_code"] for r in rows]
    assert len(codes) == len(set(codes)), "a NAICS code repeats, breaking the primary key"


def test_every_ownership_would_collide_but_private_does_not(fixture_text):
    """Level 74 repeats a NAICS code once per ownership. The parser takes one."""
    raw = list(csv.DictReader(io.StringIO(fixture_text)))
    all_owners = [r for r in raw if r["agglvl_code"] == SECTOR_AGGLVL]
    private = [r for r in all_owners if r["own_code"] == PRIVATE_OWNERSHIP]

    assert len({r["industry_code"] for r in all_owners}) < len(all_owners), (
        "the fixture should contain the collision this filter avoids"
    )
    assert len({r["industry_code"] for r in private}) == len(private)

    rows, _ = parse_csv(fixture_text, FIPS, 2025, 4, VINTAGE)
    assert len(rows) == len(private)


def test_rows_carry_the_contract_shape(fixture_text):
    rows, _ = parse_csv(fixture_text, FIPS, 2025, 4, VINTAGE)

    for row in rows:
        assert set(row) == {
            "fips",
            "year",
            "quarter",
            "naics_code",
            "industry_title",
            "establishments",
            "avg_employment",
            "avg_weekly_wage",
            "vintage_date",
        }
        assert row["fips"] == FIPS
        assert row["year"] == 2025
        assert row["quarter"] == 4
        assert row["vintage_date"] == VINTAGE


# --- Acceptance criterion 1: a missing column does not crash ---------------


def test_a_missing_wage_column_does_not_crash(fixture_text):
    text = _drop_column(fixture_text, "avg_wkly_wage")

    rows, rejections = parse_csv(text, FIPS, 2025, 4, VINTAGE)

    assert rows, "rows should still be parsed without the wage column"
    assert all(r["avg_weekly_wage"] is None for r in rows)
    assert any("avg_wkly_wage" in r for r in rejections)


def test_a_missing_required_column_rejects_the_file_without_crashing(fixture_text):
    text = _drop_column(fixture_text, "industry_code")

    rows, rejections = parse_csv(text, FIPS, 2025, 4, VINTAGE)

    assert rows == []
    assert any("missing required column" in r for r in rejections)
    assert any(FIPS in r for r in rejections)


def test_an_empty_csv_does_not_crash():
    rows, rejections = parse_csv("", FIPS, 2025, 4, VINTAGE)

    assert rows == []
    assert rejections and FIPS in rejections[0]


def test_a_header_only_csv_does_not_crash(fixture_text):
    header = fixture_text.splitlines()[0] + "\n"

    rows, rejections = parse_csv(header, FIPS, 2025, 4, VINTAGE)

    assert rows == []


# --- Acceptance criterion 2: rejections name the county and the reason -----


def test_a_non_numeric_wage_is_rejected_and_reported(fixture_text):
    text = _set_field(fixture_text, "avg_wkly_wage", "not a number", limit=2)

    rows, rejections = parse_csv(text, FIPS, 2025, 4, VINTAGE)

    reason = [r for r in rejections if "non-numeric" in r]
    assert reason, f"no rejection reported, got {rejections}"
    assert FIPS in reason[0]
    assert "avg_wkly_wage" in reason[0]
    assert "2 rows" in reason[0]
    assert len(rows) == len(parse_csv(fixture_text, FIPS, 2025, 4, VINTAGE)[0]) - 2


def test_a_suppressed_row_is_rejected_not_stored_as_zero(fixture_text):
    text = _set_field(fixture_text, "disclosure_code", "N", limit=3)

    rows, rejections = parse_csv(text, FIPS, 2025, 4, VINTAGE)

    reason = [r for r in rejections if "suppressed" in r]
    assert reason and FIPS in reason[0]
    assert "3 rows" in reason[0]
    assert all(r["avg_employment"] != 0 for r in rows)


def test_rejections_reach_the_refresh_log(engine, fixture_text):
    text = _set_field(fixture_text, "disclosure_code", "N", limit=2)

    def handler(request: httpx.Request) -> httpx.Response:
        if "industry_titles" in str(request.url):
            return httpx.Response(200, text=TITLES_CSV)
        return httpx.Response(200, text=text)

    with _client(handler) as client:
        qcew.run([FIPS], 2025, 4, engine=engine, client=client)

    message = _log(engine)[-1]["message"]
    assert message and FIPS in message and "suppressed" in message


# --- Industry titles -------------------------------------------------------


def test_titles_have_the_naics_prefix_removed():
    with _client(lambda r: httpx.Response(200, text=TITLES_CSV)) as client:
        titles = fetch_industry_titles(client)

    assert titles["23"] == "Construction"
    assert titles["54"] == "Professional and technical services"


def test_titles_are_applied_to_rows(engine, ok_client):
    qcew.run([FIPS], 2025, 4, engine=engine, client=ok_client)

    with engine.connect() as conn:
        titles = dict(
            conn.execute(
                sa.select(qcew_industry.c.naics_code, qcew_industry.c.industry_title)
            ).all()
        )
    assert titles.get("23") == "Construction"


def test_a_title_failure_does_not_stop_the_run(engine, fixture_text):
    def handler(request: httpx.Request) -> httpx.Response:
        if "industry_titles" in str(request.url):
            return httpx.Response(500, text="down")
        return httpx.Response(200, text=fixture_text)

    with _client(handler) as client:
        written = qcew.run([FIPS], 2025, 4, engine=engine, client=client)

    assert written > 0, "a missing label must not block the measurements"
    assert "titles unavailable" in _log(engine)[-1]["message"]


# --- run(): writes, idempotence, failures ----------------------------------


def test_run_writes_rows_and_one_log_entry(engine, ok_client):
    written = qcew.run([FIPS], 2025, 4, engine=engine, client=ok_client)

    assert written == _count(engine) > 0
    entries = _log(engine)
    assert len(entries) == 1
    assert entries[0]["source"] == "qcew"
    assert entries[0]["status"] == "success"
    assert entries[0]["rows_written"] == written


def test_a_second_run_changes_no_row_count(engine, ok_client):
    qcew.run([FIPS], 2025, 4, engine=engine, client=ok_client)
    after_first = _count(engine)

    qcew.run([FIPS], 2025, 4, engine=engine, client=ok_client)

    assert _count(engine) == after_first


def test_a_failure_leaves_previous_data_in_place(engine, ok_client, fixture_text):
    qcew.run([FIPS], 2025, 4, engine=engine, client=ok_client)
    before = _count(engine)

    def failing(request: httpx.Request) -> httpx.Response:
        if "industry_titles" in str(request.url):
            return httpx.Response(200, text=TITLES_CSV)
        raise httpx.ConnectTimeout("simulated timeout")

    with _client(failing) as broken:
        with pytest.raises(QcewIngestError):
            qcew.run([FIPS], 2025, 4, engine=engine, client=broken)

    assert _count(engine) == before
    assert _log(engine)[-1]["status"] == "failed"


def test_one_county_failing_is_partial_not_total(engine, fixture_text):
    def flaky(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "industry_titles" in url:
            return httpx.Response(200, text=TITLES_CSV)
        if "51013" in url:
            return httpx.Response(404, text="no such area")
        return httpx.Response(200, text=fixture_text)

    with _client(flaky) as client:
        written = qcew.run([FIPS, "51013"], 2025, 4, engine=engine, client=client)

    assert written > 0
    entry = _log(engine)[-1]
    assert entry["status"] == "partial"
    assert "51013" in entry["message"]


def test_an_invalid_quarter_is_refused(engine, ok_client):
    with pytest.raises(ValueError, match="quarter"):
        qcew.run([FIPS], 2025, 5, engine=engine, client=ok_client)
