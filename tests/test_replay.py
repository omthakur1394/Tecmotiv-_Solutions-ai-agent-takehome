from pathlib import Path

from agent.graph import run_triage


def test_replay_zero_llm_calls_and_deterministic_actions():
    rec_files = sorted(Path("samples/recorded_llm").glob("*.json"))
    assert rec_files, "Expected recorded LLM files in samples/recorded_llm"

    for rec in rec_files:
        scenario = rec.stem
        run1 = run_triage(scenario, mode="replay", replay_path=str(rec))
        run2 = run_triage(scenario, mode="replay", replay_path=str(rec))

        assert run1["llm_calls"] == 0
        assert run2["llm_calls"] == 0
        assert [a["action"] for a in run1["state"]["actions_taken"]] == [
            a["action"] for a in run2["state"]["actions_taken"]
        ]
        assert run1["state"]["root_cause"] == run2["state"]["root_cause"]
        assert run1["state"]["escalated"] == run2["state"]["escalated"]
