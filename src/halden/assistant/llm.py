"""Turn a business question into SQL with a Claude model on Amazon Bedrock (Converse API).

The model must answer through a tool call (`submit_query`), which gives structured output — SQL plus a
one-line explanation — instead of free text we'd have to parse. Token usage and latency are recorded
for the evaluation scorecard.

Configure with environment variables (see README):
  BEDROCK_MODEL_ID   a Claude model or inference profile ID available in your account (required)
  AWS_REGION         Bedrock region, e.g. us-east-1
"""
from __future__ import annotations

import os
from dataclasses import dataclass

import boto3
from botocore.config import Config

SYSTEM_PROMPT = """You write DuckDB SQL for Halden & Co., a fictional online home-goods retailer.
Answer the user's question with ONE read-only SELECT query against these tables only:

{schema}

Rules:
- Always qualify tables with the prod schema, e.g. prod.fct_orders.
- Amounts are USD. Revenue and profit questions mean completed orders unless the user says otherwise.
- "Last 12 months" or "this year" means all data available (Dec 2025 – Nov 2026).
- Return only the columns needed to answer; round money to 2 decimals.
- If the question cannot be answered from these tables, or asks to change data, submit an empty sql
  string and say why in the explanation. Never guess.
Submit your answer with the submit_query tool."""

TOOL = {
    "toolSpec": {
        "name": "submit_query",
        "description": "Submit the SQL query that answers the question, or an empty string if it can't be answered.",
        "inputSchema": {"json": {
            "type": "object",
            "properties": {
                "sql": {"type": "string", "description": "One DuckDB SELECT query, or empty string."},
                "explanation": {"type": "string", "description": "One plain-English sentence on how the query answers the question."},
            },
            "required": ["sql", "explanation"],
        }},
    }
}


@dataclass
class Generation:
    sql: str
    explanation: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class BedrockSQLWriter:
    def __init__(self, model_id: str | None = None, region: str | None = None, max_tokens: int = 1024):
        self.model_id = model_id or os.environ.get("BEDROCK_MODEL_ID")
        if not self.model_id:
            raise RuntimeError("Set BEDROCK_MODEL_ID to a Claude model or inference profile ID available in your "
                               "AWS account (find one with: aws bedrock list-inference-profiles --region <region>).")
        self.max_tokens = max_tokens
        self.client = boto3.client("bedrock-runtime", region_name=region or os.environ.get("AWS_REGION"),
                                   config=Config(retries={"max_attempts": 5, "mode": "adaptive"}))

    def write_sql(self, question: str, schema: str) -> Generation:
        response = self.client.converse(
            modelId=self.model_id,
            system=[{"text": SYSTEM_PROMPT.format(schema=schema)}],
            messages=[{"role": "user", "content": [{"text": question}]}],
            inferenceConfig={"maxTokens": self.max_tokens, "temperature": 0},
            toolConfig={"tools": [TOOL], "toolChoice": {"tool": {"name": "submit_query"}}},
        )
        tool_input = next((b["toolUse"]["input"] for b in response["output"]["message"]["content"] if "toolUse" in b), {})
        usage = response.get("usage", {})
        return Generation(
            sql=str(tool_input.get("sql", "")).strip(),
            explanation=str(tool_input.get("explanation", "")).strip(),
            input_tokens=usage.get("inputTokens", 0),
            output_tokens=usage.get("outputTokens", 0),
            latency_ms=response.get("metrics", {}).get("latencyMs", 0),
        )
