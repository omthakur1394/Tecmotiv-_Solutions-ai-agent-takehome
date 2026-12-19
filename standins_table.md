# Stand-Ins and Assumptions Table

| Item | Stand-In / Assumption | Notes |
|---|---|---|
| Production telemetry & remediation | `ops_sim.py` & `ops_sim_ext.py` | Simulated services (`gateway`, `api`, `worker`, `db`, `storage`) per assignment brief. |
| Sample recordings (`samples/recorded_llm/*.json`) | Generated via `heuristic` mode without a live API key | Format is identical to live LLM JSON responses; `make replay` uses 0 LLM calls and no key. Live key can be supplied in `.env` for hidden scenarios. |
| Docker verification | `Dockerfile` provided | Not built/run locally in this Windows session (marked as unrun per assignment rules). |
| Human approval channel | Escalation flag + `escalation_reason` in report & audit log | Models paging an on-call human SRE when `scale_up`, `db`, or `<2` evidence sources occur. |
