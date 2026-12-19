
import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from agent.audit import write_audit_jsonl
from agent.graph import run_triage
from agent.report import write_report


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Run IMDX incident-triage agent on a scenario.")
    parser.add_argument("--scenario", required=True, help="Scenario name to run.")
    parser.add_argument(
        "--mode",
        default=None,
        choices=["live", "heuristic"],
        help="Execution mode (defaults to live if LLM_API_KEY is set, else heuristic).",
    )
    parser.add_argument("--out-dir", default="samples", help="Directory to write audit/reports/recordings.")
    args = parser.parse_args()

    mode = args.mode
    if mode is None:
        mode = "live" if os.getenv("LLM_API_KEY", "").strip() else "heuristic"

    out_dir = Path(args.out_dir)
    record_path = out_dir / "recorded_llm" / f"{args.scenario}.json"
    result = run_triage(args.scenario, mode=mode, record_path=str(record_path))
    state = result["state"]

    audit_path = write_audit_jsonl(state["audit_entries"], out_dir / "audit" / f"{args.scenario}.jsonl")
    report_path = write_report(state["report_md"], out_dir / "reports" / f"{args.scenario}.md")

    print(f"Scenario:   {args.scenario} (mode={mode})")
    print(f"Root cause: {state['root_cause']}")
    print(f"Actions:    {[a['action'] for a in state['actions_taken']]}")
    print(f"Escalated:  {state['escalated']} ({state.get('escalation_reason', '')})")
    print(f"Tool calls: {state['tool_calls']} | LLM calls: {result['llm_calls']}")
    print(f"Audit log:  {audit_path}")
    print(f"Report:     {report_path}")
    print(f"Recording:  {record_path}")


if __name__ == "__main__":
    main()
