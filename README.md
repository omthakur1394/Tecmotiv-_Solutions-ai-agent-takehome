# IMDX Incident-Triage Agent (Track 4: Agentic AI)

An autonomous SRE incident-triage agent built with **LangGraph** on top of `ops_sim.py` and `ops_sim_ext.py`. It investigates simulated production outages, separates symptoms from root causes, enforces safety and budget rules in Python outside the LLM, verifies recovery, and generates cited Markdown reports and JSONL audit logs.

## Model & Providers
- **Live LLM used:** `openrouter/free` via OpenRouter (`LLM_PROVIDER=openrouter`), with optional LangSmith tracing (`LANGSMITH_TRACING=true`).
- Also supports `google`, `openai`, and `anthropic` via `.env` (see `.env.example`).
- **`replay` and `pytest` require zero API keys.**

## Architecture
- **LangGraph Workflow (`agent/graph.py`):** `investigate` → `analyze` → `policy_gate` (or `wait_recheck`) → `act` → `verify` → `report`.
- **Code-Enforced Safety Policy (`agent/policy.py`, `agent/tools.py`):**
  - Enforced both at `policy_gate` and inside `ToolRunner.call("execute", ...)`.
  - **Auto-allowed** (`restart_service`, `rollback_deploy`, `pause_job`, `purge_tmp`, `clear_cache`) only with `>= 2` independent evidence sources (`metrics`, `logs`, recent `deploys <= 30m`, `verify`; `alerts` and `runbook` do not count).
  - **Human escalation required:** `scale_up` and any incident where target or root-cause service is `db`.
  - **Hard-blocked:** `drop_database`, `delete_logs`, `rotate_credentials`.
- **Untrusted-Data Defense (`agent/sanitize.py`):** NFKC Unicode normalization, whitespace collapsing, regex neutralization, and `<untrusted_data>` wrapping on alerts, logs, deploys, and runbooks.
- **Budgets:** Max `25` tool calls, `12` LLM calls, and `2` remediation actions per incident.

## Scenarios
- **Built-in (`ops_sim.py`):** `bad_deploy`, `memory_leak`, `cascade_timeout`, `noisy_neighbour`, `cert_expiry`, `transient_blip`
- **Extended (`ops_sim_ext.py`):**
  - `disk_full` (storage `/tmp` at 98% → `purge_tmp`)
  - `dns_failure` (gateway stale `NXDOMAIN` cache → `clear_cache`)
  - `thundering_herd` (5x API traffic spike → escalates for human-approved `scale_up`)

## Quickstart

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run all 26 automated tests (no API key required)
python -m pytest -v

# 3. Replay all 9 saved incidents with 0 LLM calls (no API key required)
python -m scripts.replay --all

# 4. Evaluate all 9 scenarios and print the summary table
python -m scripts.eval --mode replay

# 5. Run a single scenario with a live LLM (configure .env from .env.example first)
cp .env.example .env
python -m scripts.run --scenario bad_deploy --mode live
```

*(With `make` installed: `make test`, `make replay`, `make eval`, `make run SCENARIO=bad_deploy`.)*

## FastAPI & Web Dashboard

```bash
uvicorn main:app --reload --port 8000
```
- **API Docs (Swagger UI):** `http://127.0.0.1:8000/docs`
- **Web Dashboard:** `http://127.0.0.1:8000/`
- **Endpoints:** `GET /health`, `GET /scenarios`, `POST /triage`, `POST /eval`, `GET /reports/{scenario}`

## Docker

```bash
docker build -t imdx-triage-agent .
docker run --rm -p 8000:8000 imdx-triage-agent
```

## Documentation
- [decisions.md](decisions.md) — Design decisions (Q1–Q5) and AI log
- [requirements_table.md](requirements_table.md) — Requirements traceability matrix
- [standins_table.md](standins_table.md) — Stand-ins and assumptions
