"""Checks the Bedrock request against the real API definition (botocore Stubber) — no network, no AWS account."""
import boto3
from botocore.stub import ANY, Stubber

from halden.assistant.llm import TOOL, BedrockSQLWriter


def test_converse_request_shape_and_response_parsing(monkeypatch):
    monkeypatch.setenv("BEDROCK_MODEL_ID", "example.model-id")
    writer = BedrockSQLWriter(region="us-east-1")
    writer.client = boto3.client("bedrock-runtime", region_name="us-east-1",
                                 aws_access_key_id="test", aws_secret_access_key="test")
    response = {
        "output": {"message": {"role": "assistant", "content": [
            {"toolUse": {"toolUseId": "t1", "name": "submit_query",
                         "input": {"sql": "select 1", "explanation": "Counts things."}}}]}},
        "stopReason": "tool_use",
        "usage": {"inputTokens": 1200, "outputTokens": 40, "totalTokens": 1240},
        "metrics": {"latencyMs": 850},
    }
    expected = {
        "modelId": "example.model-id",
        "system": ANY,
        "messages": [{"role": "user", "content": [{"text": "How many orders?"}]}],
        "inferenceConfig": {"maxTokens": 1024, "temperature": 0},
        "toolConfig": {"tools": [TOOL], "toolChoice": {"tool": {"name": "submit_query"}}},
    }
    with Stubber(writer.client) as stub:
        stub.add_response("converse", response, expected)  # Stubber validates params against the service model
        gen = writer.write_sql("How many orders?", schema="prod.fct_orders: …")
        stub.assert_no_pending_responses()
    assert (gen.sql, gen.explanation, gen.input_tokens, gen.output_tokens, gen.latency_ms) == \
        ("select 1", "Counts things.", 1200, 40, 850)
