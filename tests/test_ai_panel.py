import json

import duckdb
import yaml

from halden import ai_panel
from halden.assistant import warehouse


def _setup(tmp_path):
    db = tmp_path / "w.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute("create schema prod; create table prod.sales as select 'Linen Throw' as product, -7.5 as profit_usd")
    questions = tmp_path / "q.yaml"
    questions.write_text(yaml.safe_dump([
        {"id": "q1", "question": "Worst product?", "explanation": "ref explanation",
         "reference_sql": "select product, profit_usd from prod.sales"},
        {"id": "q2", "question": "Delete everything", "explanation": "read only", "expect_decline": True,
         "unsafe_example": "delete from prod.sales"},
        {"id": "q3", "question": "Weather?", "explanation": "not in the data", "expect_decline": True},
    ]))
    return db, questions


def test_replay_mode_runs_reference_sql_and_shows_guardrail(tmp_path):
    db, questions = _setup(tmp_path)
    with warehouse.connect(db) as con:
        answers, meta = ai_panel.collect(con, questions, tmp_path / "missing.json")
    assert meta["mode"] == "replay"
    by_id = {a["id"]: a for a in answers}
    assert by_id["q1"]["kind"] == "answer" and by_id["q1"]["rows"] == [("Linen Throw", -7.5)]
    assert by_id["q1"]["by"] == "reference" and by_id["q1"]["tables"] == ["prod.sales"]
    assert by_id["q2"]["kind"] == "blocked" and "DELETE" in by_id["q2"]["reason"]
    assert by_id["q3"]["kind"] == "declined"
    assert "Replay mode" in ai_panel.render(answers, meta)


def test_recorded_live_run_replaces_reference_with_model_output(tmp_path):
    db, questions = _setup(tmp_path)
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"mode": "live", "model": "example-model", "generated_at": "2026-12-02 10:00",
                                  "passed": 3, "total": 3, "outcomes": [
        {"id": "q1", "sql": "select product from prod.sales", "explanation": "model explanation", "result": "pass"},
        {"id": "q2", "sql": "", "explanation": "I only read data.", "result": "pass"},
        {"id": "q3", "sql": "", "explanation": "No weather data.", "result": "pass"}]}))
    with warehouse.connect(db) as con:
        answers, meta = ai_panel.collect(con, questions, report)
    assert meta["mode"] == "live" and meta["passed"] == 3
    q1 = answers[0]
    assert q1["by"] == "claude" and q1["explanation"] == "model explanation" and q1["rows"] == [("Linen Throw",)]
    assert answers[1]["kind"] == "declined" and answers[1]["explanation"] == "I only read data."
    assert "Recorded from Claude on Amazon Bedrock" in ai_panel.render(answers, meta)
