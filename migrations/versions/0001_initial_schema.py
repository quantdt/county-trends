"""Initial schema — the five tables in Spec section 6.

Revision ID: 0001
Revises:
Create Date: 2026-08-16
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "county",
        sa.Column("fips", sa.CHAR(5), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("state_fips", sa.CHAR(2), nullable=False),
        sa.Column("state_name", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("fips"),
    )

    op.create_table(
        "laus_observation",
        sa.Column("fips", sa.CHAR(5), nullable=False),
        sa.Column("period_year", sa.Integer(), nullable=False),
        sa.Column("period_month", sa.Integer(), nullable=False),
        sa.Column("measure_code", sa.CHAR(2), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        sa.Column("vintage_date", sa.Date(), nullable=False),
        sa.CheckConstraint("period_month BETWEEN 1 AND 12", name="ck_laus_month"),
        sa.ForeignKeyConstraint(["fips"], ["county.fips"]),
        sa.PrimaryKeyConstraint("fips", "period_year", "period_month", "measure_code"),
    )
    op.create_index(
        "ix_laus_observation_fips_period",
        "laus_observation",
        ["fips", "period_year", "period_month"],
    )

    op.create_table(
        "qcew_industry",
        sa.Column("fips", sa.CHAR(5), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("quarter", sa.Integer(), nullable=False),
        sa.Column("naics_code", sa.Text(), nullable=False),
        sa.Column("industry_title", sa.Text(), nullable=True),
        sa.Column("establishments", sa.Integer(), nullable=True),
        sa.Column("avg_employment", sa.Integer(), nullable=True),
        sa.Column("avg_weekly_wage", sa.Numeric(), nullable=True),
        sa.Column("vintage_date", sa.Date(), nullable=False),
        sa.CheckConstraint("quarter BETWEEN 1 AND 4", name="ck_qcew_quarter"),
        sa.ForeignKeyConstraint(["fips"], ["county.fips"]),
        sa.PrimaryKeyConstraint("fips", "year", "quarter", "naics_code"),
    )
    op.create_index(
        "ix_qcew_industry_fips_year_quarter",
        "qcew_industry",
        ["fips", "year", "quarter"],
    )

    op.create_table(
        "acs_measure",
        sa.Column("fips", sa.CHAR(5), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("variable_id", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("value", sa.Numeric(), nullable=True),
        # Nullable: the Census API returns jam values such as -555555555 when
        # no margin of error exists. WP-5 stores NULL rather than the jam value.
        sa.Column("margin_of_error", sa.Numeric(), nullable=True),
        sa.Column("vintage_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["fips"], ["county.fips"]),
        sa.PrimaryKeyConstraint("fips", "year", "variable_id"),
    )

    op.create_table(
        "refresh_log",
        # GENERATED ALWAYS AS IDENTITY, not SERIAL. SERIAL is PostgreSQL-specific.
        sa.Column("id", sa.Integer(), sa.Identity(always=True), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("finished_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("rows_written", sa.Integer(), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('success', 'partial', 'failed')", name="ck_refresh_status"
        ),
        sa.CheckConstraint(
            "source IN ('laus', 'qcew', 'acs')", name="ck_refresh_source"
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("refresh_log")
    op.drop_table("acs_measure")
    op.drop_index("ix_qcew_industry_fips_year_quarter", table_name="qcew_industry")
    op.drop_table("qcew_industry")
    op.drop_index("ix_laus_observation_fips_period", table_name="laus_observation")
    op.drop_table("laus_observation")
    op.drop_table("county")
