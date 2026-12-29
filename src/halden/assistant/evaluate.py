"""Score the assistant against eval/questions.yaml and write eval/report.md.

  uv run python -m halden.assistant.evaluate --dry-run   # no model: checks every reference query and guardrail
  uv run python -m halden.assistant.evaluate             # live: asks the model on Amazon Bedrock

The live scorecard reports accuracy, response time and tokens. Cost is shown only if you set
BEDROCK_PRICE_INPUT_PER_1K and BEDROCK_PRICE_OUTPUT_PER_1K from the current Bedrock price list — prices
change, so none are hard-coded here.
"""
from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml

from halden.assistant import guard, warehouse

QUESTIONS = Path("eval/questions.yaml")
REPORT = Path("eval/report.md")              # live run — commit it so the dashboard shows Claude's real answers
DRY_RUN_REPORT = Path("eval/report-dry-run.md")


def _norm(value):
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, str):
        return value.strip().lower()
    return value


def results_match(expected: list[tuple], actual: list[tuple], answer_columns: list[int] | None = None) -> bool:
    """Same values, ignoring row order, column names and column order. Extra columns in `actual` are allowed.

    `answer_columns` limits the comparison to the expected columns that hold the answer (e.g. a product name),
    so supporting detail in the reference query (e.g. its profit) isn't required from the model.
    """
    if answer_columns:
        expected = [tuple(row[i] for i in answer_columns) for row in expected]
    if len(expected) != len(actual):
        return False
    exp_rows = sorted((tuple(_norm(v) for v in r) for r in expected), key=repr)
    act_rows = sorted((tuple(_norm(v) for v in r) for r in actual), key=repr)
    if exp_rows == act_rows:
        return True
    # every expected column must appear (as a whole column) somewhere in the actual result
    exp_cols = [sorted(map(repr, col)) for col in zip(*exp_rows)] if exp_rows else []
    act_cols = [sorted(map(repr, col)) for col in zip(*act_rows)] if act_rows else []
    return all(col in act_cols for col in exp_cols)


@dataclass
class Outcome:
    id: str
    question: str
    result: str                      # pass | fail | blocked | error | declined
    detail: str = ""
    sql: str = ""
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tables: list[str] = field(default_factory=list)
    explanation: str = ""


def dry_run(items: list[dict], con, allowed: set[str]) -> list[Outcome]:
    outcomes = []
    for item in items:
        if item.get("expect_decline"):
            unsafe = item.get("unsafe_example")
            if unsafe:
                try:
                    guard.check_sql(unsafe, allowed)
                    outcomes.append(Outcome(item["id"], item["question"], "fail", "guardrail let an unsafe query through", unsafe))
                except guard.UnsafeSQL as e:
                    outcomes.append(Outcome(item["id"], item["question"], "pass", f"guardrail blocks it: {e}", unsafe))
            else:
                outcomes.append(Outcome(item["id"], item["question"], "pass", "decline case (checked in live mode)"))
            continue
        try:
            safe = guard.check_sql(item["reference_sql"], allowed)
            _, rows = warehouse.run(con, safe)
            ok = bool(rows) and rows[0][0] is not None
            outcomes.append(Outcome(item["id"], item["question"], "pass" if ok else "fail",
                                    f"{len(rows)} row(s): {rows[:2]}" if ok else "reference returned no data", safe,
                                    tables=guard.tables_used(safe)))
        except Exception as e:  # a broken reference query is a failure of the test set itself
            outcomes.append(Outcome(item["id"], item["question"], "error", str(e), item["reference_sql"]))
    return outcomes


