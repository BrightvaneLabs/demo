"""Ask a question about Halden & Co.'s data in plain English.

  uv run python -m halden.assistant.ask "Which product lost money last year?"

Shows the SQL the model wrote, the answer, and the tables it came from. Needs BEDROCK_MODEL_ID and AWS
credentials with Bedrock access (see README).
"""
from __future__ import annotations

import argparse

from halden.assistant import guard, warehouse
from halden.assistant.llm import BedrockSQLWriter


def format_table(columns: list[str], rows: list[tuple], max_rows: int = 20) -> str:
    shown = [[("{:,.2f}".format(v) if isinstance(v, float) else str(v)) for v in r] for r in rows[:max_rows]]
    widths = [max(len(c), *(len(r[i]) for r in shown)) if shown else len(c) for i, c in enumerate(columns)]
    line = lambda cells: "  ".join(c.ljust(w) for c, w in zip(cells, widths))
    out = [line(columns), line(["─" * w for w in widths]), *(line(r) for r in shown)]
    if len(rows) > max_rows:
        out.append(f"… {len(rows) - max_rows} more rows")
    return "\n".join(out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    args = parser.parse_args()
    try:
        writer = BedrockSQLWriter()
    except RuntimeError as e:
        raise SystemExit(f"Not configured: {e}")
    with warehouse.connect() as con:
        gen = writer.write_sql(args.question, warehouse.schema_context(con))
        if not gen.sql:
            print(f"Can't answer that from the data: {gen.explanation}")
            return
        try:
            safe = guard.check_sql(gen.sql, warehouse.allowed_tables(con))
        except guard.UnsafeSQL as e:
            print(f"Refused — the query failed a safety check: {e}\n\n{gen.sql}")
            return
        columns, rows = warehouse.run(con, safe)
    print(f"\n{gen.explanation}\n\nSQL\n{safe}\n\nAnswer\n{format_table(columns, rows)}\n")
    print(f"Sources: {', '.join('prod.' + t for t in guard.tables_used(safe))}")
    print(f"{gen.latency_ms / 1000:.1f} s · {gen.input_tokens:,} tokens in · {gen.output_tokens:,} out")


if __name__ == "__main__":
    main()
