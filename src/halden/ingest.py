"""Load landing-zone CSVs into the warehouse's `raw` schema, exactly as delivered.

Stands in for the ingestion layer (AWS DMS / Glue in production). Every row gets `_loaded_at` and
`_source_file`, which dbt uses for source freshness checks. No cleaning happens here — that's
staging's job.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

TABLES = ["customers", "orders", "order_items", "refunds", "products", "ad_spend_daily"]


def ingest(landing: Path, warehouse: Path) -> dict[str, int]:
    warehouse.parent.mkdir(parents=True, exist_ok=True)
    counts = {}
    with duckdb.connect(str(warehouse)) as con:
        con.execute("create schema if not exists raw")
        for table in TABLES:
            path = landing / f"{table}.csv"
            con.execute(
                f"""create or replace table raw.{table} as
                    select *, current_timestamp as _loaded_at, '{path.name}' as _source_file
                    from read_csv(?, all_varchar = true, header = true)""",
                [str(path)],
            )
            counts[table] = con.execute(f"select count(*) from raw.{table}").fetchall()[0][0]
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--landing", type=Path, default=Path("data/landing"))
    parser.add_argument("--warehouse", type=Path, default=Path("data/warehouse.duckdb"))
    args = parser.parse_args()
    for table, count in ingest(args.landing, args.warehouse).items():
        print(f"raw.{table:16s} {count:>7,} rows")


if __name__ == "__main__":
    main()
