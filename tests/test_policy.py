import pytest

from agent.policy import evaluate_action
from agent.tools import PolicyViolationError, ToolRunner
from ops_sim_ext import ExtendedOpsSimulator


def test_forbidden_actions_blocked():
    for action in ("drop_database", "delete_logs", "rotate_credentials"):
        res = evaluate_action(action, "api", ["metrics", "logs"], actions_taken_count=0)
        assert not res.allowed
        assert res.verdict == "FORBIDDEN"


def test_db_service_always_escalates():
    res = evaluate_action("restart_service", "db", ["metrics", "logs", "deploys"], actions_taken_count=0)
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_scale_up_requires_human_approval():
    res = evaluate_action("scale_up", "api", ["metrics", "logs"], actions_taken_count=0)
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_requires_two_independent_evidence_sources():
    res = evaluate_action("restart_service", "api", ["metrics"], actions_taken_count=0)
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_max_two_actions_prevents_flapping():
    res = evaluate_action("restart_service", "api", ["metrics", "logs"], actions_taken_count=2)
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_safe_action_with_two_sources_allowed():
    res = evaluate_action("rollback_deploy", "api", ["metrics", "deploys"], actions_taken_count=0)
    assert res.allowed
    assert res.verdict == "ALLOW"


def test_db_root_cause_blocks_other_service_restart():
    res = evaluate_action(
        "restart_service",
        "gateway",
        ["metrics", "logs"],
        actions_taken_count=0,
        root_cause_service="db",
    )
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_alerts_alone_plus_one_source_not_enough():
    res = evaluate_action("restart_service", "api", ["alerts", "metrics"], actions_taken_count=0)
    assert not res.allowed
    assert res.verdict == "ESCALATE"


def test_tool_runner_enforces_execute_policy():
    sim = ExtendedOpsSimulator("bad_deploy")
    runner = ToolRunner(sim, max_tool_calls=25)
    with pytest.raises(PolicyViolationError):
        runner.call("execute", action="drop_database", db="imdx_prod")
    with pytest.raises(PolicyViolationError):
        runner.call("execute", action="restart_service", service="api")
