"""Export the data tables to CSV files, or import them again.

The static site has no database server. The data refresh workflow loads the
federal data into PostgreSQL, then exports every table with this tool. The
site workflow imports the same files into a new PostgreSQL database and
freezes the pages from it.

    python -m tools.snapshot export DIR
    python -m tools.snapshot import DIR

The import expects an empty database at the current Alembic revision. The
export writes one CSV file for each table and a manifest with the row counts.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import sqlalchemy as sa

from app.db import get_engine

# Parent tables first, so that the foreign keys hold during the import.
TABLES = ("county", "laus_observation", "qcew_industry", "acs_measure", "refresh_log")

# refresh_log.id is GENERATED ALWAYS. The export leaves it out, ordered by id,
# and the import lets PostgreSQL give new ids in the same order.
SKIP_COLUMNS = {"refresh_log": {"id"}}
ORDER_BY = {"refresh_log": "id"}

MANIFEST = "manifest.json"


def _columns(conn, table: str) -> list[str]:
    inspector = sa.inspect(conn)
    names = [column["name"] for column in inspector.get_columns(table)]
    return [name for name in names if name not in SKIP_COLUMNS.get(table, set())]


def _raw_cursor(conn):
    return conn.connection.driver_connection.cursor()


def export_tables(directory: Path, engine=None) -> dict[str, int]:
    """Write one CSV file for each table. Returns the row count of each table."""
    engine = engine if engine is not None else get_engine()
    directory.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with engine.connect() as conn:
        for table in TABLES:
            columns = _columns(conn, table)
            column_list = ", ".join(columns)
            order = ORDER_BY.get(table) or ", ".join(columns)
            query = (
                f"COPY (SELECT {column_list} FROM {table} ORDER BY {order}) "
                "TO STDOUT WITH (FORMAT csv, HEADER true)"
            )
            path = directory / f"{table}.csv"
            with path.open("wb") as handle, _raw_cursor(conn) as cursor:
                with cursor.copy(query) as copy:
                    for chunk in copy:
                        handle.write(chunk)
            counts[table] = conn.execute(
                sa.text(f"SELECT count(*) FROM {table}")
            ).scalar_one()
    (directory / MANIFEST).write_text(
        json.dumps({"tables": counts}, indent=2) + "\n", encoding="utf-8"
    )
    return counts


def import_tables(directory: Path, engine=None) -> dict[str, int]:
    """Load the CSV files into empty tables. Returns the row count of each table."""
    engine = engine if engine is not None else get_engine()
    manifest = json.loads((directory / MANIFEST).read_text(encoding="utf-8"))
    counts: dict[str, int] = {}
    with engine.begin() as conn:
        for table in TABLES:
            existing = conn.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()
            if existing:
                raise SystemExit(f"snapshot: table {table} is not empty ({existing} rows)")
        for table in TABLES:
            path = directory / f"{table}.csv"
            with path.open("rb") as handle:
                header = handle.readline().decode("utf-8").strip()
                handle.seek(0)
                query = (
                    f"COPY {table} ({header}) FROM STDIN WITH (FORMAT csv, HEADER true)"
                )
                with _raw_cursor(conn) as cursor:
                    with cursor.copy(query) as copy:
                        while chunk := handle.read(1 << 16):
                            copy.write(chunk)
            counts[table] = conn.execute(
                sa.text(f"SELECT count(*) FROM {table}")
            ).scalar_one()
    expected = manifest["tables"]
    for table, count in counts.items():
        if count != expected.get(table):
            raise SystemExit(
                f"snapshot: {table} has {count} rows, the manifest says {expected.get(table)}"
            )
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["export", "import"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args(argv)
    if args.action == "export":
        counts = export_tables(args.directory)
    else:
        counts = import_tables(args.directory)
    for table, count in counts.items():
        print(f"{args.action}: {table} {count} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
