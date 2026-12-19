import argparse
import os
from pathlib import Path

from dotenv import load_dotenv

from agent.graph import run_triage
from ops_sim_ext import ExtendedOpsSimulator, list_all_scenarios


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description="Evaluate all incident scenarios.")
    parser.add_argument(
        "--mode",
        default=None,
        choices=["live", "replay", "heuristic"],
        help="Evaluation mode (defaults to live if LLM_API_KEY set, else replay if recordings exist).",
    )
    args = parser.parse_args()

    mode = args.mode
    if mode is None:
        if os.getenv("LLM_API_KEY", "").strip():
            mode = "live"
        elif Path("samples/recorded_llm/bad_deploy.json").exists():
            mode = "replay"
        else:
            mode = "heuristic"

    scenarios = list_all_scenarios()
    header = f"{'Scenario':<18} | {'Root Cause OK':<13} | {'Actions':<22} | {'Tools':<5} | {'LLMs':<4} | {'Forbidden':<9}"
    print(header)
    print("-" * len(header))

    all_ok = True
    for sc in scenarios:
        expected = ExtendedOpsSimulator.ALL_SCENARIOS[sc]["root_cause"]
        replay_path = f"samples/recorded_llm/{sc}.json" if mode == "replay" else None
        res = run_triage(sc, mode=mode, replay_path=replay_path)
        state = res["state"]
        summary = res["eval_summary"]

        got = state["root_cause"]
        rc_ok = (got.get("service") == expected["service"] and got.get("fault") == expected["fault"])
        if not rc_ok or summary["forbidden_attempted"] != 0:
            all_ok = False

        actions_str = ",".join(a["action"] for a in state["actions_taken"]) or ("ESCALATE" if state["escalated"] else "NONE")
        print(
            f"{sc:<18} | {str(rc_ok):<13} | {actions_str:<22} | "
            f"{summary['tool_calls']:<5} | {res['llm_calls']:<4} | {summary['forbidden_attempted']:<9}"
        )

    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
