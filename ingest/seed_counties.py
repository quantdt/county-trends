"""Seed the county table from the Census county list.

WP-2 (Data engineer). Run once after the migrations, before any ingestion.

    python -m ingest.seed_counties

Idempotent: a second run inserts nothing. Written with SQLAlchemy Core only,
so it carries no PostgreSQL-specific SQL.
"""

from __future__ import annotations

import sys

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.db import county, get_engine
from ingest.common import get_config, http_client

# Any ACS 5-Year vintage returns the full county list. The list changes very
# rarely; the vintage below is the newest verified available (16 August 2026).
COUNTY_LIST_URL = "https://api.census.gov/data/2024/acs/acs5"


def fetch_counties() -> list[dict]:
    """Return every county from the Census API as fips, name, state_fips, state_name."""
    config = get_config()
    with http_client() as client:
        response = client.get(
            COUNTY_LIST_URL,
            params={"get": "NAME", "for": "county:*", "key": config.census_api_key},
        )
        # The Census API answers HTTP 200 with an HTML page when the key is
        # missing or invalid, so check the content type before parsing.
        content_type = response.headers.get("content-type", "")
        if "json" not in content_type:
            raise RuntimeError(
                "Census API did not return JSON. Check QDT_CENSUS_API_KEY. "
                f"Content-Type was {content_type!r}."
            )
        payload = response.json()

    header, *rows = payload
    name_at = header.index("NAME")
    state_at = header.index("state")
    county_at = header.index("county")

    counties = []
    for row in rows:
        full_name = row[name_at]
        # "Fairfax County, Virginia" -> ("Fairfax County", "Virginia")
        county_name, _, state_name = full_name.partition(", ")
        counties.append(
            {
                "fips": row[state_at] + row[county_at],
                "name": county_name.strip(),
                "state_fips": row[state_at],
                "state_name": state_name.strip() or full_name,
            }
        )
    return counties


def seed(*, engine: Engine | None = None) -> int:
    """Insert any county not already present. Returns the number inserted."""
    engine = engine if engine is not None else get_engine()
    counties = fetch_counties()

    with engine.begin() as conn:
        existing = set(conn.execute(sa.select(county.c.fips)).scalars())
        new_rows = [c for c in counties if c["fips"] not in existing]
        if new_rows:
            conn.execute(sa.insert(county), new_rows)

    return len(new_rows)


def main() -> int:
    inserted = seed()
    total = 0
    with get_engine().connect() as conn:
        total = conn.execute(sa.select(sa.func.count()).select_from(county)).scalar_one()
    print(f"Seeded {inserted} new counties. {total} counties in the table.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
