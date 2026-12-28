"""Shared data model and engine factory.

WP-2 (Data engineer). Tables follow Spec section 6 exactly. Every other work
package reads them. Do not add a column without approval from the lead.

Defined with SQLAlchemy Core so the schema and the queries stay
database-agnostic (WP-2 acceptance criteria).
"""

from __future__ import annotations

import sqlalchemy as sa
from sqlalchemy.engine import Engine, make_url

metadata = sa.MetaData()

# Spec section 6.1
county = sa.Table(
    "county",
    metadata,
    sa.Column("fips", sa.CHAR(5), primary_key=True),
    sa.Column("name", sa.Text, nullable=False),
    sa.Column("state_fips", sa.CHAR(2), nullable=False),
    sa.Column("state_name", sa.Text, nullable=False),
)

# Spec section 6.2
laus_observation = sa.Table(
    "laus_observation",
    metadata,
    sa.Column("fips", sa.CHAR(5), sa.ForeignKey("county.fips"), primary_key=True),
    sa.Column("period_year", sa.Integer, primary_key=True),
    sa.Column("period_month", sa.Integer, primary_key=True),
    sa.Column("measure_code", sa.CHAR(2), primary_key=True),
    sa.Column("value", sa.Numeric),
    sa.Column("vintage_date", sa.Date, nullable=False),
    sa.CheckConstraint("period_month BETWEEN 1 AND 12", name="ck_laus_month"),
    sa.Index("ix_laus_observation_fips_period", "fips", "period_year", "period_month"),
)

# Spec section 6.3
# The primary key is the natural key. Section 6.3 does not name one, but the
# WP-4 upsert requires it. This adds a constraint, not a column.
qcew_industry = sa.Table(
    "qcew_industry",
    metadata,
    sa.Column("fips", sa.CHAR(5), sa.ForeignKey("county.fips"), primary_key=True),
    sa.Column("year", sa.Integer, primary_key=True),
    sa.Column("quarter", sa.Integer, primary_key=True),
    sa.Column("naics_code", sa.Text, primary_key=True),
    sa.Column("industry_title", sa.Text),
    sa.Column("establishments", sa.Integer),
    sa.Column("avg_employment", sa.Integer),
    sa.Column("avg_weekly_wage", sa.Numeric),
    sa.Column("vintage_date", sa.Date, nullable=False),
    sa.CheckConstraint("quarter BETWEEN 1 AND 4", name="ck_qcew_quarter"),
    sa.Index("ix_qcew_industry_fips_year_quarter", "fips", "year", "quarter"),
)

# Spec section 6.4
# margin_of_error is nullable. The Census API returns jam values such as
# -555555555 when no margin of error exists (a controlled estimate). WP-5
# stores NULL rather than the jam value.
acs_measure = sa.Table(
    "acs_measure",
    metadata,
    sa.Column("fips", sa.CHAR(5), sa.ForeignKey("county.fips"), primary_key=True),
    sa.Column("year", sa.Integer, primary_key=True),
    sa.Column("variable_id", sa.Text, primary_key=True),
    sa.Column("label", sa.Text, nullable=False),
    sa.Column("value", sa.Numeric),
    sa.Column("margin_of_error", sa.Numeric, nullable=True),
    sa.Column("vintage_date", sa.Date, nullable=False),
)

# Spec section 6.5
# GENERATED ALWAYS AS IDENTITY, not SERIAL. SERIAL is PostgreSQL-specific.
refresh_log = sa.Table(
    "refresh_log",
    metadata,
    sa.Column("id", sa.Integer, sa.Identity(always=True), primary_key=True),
    sa.Column("source", sa.Text, nullable=False),
    sa.Column("started_at", sa.DateTime, nullable=False),
    sa.Column("finished_at", sa.DateTime),
    sa.Column("status", sa.Text, nullable=False),
    sa.Column("rows_written", sa.Integer),
    sa.Column("message", sa.Text),
    sa.CheckConstraint(
        "status IN ('success', 'partial', 'failed')", name="ck_refresh_status"
    ),
    sa.CheckConstraint("source IN ('laus', 'qcew', 'acs')", name="ck_refresh_source"),
)

SOURCES = ("laus", "qcew", "acs")

_engine: Engine | None = None


def build_engine(url: str, *, require_ssl: bool = False) -> Engine:
    """Create an engine for the given URL.

    RDS PostgreSQL 15 and above reject a connection without SSL, so the
    deployed instance sets require_ssl. A local PostgreSQL server installed by
    the EDB Windows installer has SSL off by default, so local development
    leaves sslmode at the driver default of 'prefer', which negotiates TLS when
    the server offers it and connects plainly when it does not.
    """
    connect_args: dict = {}
    parsed = make_url(url)
    # An sslmode in the URL is an explicit decision, so it has priority. The
    # GitHub Actions workflows use a PostgreSQL service container on the
    # runner with no SSL, and set sslmode=disable in their URL for it.
    if require_ssl and parsed.get_backend_name() == "postgresql" and "sslmode" not in parsed.query:
        connect_args["sslmode"] = "require"
    return sa.create_engine(url, connect_args=connect_args, pool_pre_ping=True)


def get_engine() -> Engine:
    """Return the shared application engine, creating it on first use."""
    global _engine
    if _engine is None:
        from ingest.common import get_config

        config = get_config()
        _engine = build_engine(
            config.postgres_database_url,
            require_ssl=config.flask_env == "production",
        )
    return _engine


def reset_engine() -> None:
    """Drop the cached engine. Used by tests."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None