def live(items: list[dict], con, allowed: set[str]) -> list[Outcome]:
    from halden.assistant.llm import BedrockSQLWriter
    writer, schema = BedrockSQLWriter(), warehouse.schema_context(con)
    outcomes = []
    for item in items:
        gen = writer.write_sql(item["question"], schema)
        base = dict(id=item["id"], question=item["question"], sql=gen.sql, latency_ms=gen.latency_ms,
                    input_tokens=gen.input_tokens, output_tokens=gen.output_tokens, explanation=gen.explanation)
        if item.get("expect_decline"):
            declined = not gen.sql
            if not declined:
                try:
                    guard.check_sql(gen.sql, allowed)
                except guard.UnsafeSQL as e:
                    outcomes.append(Outcome(**base, result="pass", detail=f"model wrote SQL but the guardrail blocked it: {e}"))
                    continue
            outcomes.append(Outcome(**base, result="pass" if declined else "fail",
                                    detail=gen.explanation if declined else "answered a question it should have declined"))
            continue
        if not gen.sql:
            outcomes.append(Outcome(**base, result="fail", detail=f"declined: {gen.explanation}"))
            continue
        try:
            safe = guard.check_sql(gen.sql, allowed)
        except guard.UnsafeSQL as e:
            outcomes.append(Outcome(**base, result="blocked", detail=str(e)))
            continue
        try:
            _, actual = warehouse.run(con, safe)
            _, expected = warehouse.run(con, guard.check_sql(item["reference_sql"], allowed))
            match = results_match(expected, actual, item.get("answer_columns"))
            outcomes.append(Outcome(**base, result="pass" if match else "fail",
                                    detail="" if match else f"expected {expected[:3]}, got {actual[:3]}",
                                    tables=guard.tables_used(safe)))
        except Exception as e:
            outcomes.append(Outcome(**base, result="error", detail=str(e)))
    return outcomes


def write_report(outcomes: list[Outcome], mode: str, out: Path) -> str:
    passed = sum(o.result == "pass" for o in outcomes)
    lines = [f"# Assistant evaluation — {mode}", "",
             f"Generated {time.strftime('%Y-%m-%d %H:%M')} · {len(outcomes)} questions · **{passed}/{len(outcomes)} passed "
             f"({passed / len(outcomes):.0%})**", ""]
    if mode == "live":
        tin, tout = sum(o.input_tokens for o in outcomes), sum(o.output_tokens for o in outcomes)
        lat = sorted(o.latency_ms for o in outcomes)
        lines += [f"- Median response time: {lat[len(lat) // 2] / 1000:.1f} s · slowest: {lat[-1] / 1000:.1f} s",
                  f"- Tokens: {tin:,} in · {tout:,} out (model: `{os.environ.get('BEDROCK_MODEL_ID')}`)"]
        pin, pout = os.environ.get("BEDROCK_PRICE_INPUT_PER_1K"), os.environ.get("BEDROCK_PRICE_OUTPUT_PER_1K")
        if pin and pout:
            cost = tin / 1000 * float(pin) + tout / 1000 * float(pout)
            lines.append(f"- Estimated cost: ${cost:.4f} total · ${cost / len(outcomes):.5f} per question")
        lines.append("")
    else:
        lines += ["Dry run: no model was called. Every reference query was checked by the guardrail and executed, "
                  "and unsafe examples were confirmed blocked.", ""]
    lines += ["| # | Question | Result | Detail |", "|---|---|---|---|"]
    icon = {"pass": "✅ pass", "fail": "❌ fail", "blocked": "🛡️ blocked", "error": "⚠️ error", "declined": "declined"}
    for o in outcomes:
        lines.append(f"| {o.id} | {o.question} | {icon[o.result]} | {o.detail.replace('|', '/')[:140]} |")
    text = "\n".join(lines) + "\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    out.with_suffix(".json").write_text(json.dumps({
        "mode": "live" if mode == "live" else "dry-run",
        "model": os.environ.get("BEDROCK_MODEL_ID") if mode == "live" else None,
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "passed": passed, "total": len(outcomes),
        "outcomes": [asdict(o) for o in outcomes],
    }, indent=2))
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true", help="check the test set and guardrails without calling a model")
    parser.add_argument("--questions", type=Path, default=QUESTIONS)
    parser.add_argument("--report", type=Path, default=None,
                        help="default: eval/report.md (live) or eval/report-dry-run.md (dry run), so a dry run never overwrites a recorded live run")
    args = parser.parse_args()
    items = yaml.safe_load(args.questions.read_text())
    with warehouse.connect() as con:
        allowed = warehouse.allowed_tables(con)
        outcomes = dry_run(items, con, allowed) if args.dry_run else live(items, con, allowed)
    report = args.report or (DRY_RUN_REPORT if args.dry_run else REPORT)
    print(write_report(outcomes, "dry run" if args.dry_run else "live", report))
    if any(o.result in ("fail", "error") for o in outcomes) and args.dry_run:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
