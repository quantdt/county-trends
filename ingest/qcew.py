"""BLS QCEW ingestion.

WP-4 (Data engineer). Depends on WP-1 and WP-2.

Interface contract (frozen — Spec section 3.1):
    run(fips_list, year, quarter) -> int

Writes rows to qcew_industry and one row to refresh_log.
Returns the count of rows written.

QCEW uses a separate service and returns CSV, not JSON (Spec section 5.3).
"""

from __future__ import annotations

import csv
import io
import logging
from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime

import httpx
import sqlalchemy as sa
from sqlalchemy.engine import Engine

from app.db import get_engine, qcew_industry, refresh_log
from ingest.common import http_client, upsert

logger = logging.getLogger(__name__)

CSV_ENDPOINT = "https://data.bls.gov/cew/data/api/{year}/{quarter}/area/{area_fips}.csv"
TITLES_ENDPOINT = "https://data.bls.gov/cew/doc/titles/industry/industry_titles.csv"

# Which rows the page needs (Spec section 5.3: "keep only the industry rows
# needed for the page").
#
# A county file holds aggregation levels 70 to 78. Only level 70 carries
# own_code 0, meaning all ownerships combined, and it is a single
# all-industries total. Every NAICS breakdown is split by ownership, so a
# county file has no "all ownerships by industry" row.
#
# Level 74 is the NAICS sector breakdown. Taking every ownership at that level
# repeats a NAICS code up to four times for one county and quarter, which
# collides with the qcew_industry primary key. Restricting to private
# ownership gives exactly one row per sector.
SECTOR_AGGLVL = "74"
PRIVATE_OWNERSHIP = "5"

# QCEW suppresses a cell it cannot disclose and publishes zero in its place.
# A suppressed row must never be stored, or the page would show no employment
# in a sector that has some.
SUPPRESSED_DISCLOSURE = frozenset({"N", "-"})

# Columns the parser cannot work without.
REQUIRED_COLUMNS = ("area_fips", "industry_code", "agglvl_code", "own_code")

# Source column for each stored field (Spec section 6.3).
NUMERIC_FIELDS = {
    "establishments": "qtrly_estabs",
    "avg_employment": "month3_emplvl",
    "avg_weekly_wage": "avg_wkly_wage",
}


class QcewIngestError(RuntimeError):
    """Raised when a run writes nothing because every county failed."""


def fetch_industry_titles(client: httpx.Client) -> dict[str, str]:
    """Return NAICS code to plain title.

    The county CSV carries `industry_code` but no title, so the title comes
    from the BLS reference file. Titles arrive prefixed, as in
    "NAICS 23 Construction"; the prefix is removed for display.
    """
    response = client.get(TITLES_ENDPOINT)
    response.raise_for_status()

    titles: dict[str, str] = {}
    for row in csv.DictReader(io.StringIO(response.text)):
        code = (row.get("industry_code") or "").strip()
        title = (row.get("industry_title") or "").strip()
        if not code:
            continue
        prefix = f"NAICS {code} "
        titles[code] = title[len(prefix):] if title.startswith(prefix) else title
    return titles


