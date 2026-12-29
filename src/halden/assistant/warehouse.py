"""Read-only access to the prod marts, plus the schema description the model sees.

The schema description is built from dbt's own docs (target/manifest.json), so the descriptions analysts
write in YAML are exactly what the assistant reads — one source of truth for humans and AI.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import duckdb

WAREHOUSE = Path("data/warehouse.duckdb")
MANIFEST = Path("dbt/target/manifest.json")
SCHEMA = "prod"


def connect(warehouse: Path = WAREHOUSE) -> duckdb.DuckDBPyConnection:
    # read-only + no file/network access: even a query that slipped past the guard can't write or read files
    return duckdb.connect(str(warehouse), read_only=True, config={"enable_external_access": False})


def allowed_tables(con: duckdb.DuckDBPyConnection) -> set[str]:
    rows = con.execute("select table_name from information_schema.tables where table_schema = ?", [SCHEMA]).fetchall()
    return {r[0] for r in rows}


def run(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[list[str], list[tuple]]:
    cursor = con.execute(sql)
    columns = [d[0] for d in cursor.description]
    return columns, [tuple(_plain(v) for v in row) for row in cursor.fetchall()]


def _plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def schema_context(con: duckdb.DuckDBPyConnection, manifest: Path = MANIFEST) -> str:
    """Describe every prod table and column (type + dbt description) as plain text for the model."""
    docs: dict[str, dict] = {}
    if manifest.exists():
        for node in json.loads(manifest.read_text())["nodes"].values():
            if node["resource_type"] == "model" and node["schema"] == SCHEMA:
                docs[node["name"]] = {"description": " ".join(node["description"].split()),
                                      "columns": {c: v["description"] for c, v in node["columns"].items()}}
    columns = con.execute("""select table_name, column_name, data_type from information_schema.columns
                             where table_schema = ? order by table_name, ordinal_position""", [SCHEMA]).fetchall()
    lines, current = [], None
    for table, column, dtype in columns:
        if table != current:
            current = table
            lines.append(f"\n{SCHEMA}.{table}: {docs.get(table, {}).get('description', '')}")
        note = docs.get(table, {}).get("columns", {}).get(column, "")
        lines.append(f"  - {column} ({dtype.lower()}){': ' + note if note else ''}")
    return "\n".join(lines).strip()
