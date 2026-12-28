"""Shared configuration and HTTP client.

WP-1 (Lead). Interface contract:
    get_config()   -> Config with every environment value.
    http_client()  -> configured httpx.Client with retry and timeout.

Every other work package reads from here. Do not change these signatures
without approval from the lead (Spec section 3.1).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx
import truststore
from dotenv import load_dotenv

# Route TLS verification through the Windows trust store rather than the
# certifi bundle. Required where antivirus intercepts HTTPS; harmless elsewhere.
truststore.inject_into_ssl()

load_dotenv()

# Environment names carry a QDT_ prefix so they cannot collide with personal
# API key registrations already set on a developer machine. The Config
# attribute names stay unprefixed — the prefix exists for the environment,
# not for the application.
REQUIRED_VARS = (
    "QDT_BLS_API_KEY",
    "QDT_CENSUS_API_KEY",
    "POSTGRES_DATABASE_URL",
    "FLASK_ENV",
)

DEFAULT_CACHE_MAX_AGE_HOURS = 720
HTTP_TIMEOUT_SECONDS = 30
HTTP_RETRIES = 3


@dataclass(frozen=True)
class Config:
    """Every environment value the application needs."""

    bls_api_key: str
    census_api_key: str
    postgres_database_url: str
    flask_env: str
    cache_max_age_hours: int = DEFAULT_CACHE_MAX_AGE_HOURS
    # State FIPS codes to ingest. Empty means every state.
    ingest_states: tuple[str, ...] = ()


class ConfigError(RuntimeError):
    """Raised when a required environment value is missing or unusable."""


def get_config() -> Config:
    """Read every value from the environment.

    Raises ConfigError with a clear message when a required value is missing,
    so the application fails at start rather than mid-ingestion (WP-1
    acceptance criteria).
    """
    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise ConfigError(
            "Missing required environment values: "
            + ", ".join(missing)
            + ". Copy .env.example to .env and fill in the values."
        )

    raw_max_age = os.environ.get("CACHE_MAX_AGE_HOURS", DEFAULT_CACHE_MAX_AGE_HOURS)
    try:
        cache_max_age_hours = int(raw_max_age)
    except (TypeError, ValueError) as exc:
        raise ConfigError(
            f"CACHE_MAX_AGE_HOURS must be a whole number of hours. Got {raw_max_age!r}."
        ) from exc

    return Config(
        bls_api_key=os.environ["QDT_BLS_API_KEY"],
        census_api_key=os.environ["QDT_CENSUS_API_KEY"],
        postgres_database_url=os.environ["POSTGRES_DATABASE_URL"],
        flask_env=os.environ["FLASK_ENV"],
        cache_max_age_hours=cache_max_age_hours,
        ingest_states=parse_ingest_states(os.environ.get("QDT_INGEST_STATES", "")),
    )


def parse_ingest_states(raw: str) -> tuple[str, ...]:
    """Turn '51,24,11' into ('11', '24', '51'). Empty means every state.

    Demo scope control. A national run costs 3,222 QCEW requests, 1.15 GB and
    about 24 minutes per quarter, which is more than a work sample needs.
    Widening the scope is an environment change, not a code change.
    """
    codes = []
    for part in raw.split(","):
        code = part.strip()
        if not code:
            continue
        if not code.isdigit() or len(code) > 2:
            raise ConfigError(
                f"QDT_INGEST_STATES holds {code!r}. Use two-digit state FIPS "
                "codes separated by commas, for example 51,24,11."
            )
        codes.append(code.zfill(2))
    return tuple(sorted(set(codes)))


def target_counties(engine=None) -> list[str]:
    """County FIPS codes in ingestion scope, ordered.

    Reads the scope from the environment and the counties from the seeded
    county table, so the three ingestion work packages share one definition of
    what "in scope" means without changing their frozen signatures.
    """
    import sqlalchemy as sa

    from app.db import county, get_engine

    engine = engine if engine is not None else get_engine()
    states = get_config().ingest_states

    statement = sa.select(county.c.fips).order_by(county.c.fips)
    if states:
        statement = statement.where(county.c.state_fips.in_(states))

    with engine.connect() as conn:
        return list(conn.execute(statement).scalars())


def upsert(conn, table, rows: list[dict]) -> int:
    """Insert rows, updating any that already exist. Returns the row count.

    Shared by WP-3, WP-4 and WP-5. Added to the WP-1 module with lead approval;
    the frozen get_config() and http_client() contracts are unchanged.

    An upsert needs dialect support, so this picks the right INSERT construct
    for the engine in use. PostgreSQL runs in production; SQLite runs in the
    tests, which is what keeps the ingestion tests free of a database server.
    """
    if not rows:
        return 0

    dialect = conn.engine.dialect.name
    if dialect == "postgresql":
        from sqlalchemy.dialects.postgresql import insert
    elif dialect == "sqlite":
        from sqlalchemy.dialects.sqlite import insert
    else:  # pragma: no cover - only two dialects are supported
        raise NotImplementedError(f"upsert is not implemented for {dialect}")

    key_columns = [column.name for column in table.primary_key.columns]
    statement = insert(table).values(rows)
    updatable = {
        column.name: statement.excluded[column.name]
        for column in table.columns
        if column.name not in key_columns
    }
    conn.execute(
        statement.on_conflict_do_update(index_elements=key_columns, set_=updatable)
    )
    return len(rows)


def http_client() -> httpx.Client:
    """Return the shared HTTP client for federal API calls.

    30-second timeout. Three retries with backoff on connection failure.
    Callers are responsible for closing the client, or for using it as a
    context manager.
    """
    transport = httpx.HTTPTransport(retries=HTTP_RETRIES)
    return httpx.Client(
        timeout=httpx.Timeout(HTTP_TIMEOUT_SECONDS),
        transport=transport,
        follow_redirects=True,
        headers={"User-Agent": "county-trends/0.1 (Demo A1)"},
    )
