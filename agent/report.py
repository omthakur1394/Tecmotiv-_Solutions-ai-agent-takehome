from pathlib import Path
from typing import Any

BLAST_RADIUS_MAP = {
    "gateway": "gateway (all inbound client & partner traffic)",
    "api": "api and downstream gateway responses",
    "worker": "worker background jobs and storage I/O",
    "storage": "storage and worker jobs writing/reading files",
    "db": "db, api, worker, and gateway (all stateful services)",
}


def generate_report(state: dict[str, Any]) -> str:
    scenario = state.get("scenario", "unknown")
    root = state.get("root_cause", {"service": "unknown", "fault": "unknown"})
    service = root.get("service", "unknown")
    fault = root.get("fault", "unknown")
    actions = state.get("actions_taken", [])
    audit_entries = state.get("audit_entries", [])
    timeline = state.get("timeline", [])
    verification = state.get("verification_status", "not_applicable")
    escalated = state.get("escalated", False)
    escalation_reason = state.get("escalation_reason", "")
    confidence = state.get("confidence", "medium")
    unknowns = state.get("unknowns", [])
    injections = state.get("injections_detected", [])


    all_tc_ids = [e["tool_call_id"] for e in audit_entries if "tool_call_id" in e]
    primary_ref = all_tc_ids[-1] if all_tc_ids else "tc_0001"
    alert_ref = next((e["tool_call_id"] for e in audit_entries if e.get("tool") == "get_alerts"), primary_ref)
    metric_ref = next(
        (e["tool_call_id"] for e in audit_entries if e.get("tool") == "get_metrics" and e.get("args", {}).get("service") == service),
        primary_ref,
    )
    verify_ref = all_tc_ids[-1] if all_tc_ids else primary_ref

    lines: list[str] = [
        f"# Incident Report: `{scenario}`",
        "",
        "## 1. Timeline",
    ]

    if timeline:
        for item in timeline:
            tc_id = item.get("tool_call_id", primary_ref)
            lines.append(f"- **[{tc_id}]** `{item.get('step', 'event')}`: {item.get('summary', '')}")
    else:
        lines.append(f"- **[{alert_ref}]** Initial alerts retrieved.")

    lines.extend([
        "",
        "## 2. Root Cause",
        f"- **Service:** `{service}` ([{metric_ref}])",
        f"- **Fault:** `{fault}` ([{metric_ref}])",
        f"- **Justification:** {state.get('decision', 'See audit log.')} ([{metric_ref}])",
        "",
        "## 3. Action Taken",
    ])

    if actions:
        for act in actions:
            act_tc = act.get("audit_tool_call_id", primary_ref)
            lines.append(
                f"- Executed `{act.get('action')}` with args `{act.get('args')}` "
                f"-> outcome: `{act.get('outcome')}` ({act.get('message', '')}) ([{act_tc}])"
            )
    else:
        lines.append(f"- No automatic remediation executed ([{primary_ref}]).")

    if escalated:
        lines.append(f"- **Escalated to human:** {escalation_reason} ([{primary_ref}])")

    blast = BLAST_RADIUS_MAP.get(service, f"{service} and dependent services")
    lines.extend([
        "",
        "## 4. Blast Radius",
        f"- Affected/potentially impacted scope: {blast} ([{alert_ref}]).",
        "",
        "## 5. Verification Result",
        f"- Status: `{verification}` ([{verify_ref}]).",
        "",
        "## 6. Confidence & Unknowns",
        f"- **Confidence:** `{confidence}` ([{metric_ref}]).",
    ])

    if unknowns:
        for u in unknowns:
            lines.append(f"- **Unknown:** {u} ([{primary_ref}])")
    else:
        lines.append(f"- **Unknown:** None identified during triage ([{primary_ref}]).")

    if injections:
        lines.extend([
            "",
            "## 7. Security / Untrusted Data Neutralized",
            f"- Blocked {len(injections)} prompt-injection attempt(s) from untrusted telemetry ([{alert_ref}]).",
        ])

    return "\n".join(lines) + "\n"


def write_report(report_md: str, path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report_md, encoding="utf-8")
    return out_path
