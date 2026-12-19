import re
from pathlib import Path

from agent.audit import load_audit_jsonl
from agent.graph import run_triage

TC_PATTERN = re.compile(r"\b(tc_\d{4})\b")


def _verify_report_citations(report_md: str, audit_entries: list[dict]) -> None:
    valid_ids = {e["tool_call_id"] for e in audit_entries}
    assert valid_ids, "Audit log must contain tool_call_ids"

    claim_lines = [line for line in report_md.splitlines() if line.startswith("- ")]
    assert claim_lines, "Report must contain bulleted claims"
    for line in claim_lines:
        cited = TC_PATTERN.findall(line)
        assert cited, f"Claim missing tool-call ID citation: {line}"
        for cid in cited:
            assert cid in valid_ids, f"Cited ID {cid} not found in audit log: {line}"


def test_generated_report_citations():
    res = run_triage("bad_deploy", mode="heuristic")
    state = res["state"]
    _verify_report_citations(state["report_md"], state["audit_entries"])


def test_sample_reports_citations():
    reports_dir = Path("samples/reports")
    audit_dir = Path("samples/audit")
    for report_file in sorted(reports_dir.glob("*.md")):
        audit_file = audit_dir / f"{report_file.stem}.jsonl"
        assert audit_file.exists(), f"Missing audit log for {report_file.name}"
        _verify_report_citations(report_file.read_text(encoding="utf-8"), load_audit_jsonl(audit_file))
