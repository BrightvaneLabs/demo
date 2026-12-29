# One-command pipeline. Each step can also be run on its own.
.PHONY: all data ingest build freshness test dashboard eval-dry eval ci clean

all: data ingest build dashboard eval-dry   ## generate data → load → dbt build → dashboard → AI test set

data:        ## generate 12 months of fictional source data into data/landing
	uv run python -m halden.generate

ingest:      ## load landing files into the warehouse raw schema
	uv run python -m halden.ingest

build:       ## dbt: staging + marts + all data tests
	cd dbt && uv run dbt build --profiles-dir .

freshness:   ## dbt source freshness checks
	cd dbt && uv run dbt source freshness --profiles-dir .

test:        ## Python unit tests
	uv run pytest -q

dashboard:   ## static dashboard → dashboard/index.html
	uv run python -m halden.dashboard

eval-dry:    ## check the AI test set and guardrails (no model call)
	uv run python -m halden.assistant.evaluate --dry-run

eval:        ## score the assistant live on Amazon Bedrock (needs BEDROCK_MODEL_ID + AWS credentials)
	uv run python -m halden.assistant.evaluate

ci: data ingest build freshness test dashboard eval-dry   ## everything CI runs on every push

clean:
	rm -rf data dbt/target dbt/logs eval/report-dry-run.md eval/report-dry-run.json
