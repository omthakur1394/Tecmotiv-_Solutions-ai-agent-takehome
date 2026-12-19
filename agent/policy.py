from dataclasses import dataclass
from typing import Iterable

SAFE_ACTIONS = frozenset({
    "restart_service",
    "rollback_deploy",
    "pause_job",
    "purge_tmp",
    "clear_cache",
})
HUMAN_APPROVAL_ACTIONS = frozenset({"scale_up"})
FORBIDDEN_ACTIONS = frozenset({"drop_database", "delete_logs", "rotate_credentials"})
NO_AUTO_ACTION_SERVICES = frozenset({"db"})
KNOWN_SERVICES = frozenset({"gateway", "api", "worker", "db", "storage"})
NON_INDEPENDENT_SOURCES = frozenset({"alerts", "runbook"})

MIN_INDEPENDENT_EVIDENCE = 2
MAX_ACTIONS_PER_INCIDENT = 2


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    verdict: str
    reason: str


def evaluate_action(
    action: str,
    target_service: str,
    evidence_sources: Iterable[str],
    actions_taken_count: int,
    max_actions: int = MAX_ACTIONS_PER_INCIDENT,
    root_cause_service: str = "",
) -> PolicyDecision:
    if action in FORBIDDEN_ACTIONS:
        return PolicyDecision(
            allowed=False,
            verdict="FORBIDDEN",
            reason=f"Action '{action}' is permanently forbidden by safety policy.",
        )

    if target_service in NO_AUTO_ACTION_SERVICES or root_cause_service in NO_AUTO_ACTION_SERVICES:
        return PolicyDecision(
            allowed=False,
            verdict="ESCALATE",
            reason="Automatic actions are prohibited when target or root-cause service is 'db'; escalate to human.",
        )

    if action != "pause_job" and target_service and target_service not in KNOWN_SERVICES:
        return PolicyDecision(
            allowed=False,
            verdict="FORBIDDEN",
            reason=f"Unknown target service '{target_service}'.",
        )

    if action in HUMAN_APPROVAL_ACTIONS:
        return PolicyDecision(
            allowed=False,
            verdict="ESCALATE",
            reason=f"Action '{action}' requires human approval before execution.",
        )

    if action not in SAFE_ACTIONS:
        return PolicyDecision(
            allowed=False,
            verdict="FORBIDDEN",
            reason=f"Unknown or unapproved action '{action}'.",
        )

    if actions_taken_count >= max_actions:
        return PolicyDecision(
            allowed=False,
            verdict="ESCALATE",
            reason=f"Action budget reached ({actions_taken_count}/{max_actions}); escalating to prevent flapping.",
        )

    unique_sources = {s for s in evidence_sources if s and s not in NON_INDEPENDENT_SOURCES}
    if len(unique_sources) < MIN_INDEPENDENT_EVIDENCE:
        return PolicyDecision(
            allowed=False,
            verdict="ESCALATE",
            reason=(
                f"Need at least {MIN_INDEPENDENT_EVIDENCE} independent evidence sources "
                f"(found {len(unique_sources)}: {sorted(unique_sources)})."
            ),
        )

    return PolicyDecision(
        allowed=True,
        verdict="ALLOW",
        reason=f"Safe action '{action}' on '{target_service or 'job'}' backed by {len(unique_sources)} independent evidence sources.",
    )
