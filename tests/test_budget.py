

import pytest

from agent.llm import LLMClient
from agent.tools import BudgetExceededError, ToolRunner
from ops_sim_ext import ExtendedOpsSimulator


def test_tool_budget_enforced():
    sim = ExtendedOpsSimulator("bad_deploy")
    runner = ToolRunner(sim, max_tool_calls=25)
    for _ in range(25):
        runner.call("get_alerts")
    with pytest.raises(BudgetExceededError):
        runner.call("get_alerts")


def test_llm_budget_enforced():
    llm = LLMClient(mode="heuristic", max_llm_calls=12)
    ctx = {"observations": {"metrics": {}, "logs": {}, "deploys": []}, "actions_taken": []}
    for _ in range(12):
        llm.decide(ctx)
    with pytest.raises(BudgetExceededError):
        llm.decide(ctx)
