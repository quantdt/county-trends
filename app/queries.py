"""Database query layer.

WP-2 (Data engineer). Interface contract (frozen — Spec section 3.1):
    get_county(fips)                            -> dict | None
    get_laus_series(fips, measure_code, months) -> list[dict] keys year, month, value
    get_qcew_top_industries(fips, limit)        -> list[dict]
    get_acs_measures(fips)                      -> list[dict]
    get_last_refresh(source)                    -> date | None

Every function returns an empty list when no data exists. No function raises on
missing data (WP-2 acceptance criteria).

Written against SQLAlchemy Core only. No raw PostgreSQL SQL, so the same code
runs against another engine. The optional `engine` keyword exists so tests can
point these at a different database; the positional signatures are the frozen
contract and do not change.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.db import acs_measure, county, get_engine, laus_observation
from app.db import qcew_industry, refresh_log


def _engine(engine: Engine | None) -> Engine:
    return engine if engine is not None else get_engine()


def _number(value) -> float | None:
    """Return a plain float so callers never handle Decimal."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def get_county(fips: str, *, engine: Engine | None = None) -> dict | None:
    """Return the county row, or None when the FIPS code is unknown."""
    stmt = sa.select(
        county.c.fips, county.c.name, county.c.state_fips, county.c.state_name
    ).where(county.c.fips == fips)

    with _engine(engine).connect() as conn:
        row = conn.execute(stmt).mappings().first()

    return dict(row) if row is not None else None


def list_counties(
    *, with_data: bool = False, engine: Engine | None = None
) -> list[dict]:
    """Return counties ordered for the selector. Empty list when none.

    Not part of the frozen contract. WP-8 needs it to build the county
    selector; added with lead approval.

    with_data limits the list to counties that hold at least one observation
    from any source. The county table is seeded nationally, but the demo
    ingests a few states, so an unfiltered selector would offer 3,222 counties
    of which most lead to a page with nothing on it.
    """
    stmt = sa.select(
        county.c.fips, county.c.name, county.c.state_fips, county.c.state_name
    )

    if with_data:
        stmt = stmt.where(
            sa.or_(
                sa.exists().where(laus_observation.c.fips == county.c.fips),
                sa.exists().where(qcew_industry.c.fips == county.c.fips),
                sa.exists().where(acs_measure.c.fips == county.c.fips),
            )
        )

    stmt = stmt.order_by(county.c.state_name, county.c.name)

    with _engine(engine).connect() as conn:
        return [dict(row) for row in conn.execute(stmt).mappings()]


def get_laus_series(
    fips: str, measure_code: str, months: int, *, engine: Engine | None = None
) -> list[dict]:
    """Return up to `months` LAUS observations, oldest first.

    Each dict has keys year, month, value. Empty list when no data exists.
    """
    if months <= 0:
        return []

    newest_first = (
        sa.select(
            laus_observation.c.period_year,
            laus_observation.c.period_month,
            laus_observation.c.value,
        )
        .where(
            laus_observation.c.fips == fips,
            laus_observation.c.measure_code == measure_code,
        )
        .order_by(
            laus_observation.c.period_year.desc(),
            laus_observation.c.period_month.desc(),
        )
        .limit(months)
    )

    with _engine(engine).connect() as conn:
        rows = list(conn.execute(newest_first).mappings())

    rows.reverse()
    return [
        {
            "year": row["period_year"],
            "month": row["period_month"],
            "value": _number(row["value"]),
        }
        for row in rows
    ]


def get_qcew_top_industries(
    fips: str, limit: int, *, engine: Engine | None = None
) -> list[dict]:
    """Return the largest industries by average employment for the newest quarter.

    Empty list when no data exists.
    """
    if limit <= 0:
        return []

    latest = (
        sa.select(qcew_industry.c.year, qcew_industry.c.quarter)
        .where(qcew_industry.c.fips == fips)
        .order_by(qcew_industry.c.year.desc(), qcew_industry.c.quarter.desc())
        .limit(1)
    )

    with _engine(engine).connect() as conn:
        newest = conn.execute(latest).first()
        if newest is None:
            return []

        stmt = (
            sa.select(
                qcew_industry.c.naics_code,
                qcew_industry.c.industry_title,
                qcew_industry.c.establishments,
                qcew_industry.c.avg_employment,
                qcew_industry.c.avg_weekly_wage,
                qcew_industry.c.year,
                qcew_industry.c.quarter,
                qcew_industry.c.vintage_date,
            )
            .where(
                qcew_industry.c.fips == fips,
                qcew_industry.c.year == newest.year,
                qcew_industry.c.quarter == newest.quarter,
            )
            .order_by(qcew_industry.c.avg_employment.desc().nulls_last())
            .limit(limit)
        )
        rows = list(conn.execute(stmt).mappings())

    return [
        {
            "naics_code": row["naics_code"],
            "industry_title": row["industry_title"],
            "establishments": row["establishments"],
            "avg_employment": row["avg_employment"],
            "avg_weekly_wage": _number(row["avg_weekly_wage"]),
            "year": row["year"],
            "quarter": row["quarter"],
            "vintage_date": row["vintage_date"],
        }
        for row in rows
    ]


def get_acs_measures(fips: str, *, engine: Engine | None = None) -> list[dict]:
    """Return ACS measures for the newest year held. Empty list when none.

    margin_of_error is None where the Census API reported no usable value.
    """
    latest = (
        sa.select(acs_measure.c.year)
        .where(acs_measure.c.fips == fips)
        .order_by(acs_measure.c.year.desc())
        .limit(1)
    )

    with _engine(engine).connect() as conn:
        newest = conn.execute(latest).first()
        if newest is None:
            return []

        stmt = (
            sa.select(
                acs_measure.c.variable_id,
                acs_measure.c.label,
                acs_measure.c.value,
                acs_measure.c.margin_of_error,
                acs_measure.c.year,
                acs_measure.c.vintage_date,
            )
            .where(acs_measure.c.fips == fips, acs_measure.c.year == newest.year)
            .order_by(acs_measure.c.variable_id)
        )
        rows = list(conn.execute(stmt).mappings())

    return [
        {
            "variable_id": row["variable_id"],
            "label": row["label"],
            "value": _number(row["value"]),
            "margin_of_error": _number(row["margin_of_error"]),
            "year": row["year"],
            "vintage_date": row["vintage_date"],
        }
        for row in rows
    ]


def get_last_refresh(source: str, *, engine: Engine | None = None) -> date | None:
    """Return the date of the last successful refresh, or None when there is none."""
    stmt = (
        sa.select(refresh_log.c.finished_at)
        .where(refresh_log.c.source == source, refresh_log.c.status == "success")
        .order_by(refresh_log.c.finished_at.desc())
        .limit(1)
    )

    with _engine(engine).connect() as conn:
        row = conn.execute(stmt).first()

    if row is None or row.finished_at is None:
        return None
    finished_at = row.finished_at
    return finished_at.date() if hasattr(finished_at, "date") else finished_at
