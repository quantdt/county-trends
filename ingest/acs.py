"""Census ACS 5-Year ingestion.

WP-5 (Data engineer). Depends on WP-1 and WP-2.

Interface contract (frozen — Spec section 3.1):
    run(state_fips_list, year) -> int

Writes rows to acs_measure and one row to refresh_log.
Returns the count of rows written.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime

import httpx
import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.db import acs_measure, get_engine, refresh_log
from ingest.common import get_config, http_client, upsert

logger = logging.getLogger(__name__)

API_ENDPOINT = "https://api.census.gov/data/{year}/acs/acs5"

# Spec section 5.4. Estimate variable -> plain language label.
# The label is stored in the database, not only rendered in a template, so a
# reader of the data has it too (WP-5 acceptance criteria).
VARIABLES = {
    "B01003_001E": "Total population",
    "B19013_001E": "Median household income",
    "B23025_005E": "Civilian labor force, unemployed",
    "B15003_022E": "Population 25 years and over with a bachelor degree",
}

# The Census API cannot return an empty field, so it returns a large negative
# sentinel, called a jam value, in its place.
JAM_VALUES = {
    "-555555555": "estimate is controlled, a statistical test is not appropriate",
    "-222222222": "margin of error could not be computed",
    "-666666666": "estimate not computable, too few samples",
    "-999999999": "not available",
    "-888888888": "not applicable",
}


class AcsIngestError(RuntimeError):
    """Raised when a run writes nothing because every state failed."""


def margin_variable(estimate_variable: str) -> str:
    """B19013_001E -> B19013_001M."""
    if not estimate_variable.endswith("E"):
        raise ValueError(f"not an estimate variable: {estimate_variable!r}")
    return estimate_variable[:-1] + "M"


def _number(raw: str | None) -> float | None:
    text = (raw or "").strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_response(
    payload: list[list], year: int, vintage_date: date
) -> tuple[list[dict], list[str]]:
    """Turn one state's response into acs_measure rows.

    Returns (rows, rejections).

    A jam value in a margin of error is stored as NULL, per the amended WP-5
    acceptance criterion approved on 16 August 2026. A jam value in an
    estimate rejects that measure outright: a margin can be absent, but an
    estimate that does not exist cannot be shown.
    """
    if not payload or len(payload) < 2:
        return [], ["the response holds no county rows"]

    header, *records = payload
    position = {name: index for index, name in enumerate(header)}

    for required in ("state", "county"):
        if required not in position:
            return [], [f"the response has no {required} column"]

    rows: list[dict] = []
    reasons: Counter[str] = Counter()

    for record in records:
        fips = f"{record[position['state']]}{record[position['county']]}"

        for estimate_variable, label in VARIABLES.items():
            if estimate_variable not in position:
                reasons[f"{estimate_variable} absent from the response"] += 1
                continue

            raw_estimate = record[position[estimate_variable]]
            if raw_estimate in JAM_VALUES:
                reasons[
                    f"{estimate_variable} estimate unavailable "
                    f"({JAM_VALUES[raw_estimate]})"
                ] += 1
                continue

            estimate = _number(raw_estimate)
            if estimate is None:
                reasons[f"{estimate_variable} estimate not numeric"] += 1
                continue

            margin_name = margin_variable(estimate_variable)
            raw_margin = (
                record[position[margin_name]] if margin_name in position else None
            )
            if raw_margin in JAM_VALUES:
                # Approved rule: never store a jam value as a number.
                margin = None
                reasons[f"{margin_name} has no margin of error"] += 1
            else:
                margin = _number(raw_margin)

            rows.append(
                {
                    "fips": fips,
                    "year": year,
                    "variable_id": estimate_variable,
                    "label": label,
                    "value": estimate,
                    "margin_of_error": margin,
                    "vintage_date": vintage_date,
                }
            )

    rejections = [f"{count} rows {reason}" for reason, count in sorted(reasons.items())]
    for note in rejections:
        logger.info("acs: %s", note)
    return rows, rejections


def _fetch_state(
    client: httpx.Client, state_fips: str, year: int, api_key: str
) -> list[list]:
    """Request every county in one state (Spec section 5.4)."""
    estimates = list(VARIABLES)
    margins = [margin_variable(v) for v in estimates]

    response = client.get(
        API_ENDPOINT.format(year=year),
        params={
            "get": ",".join(["NAME", *estimates, *margins]),
            "for": "county:*",
            "in": f"state:{state_fips}",
            "key": api_key,
        },
    )
    response.raise_for_status()

    # The Census API answers HTTP 200 with an HTML page when the key is missing
    # or invalid, so a status check alone is not enough.
    content_type = response.headers.get("content-type", "")
    if "json" not in content_type:
        raise AcsIngestError(
            f"state {state_fips}: the Census API returned {content_type or 'no'} "
            "content, not JSON. Check QDT_CENSUS_API_KEY."
        )
    return response.json()


def run(
    state_fips_list: Sequence[str],
    year: int,
    *,
    engine: Engine | None = None,
    client: httpx.Client | None = None,
) -> int:
    """Ingest ACS measures for every county in the given states."""
    engine = engine if engine is not None else get_engine()
    started_at = datetime.now()
    vintage_date = started_at.date()

    owns_client = client is None
    client = client if client is not None else http_client()

    rows_written = 0
    rejections: list[str] = []
    failures: list[str] = []

    try:
        api_key = get_config().census_api_key
        for state_fips in state_fips_list:
            try:
                payload = _fetch_state(client, state_fips, year, api_key)
            except (httpx.HTTPError, AcsIngestError, ValueError) as exc:
                failures.append(f"state {state_fips}: {type(exc).__name__}: {exc}")
                logger.warning("state %s failed: %s", state_fips, exc)
                continue

            rows, state_rejections = parse_response(payload, year, vintage_date)
            rejections.extend(f"state {state_fips}: {r}" for r in state_rejections)

            if rows:
                with engine.begin() as conn:
                    rows_written += upsert(conn, acs_measure, rows)
    finally:
        if owns_client:
            client.close()

    message = " | ".join(failures + rejections) or None
    if failures and rows_written == 0:
        status = "failed"
    elif failures:
        status = "partial"
    else:
        status = "success"

    with engine.begin() as conn:
        conn.execute(
            sa.insert(refresh_log).values(
                source="acs",
                started_at=started_at,
                finished_at=datetime.now(),
                status=status,
                rows_written=rows_written,
                message=message,
            )
        )

    if status == "failed":
        raise AcsIngestError(message or "every state failed")

    return rows_written


def main() -> int:  # pragma: no cover - operator entry point
    """Ingest the newest available ACS 5-Year vintage for the states in scope."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    states = get_config().ingest_states
    if not states:
        raise SystemExit("QDT_INGEST_STATES is empty; refusing a national run")
    written = run(states, 2024)
    print(f"Wrote {written} ACS measures.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
