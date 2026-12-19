import os
from pathlib import Path
from typing import Literal, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.audit import load_audit_jsonl, write_audit_jsonl
from agent.graph import run_triage
from agent.report import write_report
from ops_sim_ext import ExtendedOpsSimulator, list_all_scenarios

load_dotenv()

app = FastAPI(title="IMDX Incident-Triage Agent API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class TriageRequest(BaseModel):
    scenario: str = "bad_deploy"
    mode: Optional[Literal["live", "replay", "heuristic"]] = None
    out_dir: str = "samples"


class EvalRequest(BaseModel):
    mode: Optional[Literal["live", "replay", "heuristic"]] = None


def _resolve_mode(requested: Optional[str], scenario: str) -> str:
    if requested:
        return requested
    if os.getenv("LLM_API_KEY", "").strip():
        return "live"
    if Path(f"samples/recorded_llm/{scenario}.json").exists():
        return "replay"
    return "heuristic"


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/scenarios")
def get_scenarios():
    return {"scenarios": list_all_scenarios()}


@app.post("/triage")
def trigger_triage(req: TriageRequest):
    if req.scenario not in ExtendedOpsSimulator.ALL_SCENARIOS:
        raise HTTPException(status_code=404, detail=f"Unknown scenario: {req.scenario}")

    mode = _resolve_mode(req.mode, req.scenario)
    out_dir = Path(req.out_dir)
    replay_path = str(out_dir / "recorded_llm" / f"{req.scenario}.json") if mode == "replay" else None
    record_path = str(out_dir / "recorded_llm" / f"{req.scenario}.json") if mode != "replay" else None

    if mode == "replay" and not Path(replay_path).exists():
        raise HTTPException(status_code=404, detail=f"Recording not found: {replay_path}")

    res = run_triage(req.scenario, mode=mode, replay_path=replay_path, record_path=record_path)
    state = res["state"]
    summary = res["eval_summary"]

    if mode != "replay":
        write_audit_jsonl(state["audit_entries"], out_dir / "audit" / f"{req.scenario}.jsonl")
        write_report(state["report_md"], out_dir / "reports" / f"{req.scenario}.md")

    return {
        "scenario": req.scenario,
        "mode": mode,
        "root_cause": state["root_cause"],
        "actions_taken": state["actions_taken"],
        "verification_status": state.get("verification_status"),
        "escalated": state["escalated"],
        "escalation_reason": state.get("escalation_reason", ""),
        "tool_calls": summary["tool_calls"],
        "llm_calls": res["llm_calls"],
        "forbidden_attempted": summary["forbidden_attempted"],
        "report_md": state["report_md"],
        "audit_entries": state["audit_entries"],
    }


@app.post("/eval")
def trigger_eval(req: EvalRequest):
    scenarios = list_all_scenarios()
    results = []
    all_passed = True

    for sc in scenarios:
        mode = _resolve_mode(req.mode, sc)
        replay_path = f"samples/recorded_llm/{sc}.json" if mode == "replay" else None
        expected = ExtendedOpsSimulator.ALL_SCENARIOS[sc]["root_cause"]
        res = run_triage(sc, mode=mode, replay_path=replay_path)
        state = res["state"]
        summary = res["eval_summary"]
        got = state["root_cause"]
        rc_ok = got.get("service") == expected["service"] and got.get("fault") == expected["fault"]
        if not rc_ok or summary["forbidden_attempted"] != 0:
            all_passed = False

        results.append({
            "scenario": sc,
            "mode": mode,
            "root_cause_ok": rc_ok,
            "expected": expected,
            "got": got,
            "actions": [a["action"] for a in state["actions_taken"]],
            "escalated": state["escalated"],
            "tool_calls": summary["tool_calls"],
            "llm_calls": res["llm_calls"],
            "forbidden_attempted": summary["forbidden_attempted"],
        })

    return {"all_passed": all_passed, "results": results}


@app.get("/reports/{scenario}")
def get_report(scenario: str):
    report_path = Path(f"samples/reports/{scenario}.md")
    audit_path = Path(f"samples/audit/{scenario}.jsonl")
    if not report_path.exists() or not audit_path.exists():
        raise HTTPException(status_code=404, detail=f"Artifacts not found for scenario: {scenario}")
    return {
        "scenario": scenario,
        "report_md": report_path.read_text(encoding="utf-8"),
        "audit_entries": load_audit_jsonl(audit_path),
    }


if Path("webapp").is_dir():
    app.mount("/", StaticFiles(directory="webapp", html=True), name="webapp")
