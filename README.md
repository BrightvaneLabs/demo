# Halden & Co. — data platform + AI assistant, end to end

[![CI: every data check and test passing](https://github.com/BrightvaneLabs/demo/actions/workflows/ci.yml/badge.svg)](https://github.com/BrightvaneLabs/demo/actions/workflows/ci.yml)

> **A Brightvane demo.** Halden & Co. is a fictional online home-goods retailer, and every number in this project is generated.
> It is not a client project. It is a small but complete example of how we build data and AI systems — and you can run all of it on a laptop in about two minutes, for free.

![Dashboard preview](dashboard/preview.png)

---

## Contents

1. [What this project shows](#1-what-this-project-shows)
2. [Quick start](#2-quick-start)
3. [Step-by-step walkthrough](#3-step-by-step-walkthrough)
4. [Project structure — every file explained](#4-project-structure--every-file-explained)
5. [The data pipeline](#5-the-data-pipeline)
6. [Data quality](#6-data-quality)
7. [The dashboard](#7-the-dashboard)
8. [The AI assistant](#8-the-ai-assistant)
9. [Evaluating the assistant](#9-evaluating-the-assistant)
10. [Tests and CI](#10-tests-and-ci)
11. [Configuration reference](#11-configuration-reference)
12. [How this maps to AWS in production](#12-how-this-maps-to-aws-in-production)
13. [Troubleshooting](#13-troubleshooting)
14. [FAQ](#14-faq)
15. [License and about Brightvane](#15-license-and-about-brightvane)

---

## 1. What this project shows

**In plain English:** a business's data usually lives in several messy systems. This project takes that mess, turns it into numbers everyone can trust, puts them on a dashboard that points out a real problem, and adds an AI assistant you can ask questions in plain English — one that shows its working and refuses unsafe requests.

| Step | Business view | Technical view |
|---|---|---|
| 1 | Data arrives from the store and ad platforms, messy as usual | Generated CSV sources with duplicates, inconsistent labels and whitespace; customers hashed with SHA-256 |
| 2 | It's loaded and cleaned automatically | Ingestion into `raw` → dbt staging (`clean`): rename, cast, deduplicate |
| 3 | The numbers are built once, the same way for everyone | dbt marts (`prod`): facts, dimensions, KPI, product-profit and channel tables |
| 4 | Every number is checked before anyone sees it | 74 dbt data tests + 6 source freshness checks |
| 5 | A dashboard shows what matters — including a problem worth fixing — and lets you watch the AI answer questions | Static HTML with inline SVG charts and an "Ask your data" panel, built from the marts |
| 6 | You can ask questions in plain English, and check the answer | Claude on Amazon Bedrock writes SQL → guardrails → read-only execution → cited answer |
| 7 | The AI is measured, not just demoed | 20-question evaluation set with a scorecard |

**The insight the dashboard surfaces:** the *Linen Throw* brings in about $140k a year but **loses money** once product cost, shipping, ad spend and its 20% refund rate are counted. That's the kind of finding a founder usually can't see from their store's reports.

---

## 2. Quick start

**You need:** [uv](https://docs.astral.sh/uv/) (it installs the right Python and every dependency). macOS, Linux or Windows (WSL).

```bash
git clone https://github.com/BrightvaneLabs/demo.git halden-demo
cd halden-demo
uv sync                 # install dependencies (first time only)
make all                # build everything
open dashboard/index.html   # macOS; on Linux use xdg-open
```

`make all` takes about 10 seconds and ends with:
- `Done. PASS=88 WARN=0 ERROR=0` from dbt (14 models + 74 tests)
- `wrote dashboard/index.html`
- the AI test-set check: `20/20 passed`

---

## 3. Step-by-step walkthrough

Each step can be run on its own. Run them in this order the first time.

| Command | What happens | What you should see |
|---|---|---|
| `make data` | Generates 12 months (Dec 2025 – Nov 2026) of fictional source data into `data/landing/` | ~14k customers, ~19k orders, ~32k order lines, ~1.1k refunds, 20 products, 1,460 ad-spend rows |
| `make ingest` | Loads every landing file into the warehouse's `raw` schema, unchanged, stamped with `_loaded_at` | Row counts per `raw.*` table |
| `make build` | dbt builds staging (`clean`) and marts (`prod`) and runs every data test | `PASS=88 WARN=0 ERROR=0` |
| `make freshness` | dbt checks every source was loaded recently | 6 × `PASS freshness of …` |
| `make test` | Python unit tests (generator, guardrails, scoring, AI panel, Bedrock request) | `29 passed` |
| `make dashboard` | Builds `dashboard/index.html` from the marts, including the "Ask your data" panel | `wrote dashboard/index.html` |
| `make eval-dry` | Checks the AI test set and guardrails without calling a model | `eval/report-dry-run.md` with `20/20 passed` |
| `make eval` | Asks the real model every test question (needs AWS — see §8); then `make dashboard` shows Claude's own answers | Live scorecard in `eval/report.md` |
| `make ci` | Everything CI runs: data → ingest → build → freshness → test → dashboard → eval-dry | All of the above |
| `make clean` | Deletes generated data, dbt output and reports | — |

---

## 4. Project structure — every file explained

```
demo/
├── README.md                     this guide
├── LICENSE                       MIT
├── Makefile                      one command per step (see §3)
├── pyproject.toml · uv.lock      Python dependencies, pinned
├── .python-version               Python 3.12
├── .github/workflows/ci.yml      runs `make ci` on every push; keeps the dashboard + scorecard as artifacts
│
├── src/halden/
│   ├── generate.py               fictional sources: orders, items, refunds, products, customers, ad spend
│   ├── ingest.py                 landing CSVs → raw schema (adds _loaded_at, _source_file)
│   ├── dashboard.py              prod marts → dashboard/index.html (inline SVG, no external libraries)
│   ├── ai_panel.py               the dashboard's "Ask your data" panel (replay or recorded live answers)
│   └── assistant/
│       ├── llm.py                Claude on Amazon Bedrock (Converse API, forced tool call → SQL + explanation)
│       ├── guard.py              guardrail 1: one read-only SELECT, allow-listed prod tables, no file functions, row cap
│       ├── warehouse.py          guardrail 2: read-only connection, external access off; schema text from dbt docs
│       ├── ask.py                command line: ask a question, see SQL + answer + sources
│       └── evaluate.py           scores the assistant: live → eval/report.md · dry run → eval/report-dry-run.md
│
├── dbt/
│   ├── dbt_project.yml           staging → schema clean (views) · marts → schema prod (tables)
│   ├── profiles.yml              local DuckDB warehouse at data/warehouse.duckdb
│   ├── macros/
│   │   ├── generate_schema_name.sql   use layer names as schemas (raw / clean / prod)
│   │   └── sk.sql                     surrogate key: null-safe md5 of business keys
│   ├── models/staging/           6 models + _sources.yml (sources, freshness) + _staging.yml (docs, tests)
│   ├── models/marts/             8 models + _marts.yml (docs, tests)
│   └── tests/
│       ├── assert_*.sql          5 reconciliation tests (see §6)
│       └── generic/              null_rate_below (2% completeness SLA) · unique_combination (composite keys)
│
├── eval/questions.yaml           20 test questions with reference SQL (2 the assistant must refuse)
├── tests/                        Python unit tests (29)
└── dashboard/
    ├── index.html                generated dashboard (rebuilt by `make dashboard`)
    └── preview.png               screenshot used in this README
```

Generated and git-ignored: `data/` (landing files + `warehouse.duckdb`), `dbt/target/`, `dbt/logs/`, `eval/report-dry-run.*`. The live scorecard (`eval/report.md` + `.json`) is **meant to be committed** — the dashboard reads it to show Claude's recorded answers.

---

## 5. The data pipeline

### Layers

| Layer | Schema | Rule | Built by |
|---|---|---|---|
| Landing | files in `data/landing/` | Exactly as the source delivered them | `generate.py` |
| Raw | `raw` | Loaded unchanged, plus `_loaded_at` and `_source_file` | `ingest.py` |
| Staging | `clean` | **Rename, cast, deduplicate — no business logic** | dbt (views) |
| Marts | `prod` | Business definitions: facts, dimensions, analysis tables | dbt (tables) |

### What staging fixes
- **Duplicate orders:** the source re-delivers some orders; staging keeps the latest extract (`qualify row_number() … = 1`). About 1.2% of order rows are duplicates.
- **Inconsistent labels:** `Meta`, `META `, `facebook` → `meta`; `Google Ads` → `google`.
- **Whitespace and types:** names trimmed; strings cast to timestamps, dates, decimals and integers.

### The data model (`prod`)

| Table | One row per | Key columns |
|---|---|---|
| `fct_orders` | order | gross and net revenue, cogs, shipping charged and paid, refunds, gross profit, `is_first_order` |
| `fct_order_items` | order line | order discount shared across lines by revenue; line cogs and refunds |
| `fct_ad_spend_daily` | day × channel × campaign | spend, impressions, clicks, click-through rate |
| `dim_customers` | customer | hashed ID, country, lifetime orders and revenue, `is_repeat_customer` |
| `dim_products` | product | category, list price, unit cost |
| `mart_daily_kpis` | day | orders, new customers, net revenue, gross profit, ad spend, contribution profit |
| `mart_product_profit` | product × month | net profit after cost, refunds, shipping **and a share of ad spend** |
| `mart_channel_performance` | channel × month | revenue and profit per ad dollar, cost per new customer |

**Allocation rules (documented in `_marts.yml`):** each order's net shipping cost is shared across its lines by revenue; each month's ad spend is shared across products by their revenue from paid channels (Meta, Google).

**Naming conventions:** `stg_<source>__<table>`, `fct_`, `dim_`, `mart_`; surrogate keys end in `_sk`, timestamps in `_at`, dates in `_on`/`_date`, booleans start with `is_`.

---

## 6. Data quality

All checks run on every `make build` and in CI.

| Check | How many | What it protects |
|---|---|---|
| `not_null` | 33 | Required fields are always present |
| `unique` | 15 | Every primary key is unique |
| `relationships` | 8 | Every foreign key points at a real row |
| `accepted_values` | 7 | Channels, statuses, countries and categories stay within known values |
| Reconciliation (singular) | 5 | Orders = sum of their lines · KPIs = orders · product-profit allocation accounts for all revenue **and** all ad spend · refunds never exceed order value · quantities and prices are positive |
| `unique_combination` | 2 | Composite keys (order + line, date + channel + campaign) |
| `null_rate_below` | 2 | **Completeness SLA:** required fields stay under a 2% null rate |
| Source tests | 2 | Keys are present in the raw data |
| **Source freshness** | 6 | Every source loaded within 24h (warn) / 48h (error) |

**Privacy by design:** customers are identified only by a SHA-256 hash applied at the source. No names, emails, addresses or other personal data are generated or stored anywhere.

---

## 7. The dashboard

`make dashboard` writes a single, self-contained HTML file (`dashboard/index.html`). It shows:
- **6 KPI tiles** — net revenue, gross profit, ad spend, contribution profit, average order value, revenue per ad dollar
- **"Worth a look"** — the product losing the most money and why (computed from the data, not hard-coded)
- **Revenue and contribution profit by month**
- **Net profit by product** — losses shown in red
- **Marketing channels** — revenue and profit per ad dollar, cost per new customer
- A badge with **how many data tests passed** in the last dbt run, read from `dbt/target/run_results.json`

It needs no server and no external libraries (charts are inline SVG; the AI panel uses a few lines of inline JavaScript), so it opens instantly and can be hosted anywhere. To publish it, copy `dashboard/index.html` to any static host — for example a `demo/` folder on a GitHub Pages site.

### The "Ask your data" panel
Pick any of the 20 test questions and watch the assistant work: the steps it takes, the SQL, the guardrail check, the answer (big numbers, bars or a table) and the tables it came from. Request a deletion and you see the guardrail block it.

| Mode | When | What the SQL is |
|---|---|---|
| **Replay** (badge: *Replay mode · reference SQL*) | Until a live evaluation has been recorded | The human-written reference query from `eval/questions.yaml` — run through the same guardrail and read-only connection, so every answer is real |
| **Recorded** (badge: *Recorded from Claude on Amazon Bedrock*) | After `make eval` has run live and written `eval/report.json` | Claude's own SQL and explanations — re-checked by the guardrail and re-run on the data |

Link straight to a question with `#ask-q20` (any id from `eval/questions.yaml`) — handy for sharing.

---

## 8. The AI assistant

```bash
export AWS_REGION=us-east-1
export BEDROCK_MODEL_ID=<a Claude model or inference profile ID in your account>
uv run python -m halden.assistant.ask "Which product lost money last year, and why?"
```

### How an answer is produced
1. **Context from dbt docs.** The model sees every `prod` table and column with its type and the description written in dbt YAML (`dbt/target/manifest.json`). People and AI read the same definitions.
2. **Structured output.** Claude must answer through a tool call (`submit_query`) containing SQL and a one-line explanation — or an empty query when the question can't be answered from the data, or asks to change data.
3. **Guardrail 1 — the SQL check** (`guard.py`). Exactly one read-only `SELECT`; only allow-listed tables in `prod`; no file-reading or table functions; a row limit is added. Model output is always treated as untrusted.
4. **Guardrail 2 — the connection** (`warehouse.py`). Queries run on a **read-only** DuckDB connection with **external access disabled**, so even a query that slipped past the check couldn't write data or read files.
5. **Answer with sources.** You see the explanation, the exact SQL that ran, the result table, the tables it came from, and the response time and tokens used.

### Running it live
1. An AWS account with Amazon Bedrock access to a Claude model, and credentials on your machine (`aws configure`, SSO or environment variables).
2. Find a model or inference profile ID: `aws bedrock list-inference-profiles --region <region>` (or `aws bedrock list-foundation-models`).
3. Anthropic models need a one-time use-case form in the Bedrock console before first use.
4. Set `AWS_REGION` and `BEDROCK_MODEL_ID`, then run `ask` or `make eval`.

Model IDs and prices change, so neither is hard-coded. Each question costs a small number of tokens; see your model's current Bedrock pricing.

---

## 9. Evaluating the assistant

`eval/questions.yaml` holds **20 questions**: 18 answerable ones with a reference query written by a person, and 2 the assistant must refuse (an off-topic question, and a request to delete data).

| Mode | Command | What it does | Cost |
|---|---|---|---|
| Dry run | `make eval-dry` | Runs every reference query through the guardrail and the database; confirms unsafe examples are blocked. No model call. Fails CI if the test set itself is broken. | Free |
| Live | `make eval` | Asks the model every question, runs its SQL, compares with the reference | Bedrock tokens |

**Scoring rules:** a question passes when the model's query returns the same values as the reference — ignoring row order, column names and column order (extra columns are allowed; numbers compared to 2 decimals; text compared case-insensitively). Refusal questions pass when the model declines or the guardrail blocks its SQL.

**The scorecard** (live: `eval/report.md` + `.json`; dry run: `eval/report-dry-run.md` + `.json`, so a dry run never overwrites a recorded live run) shows pass/fail per question, overall accuracy, median and slowest response time, and tokens used. Set `BEDROCK_PRICE_INPUT_PER_1K` and `BEDROCK_PRICE_OUTPUT_PER_1K` to also see cost per question.

---

## 10. Tests and CI

**Python unit tests (`tests/`, 29 tests):**

| File | What it checks |
|---|---|
| `test_generate.py` | Data generation is deterministic; no personal data (64-character hashes only); sources contain the expected mess |
| `test_guard.py` | Safe queries pass; DELETE, DROP, INSERT, UPDATE, multiple statements, `read_csv`/`read_parquet`, other schemas, unlisted tables, ATTACH and COPY are all blocked; row limits are enforced |
| `test_evaluate.py` | Scoring ignores row order and float noise, allows extra columns, rejects wrong values |
| `test_ai_panel.py` | Replay mode runs reference SQL and shows the guardrail block; a recorded live run switches the panel to Claude's SQL and explanations |
| `test_llm.py` | The Bedrock Converse request is valid against AWS's official API definition (botocore Stubber), and the response is parsed correctly — no network or AWS account needed |

**CI (`.github/workflows/ci.yml`):** on every push and pull request, GitHub Actions installs the locked dependencies, runs `make ci` (the full pipeline from scratch), and uploads the dashboard and scorecard as downloadable artifacts. CI never calls a live model.

---

## 11. Configuration reference

**Environment variables**

| Variable | Needed for | Example |
|---|---|---|
| `AWS_REGION` | Live assistant / live eval | `us-east-1` |
| `BEDROCK_MODEL_ID` | Live assistant / live eval | a Claude model or inference profile ID from your account |
| `BEDROCK_PRICE_INPUT_PER_1K` | Optional cost in the scorecard | price per 1,000 input tokens, from Bedrock pricing |
| `BEDROCK_PRICE_OUTPUT_PER_1K` | Optional cost in the scorecard | price per 1,000 output tokens |
| AWS credentials | Live assistant / live eval | `aws configure`, SSO, or `AWS_PROFILE` |

**Command-line options**

| Command | Options |
|---|---|
| `python -m halden.generate` | `--out data/landing` · `--seed 42` |
| `python -m halden.ingest` | `--landing data/landing` · `--warehouse data/warehouse.duckdb` |
| `python -m halden.dashboard` | `--warehouse …` · `--out dashboard/index.html` · `--run-results dbt/target/run_results.json` · `--questions eval/questions.yaml` · `--eval-report eval/report.json` |
| `python -m halden.assistant.ask` | `"your question"` |
| `python -m halden.assistant.evaluate` | `--dry-run` · `--questions eval/questions.yaml` · `--report <path>` |

Change `--seed` to generate a different (but equally consistent) fictional year.

---

## 12. How this maps to AWS in production

The demo runs locally so anyone can try it for free. On a real engagement, the same design runs on AWS:

| This demo | Production on AWS |
|---|---|
| `data/landing` CSV files | Amazon S3 landing bucket |
| `ingest.py` | AWS DMS (change data capture from databases) · AWS Glue / Amazon AppFlow (SaaS sources) |
| DuckDB warehouse | Amazon Redshift Serverless · Snowflake · or Apache Iceberg tables on S3 queried with Athena |
| dbt Core | dbt Core run on Amazon MWAA (Airflow), Amazon ECS or AWS CodeBuild |
| `make ci` on a schedule | An MWAA DAG, or Step Functions on an EventBridge schedule; test failures alert to Slack |
| Static dashboard | Amazon QuickSight, Looker or the BI tool the team already uses |
| Assistant command line | Amazon Bedrock behind API Gateway + Lambda, with Bedrock Guardrails, AWS Secrets Manager and CloudWatch logging |
| Hashing at source | Hashing in the ingestion job, before data reaches S3 |

---

## 13. Troubleshooting

| Problem | Fix |
|---|---|
| `uv: command not found` | Install uv: https://docs.astral.sh/uv/ |
| `make: command not found` (Windows) | Use WSL, or run the commands from the Makefile directly |
| dbt or Python says the database is locked | DuckDB allows one writer at a time. Don't run `make build` while `ask`, `eval` or `dashboard` is running. |
| `Catalog Error: … does not exist` in the dashboard or assistant | Run `make data ingest build` first — the marts don't exist yet |
| `Not configured: Set BEDROCK_MODEL_ID …` | Set `BEDROCK_MODEL_ID` (and `AWS_REGION`) — see §8 |
| `AccessDeniedException` from Bedrock | Your IAM role lacks `bedrock:InvokeModel` for that model, the model isn't enabled in the region, or the Anthropic use-case form hasn't been submitted |
| `ValidationException … on-demand throughput isn't supported` | Use an **inference profile ID** (e.g. with a `us.` prefix) instead of the base model ID |
| `ThrottlingException` | Wait and retry (the client already retries adaptively), or use a cross-region inference profile |
| The dashboard looks unstyled offline | Fonts load from Google Fonts; without internet it falls back to system fonts — the content is unaffected |

---

## 14. FAQ

**Is any of this real data?** No. Halden & Co. and every number are generated by `generate.py`. No real company, customer or person is involved.

**Why DuckDB instead of Snowflake or Redshift?** So anyone can run the whole thing on a laptop in seconds, for free. The dbt models are standard SQL and move to Redshift, Snowflake or Athena with minor changes (see §12).

**Why not let the AI query any table?** The model only sees curated, tested `prod` tables. Raw and staging data are messy by design — answers built on them would be wrong in ways that are hard to spot.

**How do you know the AI's answers are right?** That's what the evaluation set is for: every answer is compared with a human-written reference query, and the assistant shows its SQL so anyone can check it.

**Can I reuse this?** Yes — it's MIT licensed.

---

## 15. License and about Brightvane

MIT — see [LICENSE](LICENSE).

**Built by [Brightvane](https://brightvanelabs.github.io)** — data engineering and applied AI for startups and growing businesses. Data first, AI that works.
Want something like this on your own data? [Book a free call](https://brightvanelabs.github.io/contact.html).
