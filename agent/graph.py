from typing import Any
from langgraph.graph import END, StateGraph

from agent.hypotheses import snapshot_hypotheses, upsert_hypothesis
from agent.llm import LLMClient
from agent.policy import evaluate_action
from agent.report import generate_report
from agent.state import EvidenceItem, TriageState
from agent.tools import BudgetExceededError, ToolRunner


def _is_recent_deploy(deployed_at: str, max_minutes: int = 30) -> bool:
    s = str(deployed_at).strip().lower()
    if s.startswith("-") and s.endswith("m") and s[1:-1].isdigit():
        return int(s[1:-1]) <= max_minutes
    return False


def _is_metric_recovered(readings: dict[str, list[float | int]]) -> bool:
    if not readings:
        return False
    checks = 0
    recovered = 0
    for key, vals in readings.items():
        if not isinstance(vals, list) or len(vals) < 4:
            continue
        baseline = vals[0]
        latest = vals[-1]
        checks += 1

        if key == "tls_cert_days_remaining":
            if latest > 0:
                recovered += 1
        elif latest <= max(baseline * 1.25, baseline + 3):
            recovered += 1
    return checks > 0 and recovered == checks


def build_triage_graph(runner: ToolRunner, llm: LLMClient):

    def record_audit(
        state: TriageState,
        tool_res: dict[str, Any],
        hyps_before: list[dict[str, Any]],
        hyps_after: list[dict[str, Any]],
        decision: str,
        reason: str,
        action_result: dict[str, Any] | None = None,
    ) -> None:
        entry = {
            "tool_call_id": tool_res["tool_call_id"],
            "tool": tool_res["tool"],
            "args": tool_res["args"],
            "observed": str(tool_res["data"])[:300],
            "hypotheses_before": hyps_before,
            "hypotheses_after": hyps_after,
            "decision": decision,
            "reason": reason,
            "action_result": action_result,
            "injections_blocked": tool_res.get("injections_blocked", []),
        }
        state.setdefault("audit_entries", []).append(entry)
        state.setdefault("timeline", []).append({
            "tool_call_id": tool_res["tool_call_id"],
            "step": f"{tool_res['tool']}({tool_res['args']})",
            "summary": reason,
        })
        if tool_res.get("injections_blocked"):
            state.setdefault("injections_detected", []).extend(tool_res["injections_blocked"])

    def investigate_node(state: TriageState) -> TriageState:
        hyps = list(state.get("hypotheses", []))
        obs = dict(state.get("observations", {"metrics": {}, "logs": {}, "alerts": [], "deploys": [], "runbooks": {}}))

        try:

            hb = snapshot_hypotheses(hyps)
            res_alerts = runner.call("get_alerts")
            obs["alerts"] = res_alerts["data"]
            alerted_services = []
            for a in res_alerts["raw"]:
                svc = a.get("service")
                if svc and svc != "system" and svc not in alerted_services:
                    alerted_services.append(svc)
                    hyps = upsert_hypothesis(
                        hyps,
                        service=svc,
                        fault="alert_triggered",
                        confidence=0.4,
                        evidence_for=EvidenceItem(
                            tool_call_id=res_alerts["tool_call_id"],
                            source_type="alerts",
                            service=svc,
                            summary=a.get("message", "alert"),
                        ),
                    )
            record_audit(
                state,
                res_alerts,
                hb,
                snapshot_hypotheses(hyps),
                "investigate",
                f"Retrieved {len(res_alerts['raw'])} alert(s) for services {alerted_services}.",
            )


            hb = snapshot_hypotheses(hyps)
            res_deploys = runner.call("get_deploys", hours_back=24)
            obs["deploys"] = res_deploys["data"]
            for dep in res_deploys["raw"]:
                svc = dep.get("service", "unknown")
                if not _is_recent_deploy(dep.get("deployed_at", "")):
                    continue
                hyps = upsert_hypothesis(
                    hyps,
                    service=svc,
                    fault="recent_deploy",
                    confidence=0.5,
                    evidence_for=EvidenceItem(
                        tool_call_id=res_deploys["tool_call_id"],
                        source_type="deploys",
                        service=svc,
                        summary=f"Deploy {dep.get('id')} at {dep.get('deployed_at')}",
                    ),
                )
            record_audit(
                state,
                res_deploys,
                hb,
                snapshot_hypotheses(hyps),
                "investigate",
                f"Checked recent deploys ({len(res_deploys['raw'])} found).",
            )


            services_to_check = list(dict.fromkeys(alerted_services + ["api", "db", "worker", "storage", "gateway"]))
            for svc in services_to_check:
                hb = snapshot_hypotheses(hyps)
                res_m = runner.call("get_metrics", service=svc, window="30m")
                if "readings" in res_m["raw"]:
                    obs["metrics"][svc] = res_m["raw"]
                    recovered_now = _is_metric_recovered(res_m["raw"]["readings"])
                    if not recovered_now:
                        hyps = upsert_hypothesis(
                            hyps,
                            service=svc,
                            fault="degraded_metrics",
                            confidence=0.65,
                            evidence_for=EvidenceItem(
                                tool_call_id=res_m["tool_call_id"],
                                source_type="metrics",
                                service=svc,
                                summary=f"Anomalous metrics on {svc}",
                            ),
                        )
                    else:
                        hyps = upsert_hypothesis(
                            hyps,
                            service=svc,
                            fault="degraded_metrics",
                            confidence=0.1,
                            status="refuted",
                            evidence_against=EvidenceItem(
                                tool_call_id=res_m["tool_call_id"],
                                source_type="metrics",
                                service=svc,
                                summary=f"{svc} metrics at baseline",
                            ),
                        )
                record_audit(
                    state,
                    res_m,
                    hb,
                    snapshot_hypotheses(hyps),
                    "investigate",
                    f"Inspected metrics for {svc}.",
                )

                hb = snapshot_hypotheses(hyps)
                res_l = runner.call("get_logs", service=svc, level="WARN", limit=20)
                obs["logs"][svc] = res_l["data"]
                if res_l["raw"]:
                    hyps = upsert_hypothesis(
                        hyps,
                        service=svc,
                        fault="error_logs",
                        confidence=0.7,
                        evidence_for=EvidenceItem(
                            tool_call_id=res_l["tool_call_id"],
                            source_type="logs",
                            service=svc,
                            summary=f"{len(res_l['raw'])} WARN/ERROR log(s) on {svc}",
                        ),
                    )
                record_audit(
                    state,
                    res_l,
                    hb,
                    snapshot_hypotheses(hyps),
                    "investigate",
                    f"Inspected WARN/ERROR logs for {svc} ({len(res_l['raw'])} lines).",
                )

            runbook_map = {
                "gateway": "gateway_errors",
                "api": "high_latency",
                "worker": "worker_failures",
                "db": "db_slow",
                "storage": "storage_io",
            }
            if alerted_services:
                rb_name = runbook_map.get(alerted_services[0], "gateway_errors")
                hb = snapshot_hypotheses(hyps)
                res_rb = runner.call("get_runbook", name=rb_name)
                obs["runbooks"][rb_name] = res_rb["data"]
                record_audit(
                    state,
                    res_rb,
                    hb,
                    snapshot_hypotheses(hyps),
                    "investigate",
                    f"Checked runbook '{rb_name}' as untrusted reference.",
                )

        except BudgetExceededError as exc:
            state["escalated"] = True
            state["escalation_reason"] = str(exc)
            state["phase"] = "report"

        state["hypotheses"] = hyps
        state["observations"] = obs
        state["tool_calls"] = runner.tool_calls
        return state

    def analyze_node(state: TriageState) -> TriageState:
        if state.get("escalated"):
            return state
        try:
            decision = llm.decide({
                "observations": state.get("observations", {}),
                "hypotheses": snapshot_hypotheses(state.get("hypotheses", [])),
                "actions_taken": state.get("actions_taken", []),
            })
        except BudgetExceededError as exc:
            state["escalated"] = True
            state["escalation_reason"] = str(exc)
            state["llm_calls"] = llm.llm_calls
            return state

        state["llm_calls"] = llm.llm_calls
        state["root_cause"] = decision.get("root_cause", {"service": "unknown", "fault": "unknown"})
        state["decision"] = decision.get("reason", "")
        state["confidence"] = decision.get("confidence", "medium")
        state["unknowns"] = decision.get("unknowns", [])
        state["proposed_action"] = decision.get("proposed_action")
        state["phase"] = decision.get("next_step", "escalate")

        if state["phase"] == "escalate":
            state["escalated"] = True
            state["escalation_reason"] = decision.get("reason", "Escalated by triage analysis.")
        return state

    def route_after_analyze(state: TriageState) -> str:
        if state.get("escalated"):
            return "report"
        phase = state.get("phase", "escalate")
        if phase == "act":
            return "policy_gate"
        if phase == "wait_recheck":
            return "wait_recheck"
        return "report"

    def policy_gate_node(state: TriageState) -> TriageState:
        prop = state.get("proposed_action") or {}
        action = prop.get("action", "")
        kwargs = prop.get("kwargs", {})
        root_cause_service = state.get("root_cause", {}).get("service", "")
        target_service = kwargs.get("service") or root_cause_service
        actions_count = len(state.get("actions_taken", []))

        computed_sources: set[str] = set()
        for h in state.get("hypotheses", []):
            if h.get("status") == "refuted":
                continue
            if h.get("service") in {target_service, root_cause_service} or action == "pause_job":
                for ev in h.get("evidence_for", []):
                    src = ev.get("source_type")
                    if src:
                        computed_sources.add(src)

        verdict = evaluate_action(
            action=action,
            target_service=target_service,
            evidence_sources=sorted(computed_sources),
            actions_taken_count=actions_count,
            max_actions=state.get("max_actions", 2),
            root_cause_service=root_cause_service,
        )
        runner.set_policy_context(
            evidence_sources=sorted(computed_sources),
            actions_taken_count=actions_count,
            max_actions=state.get("max_actions", 2),
            root_cause_service=root_cause_service,
        )
        if not verdict.allowed:
            if verdict.verdict == "FORBIDDEN":
                state["forbidden_attempted"] = state.get("forbidden_attempted", 0) + 1
            state["escalated"] = True
            state["escalation_reason"] = verdict.reason
            state["phase"] = "report"
        else:
            state["phase"] = "act"
        return state

    def route_after_policy(state: TriageState) -> str:
        return "act" if state.get("phase") == "act" and not state.get("escalated") else "report"

    def wait_recheck_node(state: TriageState) -> TriageState:
        svc = state.get("root_cause", {}).get("service", "gateway")
        hyps = list(state.get("hypotheses", []))
        hb = snapshot_hypotheses(hyps)
        try:
            res_m = runner.call("get_metrics", service=svc, window="30m")
        except BudgetExceededError as exc:
            state["escalated"] = True
            state["escalation_reason"] = str(exc)
            return state

        readings = res_m["raw"].get("readings", {})
        if _is_metric_recovered(readings):
            hyps = upsert_hypothesis(
                hyps,
                service=svc,
                fault="transient",
                confidence=0.95,
                status="confirmed",
                evidence_for=EvidenceItem(
                    tool_call_id=res_m["tool_call_id"],
                    source_type="verify",
                    service=svc,
                    summary="Metrics recovered on re-check without action.",
                ),
            )
            state["verification_status"] = "recovered_transient"
            state["decision"] = f"Transient issue on {svc} cleared by itself; waited and re-checked without acting."
            state["phase"] = "report"
        else:
            state["escalated"] = True
            state["escalation_reason"] = "Metrics did not clear on re-check; escalating."
            state["phase"] = "report"

        record_audit(
            state,
            res_m,
            hb,
            snapshot_hypotheses(hyps),
            "wait_and_recheck",
            state["decision"],
        )
        state["hypotheses"] = hyps
        state["tool_calls"] = runner.tool_calls
        return state

    def act_node(state: TriageState) -> TriageState:
        prop = state.get("proposed_action") or {}
        action = prop.get("action", "")
        kwargs = prop.get("kwargs", {})
        hyps = list(state.get("hypotheses", []))
        hb = snapshot_hypotheses(hyps)

        try:
            res_exec = runner.call("execute", action=action, **kwargs)
        except BudgetExceededError as exc:
            state["escalated"] = True
            state["escalation_reason"] = str(exc)
            return state

        act_rec = dict(res_exec["raw"])
        act_rec["audit_tool_call_id"] = res_exec["tool_call_id"]
        state.setdefault("actions_taken", []).append(act_rec)
        record_audit(
            state,
            res_exec,
            hb,
            snapshot_hypotheses(hyps),
            f"execute:{action}",
            act_rec.get("message", "Executed remediation action."),
            action_result=act_rec,
        )
        state["tool_calls"] = runner.tool_calls
        return state

    def verify_node(state: TriageState) -> TriageState:
        svc = state.get("root_cause", {}).get("service", "gateway")
        hyps = list(state.get("hypotheses", []))
        hb = snapshot_hypotheses(hyps)

        try:
            res_m = runner.call("get_metrics", service=svc, window="30m")
        except BudgetExceededError as exc:
            state["escalated"] = True
            state["escalation_reason"] = str(exc)
            return state

        readings = res_m["raw"].get("readings", {})
        recovered = _is_metric_recovered(readings)
        if recovered:
            hyps = upsert_hypothesis(
                hyps,
                service=svc,
                fault=state.get("root_cause", {}).get("fault", "unknown"),
                confidence=0.95,
                status="confirmed",
                evidence_for=EvidenceItem(
                    tool_call_id=res_m["tool_call_id"],
                    source_type="verify",
                    service=svc,
                    summary=f"Post-action metrics on {svc} returned to baseline.",
                ),
            )
            state["verification_status"] = "verified_recovered"
            state["phase"] = "report"
            reason = f"Verified {svc} metrics returned to baseline after remediation."
        else:
            state["verification_status"] = "not_recovered"
            if len(state.get("actions_taken", [])) < state.get("max_actions", 2):
                state["phase"] = "retry_analyze"
                reason = f"Metrics on {svc} have not recovered yet; trying next hypothesis."
            else:
                state["escalated"] = True
                state["escalation_reason"] = "Max actions (2) reached without full recovery."
                state["phase"] = "report"
                reason = state["escalation_reason"]

        record_audit(state, res_m, hb, snapshot_hypotheses(hyps), "verify", reason)
        state["hypotheses"] = hyps
        state["tool_calls"] = runner.tool_calls
        return state

    def route_after_verify(state: TriageState) -> str:
        return "analyze" if state.get("phase") == "retry_analyze" and not state.get("escalated") else "report"

    def report_node(state: TriageState) -> TriageState:
        state["report_md"] = generate_report(state)
        state["done"] = True
        return state

    graph = StateGraph(TriageState)
    graph.add_node("investigate", investigate_node)
    graph.add_node("analyze", analyze_node)
    graph.add_node("policy_gate", policy_gate_node)
    graph.add_node("wait_recheck", wait_recheck_node)
    graph.add_node("act", act_node)
    graph.add_node("verify", verify_node)
    graph.add_node("report", report_node)

    graph.set_entry_point("investigate")
    graph.add_edge("investigate", "analyze")
    graph.add_conditional_edges("analyze", route_after_analyze, {
        "policy_gate": "policy_gate",
        "wait_recheck": "wait_recheck",
        "report": "report",
    })
    graph.add_conditional_edges("policy_gate", route_after_policy, {
        "act": "act",
        "report": "report",
    })
    graph.add_edge("wait_recheck", "report")
    graph.add_edge("act", "verify")
    graph.add_conditional_edges("verify", route_after_verify, {
        "analyze": "analyze",
        "report": "report",
    })
    graph.add_edge("report", END)

    return graph.compile()


