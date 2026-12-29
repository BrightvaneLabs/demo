"""Guardrails for model-written SQL.

Model output is untrusted. Before anything runs, the SQL must be exactly one read-only query that touches
only allow-listed tables in the `prod` schema and calls no file-reading functions. A row limit is added.
Execution then happens on a read-only connection with external access disabled — two independent layers.
"""
from __future__ import annotations

import sqlglot
from sqlglot import exp

BLOCKED_FUNCTIONS = {
    "read_csv", "read_csv_auto", "read_parquet", "read_json", "read_json_auto", "read_json_objects",
    "read_ndjson", "read_text", "read_blob", "parquet_scan", "csv_scan", "sniff_csv", "glob",
    "query", "query_table", "getenv", "current_setting",
}
WRITE_NODES = (exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter, exp.Command,
               exp.Copy, exp.Attach, exp.Detach, exp.Pragma, exp.Set, exp.Use, exp.Transaction)


class UnsafeSQL(ValueError):
    """Raised when SQL fails a guardrail."""


def check_sql(sql: str, allowed_tables: set[str], schema: str = "prod", max_rows: int = 200) -> str:
    """Return a safe, row-limited version of `sql`, or raise UnsafeSQL explaining why it was refused."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise UnsafeSQL(f"could not parse SQL: {e.errors[0]['description'] if e.errors else e}") from e
    if len(statements) != 1:
        raise UnsafeSQL("exactly one statement is allowed")
    stmt = statements[0]
    if not isinstance(stmt, exp.Query):
        raise UnsafeSQL(f"only SELECT queries are allowed, got {stmt.key.upper()}")
    for node in stmt.walk():
        if isinstance(node, WRITE_NODES):
            raise UnsafeSQL(f"{node.key.upper()} is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    for fn in stmt.find_all(exp.Func):
        name = (fn.name if isinstance(fn, exp.Anonymous) else fn.sql_name()).lower()
        if name in BLOCKED_FUNCTIONS:
            raise UnsafeSQL(f"function {name}() is not allowed")
    for table in stmt.find_all(exp.Table):
        name, db = table.name.lower(), (table.db or "").lower()
        if not name:
            raise UnsafeSQL("table functions are not allowed")
        if not db and name in cte_names:
            continue
        if table.catalog or db not in ("", schema):
            raise UnsafeSQL(f"only tables in the {schema} schema are allowed, got {table.sql(dialect='duckdb')}")
        if name not in allowed_tables:
            raise UnsafeSQL(f"table {name} is not on the allow-list")

    if isinstance(stmt, exp.Select):
        limit = stmt.args.get("limit")
        value = limit.expression if limit else None
        if not (isinstance(value, exp.Literal) and value.is_int and int(value.name) <= max_rows):
            stmt = stmt.limit(max_rows)  # add a cap, or lower one that's too high
        return stmt.sql(dialect="duckdb")
    return f"select * from ({stmt.sql(dialect='duckdb')}) as answer limit {max_rows}"


def tables_used(sql: str) -> list[str]:
    """Allow-listed tables a (checked) query reads, for citing sources."""
    stmt = sqlglot.parse_one(sql, read="duckdb")
    ctes = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE)}
    return sorted({t.name.lower() for t in stmt.find_all(exp.Table) if t.name and t.name.lower() not in ctes})
