import argparse
from pathlib import Path

from agent.graph import run_triage


def replay_one(scenario: str, recordings_dir: Path) -> dict:
    rec_file = recordings_dir / f"{scenario}.json"
    res = run_triage(scenario, mode="replay", replay_path=str(rec_file))
    state = res["state"]
    assert res["llm_calls"] == 0, f"Expected 0 LLM calls in replay, got {res['llm_calls']}"
    print(
        f"[REPLAY] {scenario:<16} | root_cause={state['root_cause']} "
        f"| actions={[a['action'] for a in state['actions_taken']]} "
        f"| escalated={state['escalated']} | llm_calls={res['llm_calls']}"
    )
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay recorded incidents without LLM calls.")
    parser.add_argument("--scenario", default=None, help="Single scenario to replay.")
    parser.add_argument("--all", action="store_true", help="Replay all recorded scenarios.")
    parser.add_argument("--recordings-dir", default="samples/recorded_llm", help="Recorded LLM dir.")
    args = parser.parse_args()

    rec_dir = Path(args.recordings_dir)
    if args.scenario:
        replay_one(args.scenario, rec_dir)
    else:
        files = sorted(rec_dir.glob("*.json"))
        if not files:
            raise FileNotFoundError(f"No recorded LLM files found in {rec_dir}")
        for f in files:
            replay_one(f.stem, rec_dir)


if __name__ == "__main__":
    main()