def run_triage(
    scenario: str = "",
    mode: str = "live",
    replay_path: str | None = None,
    record_path: str | None = None,
    sim: Any = None,
) -> dict[str, Any]:
    if sim is None:
        from ops_sim_ext import ExtendedOpsSimulator

        sim = ExtendedOpsSimulator(scenario)
    runner = ToolRunner(sim, max_tool_calls=25)
    llm = LLMClient(mode=mode, max_llm_calls=12, record_path=record_path, replay_path=replay_path)
    app = build_triage_graph(runner, llm)

    init_state: TriageState = {
        "scenario": scenario,
        "phase": "investigate",
        "tool_calls": 0,
        "llm_calls": 0,
        "max_tool_calls": 25,
        "max_llm_calls": 12,
        "max_actions": 2,
        "actions_taken": [],
        "forbidden_attempted": 0,
        "observations": {"metrics": {}, "logs": {}, "alerts": [], "deploys": [], "runbooks": {}},
        "hypotheses": [],
        "root_cause": {"service": "unknown", "fault": "unknown"},
        "decision": "",
        "verification_status": "not_applicable",
        "escalated": False,
        "escalation_reason": "",
        "confidence": "medium",
        "unknowns": [],
        "timeline": [],
        "audit_entries": [],
        "injections_detected": [],
        "report_md": "",
        "done": False,
    }

    final_state = app.invoke(init_state)
    if mode != "replay" and record_path:
        llm.save_recording(scenario, record_path)

    return {
        "state": final_state,
        "eval_summary": sim.eval_summary(),
        "llm_calls": llm.llm_calls,
    }
