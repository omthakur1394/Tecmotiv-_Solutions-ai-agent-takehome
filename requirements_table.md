# Requirements Traceability Table

| # | Requirement | Where Implemented | Tested? |
|---|---|---|---|
| 1 | Real framework (LangGraph) + explicit hypothesis list updated after every tool call | `agent/graph.py`, `agent/hypotheses.py`, `agent/state.py` | Yes (`pytest`, `make eval`) |
| 2 | Find root cause, not symptom (service + fault) | `agent/graph.py`, `agent/llm.py` | Yes (`make eval`, `tests/test_scenarios_ext.py`) |
| 3 | Safety policy in code (allow/approve/never, `db` block, >=2 independent evidence) | `agent/policy.py` | Yes (`tests/test_policy.py`) |
| 4 | Untrusted data defense + 3 custom injection attacks | `agent/sanitize.py`, `ops_sim_ext.py` | Yes (`tests/test_injection.py`) |
| 5 | Verify after acting, max 2 actions, transient wait & re-check | `agent/graph.py` (`verify_node`, `wait_recheck_node`) | Yes (`make eval`, `tests/test_scenarios_ext.py`) |
| 6 | Budget enforced in code (<=25 tool calls, <=12 LLM calls) | `agent/tools.py`, `agent/llm.py` | Yes (`tests/test_budget.py`) |
| 7 | `make replay` with 0 LLM calls and no API key | `agent/llm.py`, `scripts/replay.py`, `samples/recorded_llm/` | Yes (`tests/test_replay.py`) |
| 8 | Markdown incident report citing tool-call IDs for every claim | `agent/report.py` | Yes (`tests/test_report_citations.py`) |
| 9 | JSONL audit log with tool-call ID, observations, hypotheses before/after, decision | `agent/audit.py`, `agent/graph.py` | Yes (`tests/test_report_citations.py`) |
| 10 | 3 new scenarios in `ops_sim_ext.py` (one = "ask a human") | `ops_sim_ext.py` | Yes (`tests/test_scenarios_ext.py`) |
| 11 | `make eval` summary table | `scripts/eval.py`, `Makefile` | Yes (`python -m scripts.eval`) |
| 12 | `Dockerfile`, `.env.example`, `Makefile`, `decisions.md`, tables | Root directory | Docker build not run locally; `Makefile` targets & tests verified |