def _number(raw: str | None) -> float | None:
    text = (raw or "").strip().replace(",", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def parse_csv(
    text: str,
    fips: str,
    year: int,
    quarter: int,
    vintage_date: date,
    titles: dict[str, str] | None = None,
) -> tuple[list[dict], list[str]]:
    """Turn one county CSV into qcew_industry rows.

    Returns (rows, rejections). A rejection names the county and the reason,
    which is what the WP-4 acceptance criteria require in the log.

    A missing column never raises. A missing required column rejects the file;
    a missing numeric column stores NULL for that field.
    """
    titles = titles or {}
    rejections: list[str] = []

    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        return [], [f"{fips}: the CSV is empty"]

    columns = set(reader.fieldnames)
    missing_required = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing_required:
        return [], [f"{fips}: missing required column {', '.join(missing_required)}"]

    missing_numeric = [c for c in NUMERIC_FIELDS.values() if c not in columns]
    if missing_numeric:
        rejections.append(
            f"{fips}: column {', '.join(missing_numeric)} absent, stored as NULL"
        )

    rows: list[dict] = []
    reasons: Counter[str] = Counter()

    for record in reader:
        if record.get("agglvl_code") != SECTOR_AGGLVL:
            continue
        if record.get("own_code") != PRIVATE_OWNERSHIP:
            continue

        naics = (record.get("industry_code") or "").strip()
        if not naics:
            reasons["blank industry code"] += 1
            continue

        if (record.get("disclosure_code") or "").strip() in SUPPRESSED_DISCLOSURE:
            reasons["suppressed by BLS disclosure rules"] += 1
            continue

        values = {}
        rejected = False
        for field, column in NUMERIC_FIELDS.items():
            if column not in columns:
                values[field] = None
                continue
            raw = record.get(column)
            value = _number(raw)
            if value is None and (raw or "").strip():
                reasons[f"non-numeric {column}"] += 1
                rejected = True
                break
            values[field] = value
        if rejected:
            continue

        rows.append(
            {
                "fips": fips,
                "year": year,
                "quarter": quarter,
                "naics_code": naics,
                "industry_title": titles.get(naics),
                "establishments": None
                if values["establishments"] is None
                else int(values["establishments"]),
                "avg_employment": None
                if values["avg_employment"] is None
                else int(values["avg_employment"]),
                "avg_weekly_wage": values["avg_weekly_wage"],
                "vintage_date": vintage_date,
            }
        )

    for reason, count in sorted(reasons.items()):
        rejections.append(f"{fips}: {count} rows {reason}")
        logger.info("%s: %d rows %s", fips, count, reason)

    return rows, rejections


def run(
    fips_list: Sequence[str],
    year: int,
    quarter: int,
    *,
    engine: Engine | None = None,
    client: httpx.Client | None = None,
) -> int:
    """Ingest QCEW industry rows for the given counties. Returns rows written."""
    if quarter not in (1, 2, 3, 4):
        raise ValueError(f"quarter must be 1 to 4, got {quarter}")

    engine = engine if engine is not None else get_engine()
    started_at = datetime.now()
    vintage_date = started_at.date()

    owns_client = client is None
    client = client if client is not None else http_client()

    rows_written = 0
    rejections: list[str] = []
    failures: list[str] = []
    attempted = 0

    try:
        try:
            titles = fetch_industry_titles(client)
        except (httpx.HTTPError, csv.Error) as exc:
            # A title is a label, not a measurement. Carry on without them.
            titles = {}
            rejections.append(f"industry titles unavailable: {type(exc).__name__}")
            logger.warning("could not fetch industry titles: %s", exc)

        for fips in fips_list:
            attempted += 1
            url = CSV_ENDPOINT.format(year=year, quarter=quarter, area_fips=fips)
            try:
                response = client.get(url)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                failures.append(f"{fips}: {type(exc).__name__}: {exc}")
                logger.warning("%s failed: %s", fips, exc)
                continue

            rows, county_rejections = parse_csv(
                response.text, fips, year, quarter, vintage_date, titles
            )
            rejections.extend(county_rejections)

            if rows:
                with engine.begin() as conn:
                    rows_written += upsert(conn, qcew_industry, rows)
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
                source="qcew",
                started_at=started_at,
                finished_at=datetime.now(),
                status=status,
                rows_written=rows_written,
                message=message,
            )
        )

    if status == "failed":
        raise QcewIngestError(message or "every county failed")

    logger.info(
        "qcew: %d rows from %d counties, %d rejections",
        rows_written,
        attempted - len(failures),
        len(rejections),
    )
    return rows_written


def main() -> int:  # pragma: no cover - operator entry point
    """Ingest the newest available quarter for the counties in scope."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    from ingest.common import target_counties

    written = run(target_counties(), 2025, 4)
    print(f"Wrote {written} QCEW rows.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
