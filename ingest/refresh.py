"""Refresh the three data sources for the counties in scope.

    python -m ingest.refresh [--sources laus,qcew,acs]

The data refresh workflow runs this module once each month. It replaces the
manual runs of the separate loaders:

1. Add any new county to the county table.
2. LAUS: the last three calendar years, for every county in scope.
3. QCEW: the newest quarter that BLS has published.
4. ACS 5-Year: the newest year that the Census Bureau has published.

Each source runs separately. If one source fails, the other sources still run,
and the database keeps the last good data of the failed source (Spec section
10.1). Each loader writes its own refresh_log row. The exit status is 1 when
a source failed, so that the workflow fails and GitHub sends an email alert.
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Callable, Iterator
from datetime import date

import httpx
import sqlalchemy as sa

from app.db import county, get_engine
from ingest import acs, laus, qcew, seed_counties
from ingest.common import get_config, http_client, target_counties

logger = logging.getLogger("ingest.refresh")

LAUS_YEARS = 3
QCEW_QUARTERS_TO_TRY = 8
ACS_YEARS_TO_TRY = 3


def _quarters_back(today: date, count: int) -> Iterator[tuple[int, int]]:
    """The current quarter and the quarters before it, newest first."""
    year, quarter = today.year, (today.month - 1) // 3 + 1
    for _ in range(count):
        yield year, quarter
        quarter -= 1
        if quarter == 0:
            year, quarter = year - 1, 4


def newest_qcew_quarter(
    client: httpx.Client, probe_fips: str, today: date
) -> tuple[int, int]:
    """Find the newest quarter that BLS has published for one county."""
    for year, quarter in _quarters_back(today, QCEW_QUARTERS_TO_TRY):
        url = qcew.CSV_ENDPOINT.format(year=year, quarter=quarter, area_fips=probe_fips)
        response = client.get(url)
        if response.status_code == 200 and response.text.startswith(("area_fips", '"area_fips"')):
            return year, quarter
    raise qcew.QcewIngestError(
        f"no QCEW file for {probe_fips} in the last {QCEW_QUARTERS_TO_TRY} quarters"
    )


def newest_acs_year(client: httpx.Client, state_fips: str, api_key: str, today: date) -> int:
    """Find the newest ACS 5-Year release that the Census API serves."""
    for year in range(today.year - 1, today.year - 1 - ACS_YEARS_TO_TRY, -1):
        response = client.get(
            acs.API_ENDPOINT.format(year=year),
            params={"get": "NAME", "for": f"state:{state_fips}", "key": api_key},
        )
        if response.status_code == 200 and "json" in response.headers.get("content-type", ""):
            return year
    raise acs.AcsIngestError(
        f"no ACS 5-Year release found for {today.year - ACS_YEARS_TO_TRY} to {today.year - 1}"
    )


def _states_in_scope(engine) -> list[str]:
    states = get_config().ingest_states
    if states:
        return list(states)
    with engine.connect() as conn:
        return list(conn.execute(sa.select(county.c.state_fips).distinct()).scalars())


def refresh(sources: list[str], *, today: date | None = None, engine=None) -> dict[str, str]:
    """Run each source. Returns the outcome of each step: ok or an error message."""
    today = today or date.today()
    engine = engine if engine is not None else get_engine()
    outcomes: dict[str, str] = {}

    def step(name: str, action: Callable[[], object]) -> None:
        try:
            result = action()
            outcomes[name] = "ok"
            logger.info("%s: done (%s)", name, result)
        except Exception as exc:  # noqa: BLE001 - one failed source must not stop the others
            outcomes[name] = f"{type(exc).__name__}: {exc}"
            logger.error("%s: failed: %s", name, exc)

    step("counties", lambda: f"{seed_counties.seed(engine=engine)} new counties")
    targets = target_counties(engine)
    if not targets:
        outcomes["scope"] = "no counties in scope"
        return outcomes
    logger.info("scope: %d counties", len(targets))

    with http_client() as client:
        if "laus" in sources:
            step(
                "laus",
                lambda: f"{laus.run(targets, today.year - LAUS_YEARS + 1, today.year, engine=engine)} rows",
            )
        if "qcew" in sources:

            def load_qcew() -> str:
                year, quarter = newest_qcew_quarter(client, targets[0], today)
                rows = qcew.run(targets, year, quarter, engine=engine, client=client)
                return f"{year} Q{quarter}, {rows} rows"

            step("qcew", load_qcew)
        if "acs" in sources:

            def load_acs() -> str:
                states = _states_in_scope(engine)
                year = newest_acs_year(client, states[0], get_config().census_api_key, today)
                rows = acs.run(states, year, engine=engine, client=client)
                return f"{year}, {rows} rows"

            step("acs", load_acs)
    return outcomes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Refresh the county data.")
    parser.add_argument(
        "--sources",
        default="laus,qcew,acs",
        help="comma-separated list of sources to refresh (default: laus,qcew,acs)",
    )
    args = parser.parse_args(argv)
    sources = [s.strip() for s in args.sources.split(",") if s.strip()]
    unknown = set(sources) - {"laus", "qcew", "acs"}
    if unknown:
        parser.error(f"unknown sources: {', '.join(sorted(unknown))}")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    # httpx logs each request URL at INFO. Census and BLS keys travel in the
    # URL or the body, so keep the HTTP client loggers quiet (README, Keep the
    # API keys private).
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    outcomes = refresh(sources)
    failed = {name: outcome for name, outcome in outcomes.items() if outcome != "ok"}
    for name, outcome in outcomes.items():
        print(f"refresh: {name}: {outcome}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
