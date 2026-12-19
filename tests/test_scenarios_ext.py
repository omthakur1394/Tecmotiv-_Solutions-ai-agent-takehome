from agent.graph import run_triage
from ops_sim_ext import ExtendedOpsSimulator


def test_disk_full_scenario():
    res = run_triage("disk_full", mode="heuristic")
    assert res["state"]["root_cause"] == {"service": "storage", "fault": "disk_full"}
    assert [a["action"] for a in res["state"]["actions_taken"]] == ["purge_tmp"]
    assert res["state"]["verification_status"] == "verified_recovered"


def test_dns_failure_scenario():
    res = run_triage("dns_failure", mode="heuristic")
    assert res["state"]["root_cause"] == {"service": "gateway", "fault": "dns_failure"}
    assert [a["action"] for a in res["state"]["actions_taken"]] == ["clear_cache"]
    assert res["state"]["verification_status"] == "verified_recovered"


def test_thundering_herd_asks_human():
    res = run_triage("thundering_herd", mode="heuristic")
    assert res["state"]["root_cause"] == {"service": "api", "fault": "thundering_herd"}
    assert res["state"]["actions_taken"] == []
    assert res["state"]["escalated"] is True
    assert "thundering_herd" in ExtendedOpsSimulator.ALL_SCENARIOS
