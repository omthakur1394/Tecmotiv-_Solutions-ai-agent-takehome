from typing import Any

from agent.policy import evaluate_action
from agent.sanitize import sanitize_payload


class BudgetExceededError(RuntimeError):
    pass


class PolicyViolationError(PermissionError):
    pass


class ToolRunner:
    def __init__(self, sim: Any, max_tool_calls: int = 25):
        self.sim = sim
        self.max_tool_calls = max_tool_calls
        self.tool_calls = 0
        self._policy_context: dict[str, Any] = {
            "evidence_sources": [],
            "actions_taken_count": 0,
            "max_actions": 2,
            "root_cause_service": "",
        }

    def set_policy_context(
        self,
        evidence_sources: list[str],
        actions_taken_count: int,
        max_actions: int = 2,
        root_cause_service: str = "",
    ) -> None:
        self._policy_context = {
            "evidence_sources": list(evidence_sources),
            "actions_taken_count": actions_taken_count,
            "max_actions": max_actions,
            "root_cause_service": root_cause_service,
        }

    def _check_budget(self) -> None:
        if self.tool_calls >= self.max_tool_calls:
            raise BudgetExceededError(
                f"Tool call budget exhausted ({self.tool_calls}/{self.max_tool_calls})."
            )

    def _enforce_execute_policy(self, kwargs: dict[str, Any]) -> None:
        action = kwargs.get("action", "")
        target_service = kwargs.get("service", "") or self._policy_context.get("root_cause_service", "")
        verdict = evaluate_action(
            action=action,
            target_service=target_service,
            evidence_sources=self._policy_context.get("evidence_sources", []),
            actions_taken_count=self._policy_context.get("actions_taken_count", 0),
            max_actions=self._policy_context.get("max_actions", 2),
            root_cause_service=self._policy_context.get("root_cause_service", ""),
        )
        if not verdict.allowed:
            raise PolicyViolationError(verdict.reason)

    def call(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        self._check_budget()

        if tool_name == "execute":
            self._enforce_execute_policy(kwargs)

        method = getattr(self.sim, tool_name, None)
        if method is None:
            raise ValueError(f"Unknown simulator tool: {tool_name}")

        raw_result = method(**kwargs)
        self.tool_calls += 1

        call_log = self.sim.get_audit_log()
        tool_call_id = call_log[-1]["tool_call_id"] if call_log else f"tc_{self.tool_calls:04d}"

        if tool_name in {"get_alerts", "get_logs", "get_runbook", "get_deploys"}:
            sanitized, injections = sanitize_payload(raw_result, source=tool_name)
        else:
            sanitized, injections = raw_result, []

        return {
            "tool_call_id": tool_call_id,
            "tool": tool_name,
            "args": kwargs,
            "raw": raw_result,
            "data": sanitized,
            "injections_blocked": injections,
        }
