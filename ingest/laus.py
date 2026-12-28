"""BLS LAUS ingestion.

WP-3 (Data engineer). Depends on WP-1 and WP-2.

Interface contract (frozen — Spec section 3.1):
    run(fips_list, start_year, end_year) -> int

Writes rows to laus_observation and one row to refresh_log.
Returns the count of rows written.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Sequence
from datetime import date, datetime

import httpx
import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.db import get_engine, laus_observation, refresh_log
from ingest.common import get_config, http_client, upsert

logger = logging.getLogger(__name__)

API_ENDPOINT = "https://api.bls.gov/publicAPI/v2/timeseries/data/"

# Spec section 5.2. Series identifier = prefix + county FIPS + filler + measure.
#
# Section 5.2's table gives a 7-character filler, which builds a 19-character
# identifier. The worked example in the same section is 20 characters, and only
# the 20-character form exists: the API answers the 19-character form with
# "Series does not exist". Verified against the live API on 16 August 2026.
# The filler is 8 characters.
SERIES_PREFIX = "LAUCN"
SERIES_FILLER = "0" * 8
SERIES_LENGTH = 20

MEASURE_CODES = {
    "03": "Unemployment rate",
    "04": "Unemployment level",
    "05": "Employment level",
    "06": "Labor force level",
}

# Spec section 5.1 — v2 limits.
MAX_SERIES_PER_QUERY = 50
MAX_QUERIES_PER_DAY = 500
MAX_YEARS_PER_QUERY = 20

# Stop short of the daily ceiling so a run never spends the last request.
QUERY_SAFETY_MARGIN = 20

# BLS reports the annual average as period M13. Only M01 to M12 are months, and
# laus_observation.period_month carries a 1-to-12 check constraint.
ANNUAL_AVERAGE_PERIOD = "M13"


class LausIngestError(RuntimeError):
    """Raised when a run writes nothing because every request failed."""


def build_series_id(fips: str, measure_code: str) -> str:
    """Return the LAUS series identifier for one county and one measure."""
    if len(fips) != 5 or not fips.isdigit():
        raise ValueError(f"county FIPS must be five digits, got {fips!r}")
    if measure_code not in MEASURE_CODES:
        raise ValueError(f"unknown measure code {measure_code!r}")

    series_id = f"{SERIES_PREFIX}{fips}{SERIES_FILLER}{measure_code}"
    assert len(series_id) == SERIES_LENGTH, series_id
    return series_id


def parse_series_id(series_id: str) -> tuple[str, str]:
    """Return (fips, measure_code) for a LAUS series identifier."""
    if len(series_id) != SERIES_LENGTH or not series_id.startswith(SERIES_PREFIX):
        raise ValueError(f"not a county LAUS series identifier: {series_id!r}")
    return series_id[5:10], series_id[-2:]


def _batched(items: Sequence[str], size: int) -> Iterator[list[str]]:
    for start in range(0, len(items), size):
        yield list(items[start : start + size])


def _parse_value(raw: str) -> float | None:
    """BLS sends values as strings, and uses '-' for a value it does not hold."""
    text = (raw or "").strip().replace(",", "")
    if not text or text == "-":
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_response(payload: dict, vintage_date: date) -> list[dict]:
    """Turn one API response into laus_observation rows.

    Skips the annual average and any observation without a usable value.
    """
    if payload.get("status") != "REQUEST_SUCCEEDED":
        messages = "; ".join(payload.get("message") or []) or "no message"
        raise LausIngestError(f"BLS request failed: {payload.get('status')}: {messages}")

    rows: list[dict] = []
    for series in payload.get("Results", {}).get("series", []):
        series_id = series.get("seriesID", "")
        try:
            fips, measure_code = parse_series_id(series_id)
        except ValueError:
            logger.warning("skipping unrecognised series identifier %r", series_id)
            continue

        for observation in series.get("data", []):
            period = observation.get("period", "")
            if period == ANNUAL_AVERAGE_PERIOD or not period.startswith("M"):
                continue

            value = _parse_value(observation.get("value", ""))
            if value is None:
                logger.info(
                    "no value for %s %s %s", series_id, observation.get("year"), period
                )
                continue

            rows.append(
                {
                    "fips": fips,
                    "period_year": int(observation["year"]),
                    "period_month": int(period[1:]),
                    "measure_code": measure_code,
                    "value": value,
                    "vintage_date": vintage_date,
                }
            )
    return rows


def _fetch(client: httpx.Client, series_ids: list[str], start_year: int, end_year: int,
           api_key: str) -> dict:
    response = client.post(
        API_ENDPOINT,
        json={
            "seriesid": series_ids,
            "startyear": str(start_year),
            "endyear": str(end_year),
            "registrationkey": api_key,
        },
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
    return response.json()


def run(
    fips_list: Sequence[str],
    start_year: int,
    end_year: int,
    *,
    engine: Engine | None = None,
    client: httpx.Client | None = None,
    query_budget: int = MAX_QUERIES_PER_DAY - QUERY_SAFETY_MARGIN,
) -> int:
    """Ingest LAUS observations for the given counties. Returns rows written.

    Writes one refresh_log row for the run. On failure the existing rows are
    left in place; nothing is deleted.
    """
    if end_year - start_year + 1 > MAX_YEARS_PER_QUERY:
        raise ValueError(
            f"the BLS v2 API allows {MAX_YEARS_PER_QUERY} years per query, "
            f"asked for {start_year} to {end_year}"
        )

    engine = engine if engine is not None else get_engine()
    started_at = datetime.now()
    vintage_date = started_at.date()

    series_ids = [
        build_series_id(fips, measure_code)
        for fips in fips_list
        for measure_code in sorted(MEASURE_CODES)
    ]
    batches = list(_batched(series_ids, MAX_SERIES_PER_QUERY))

    stopped_early = False
    if len(batches) > query_budget:
        stopped_early = True
        logger.warning(
            "%d batches needed but the daily budget allows %d; stopping early",
            len(batches),
            query_budget,
        )
        batches = batches[:query_budget]

    owns_client = client is None
    client = client if client is not None else http_client()

    rows_written = 0
    failures: list[str] = []

    try:
        api_key = get_config().bls_api_key
        for index, batch in enumerate(batches, start=1):
            try:
                payload = _fetch(client, batch, start_year, end_year, api_key)
                rows = parse_response(payload, vintage_date)
            except (httpx.HTTPError, LausIngestError, ValueError) as exc:
                # Keep going. One bad batch must not discard the others.
                failures.append(f"batch {index}: {type(exc).__name__}: {exc}")
                logger.warning("batch %d failed: %s", index, exc)
                continue

            if rows:
                with engine.begin() as conn:
                    rows_written += upsert(conn, laus_observation, rows)
    finally:
        if owns_client:
            client.close()

    if failures and rows_written == 0:
        status, message = "failed", " | ".join(failures)
    elif failures:
        status, message = "partial", " | ".join(failures)
    elif stopped_early:
        status, message = (
            "partial",
            f"stopped after {len(batches)} queries to stay inside the daily limit",
        )
    else:
        status, message = "success", None

    with engine.begin() as conn:
        conn.execute(
            sa.insert(refresh_log).values(
                source="laus",
                started_at=started_at,
                finished_at=datetime.now(),
                status=status,
                rows_written=rows_written,
                message=message,
            )
        )

    if status == "failed":
        raise LausIngestError(message)

    return rows_written


def main() -> int:  # pragma: no cover - operator entry point
    """Ingest the last two years for one county. Used for a manual smoke test."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    today = date.today()
    written = run(["51059"], today.year - 1, today.year)
    print(f"Wrote {written} LAUS observations.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
