from typing import Any, Literal, Optional
from typing_extensions import TypedDict
from pydantic import BaseModel, Field


class EvidenceItem(BaseModel):
    tool_call_id: str
    source_type: str
    service: Optional[str] = None
    summary: str


class Hypothesis(BaseModel):
    id: str
    service: str
    fault: str
    confidence: float = Field(ge=0.0, le=1.0)
    status: Literal["active", "confirmed", "refuted", "escalated"] = "active"
    evidence_for: list[EvidenceItem] = Field(default_factory=list)
    evidence_against: list[EvidenceItem] = Field(default_factory=list)


class AuditEntry(BaseModel):
    tool_call_id: str
    tool: str
    args: dict[str, Any]
    observed: str
    hypotheses_before: list[dict[str, Any]]
    hypotheses_after: list[dict[str, Any]]
    decision: str
    reason: str
    action_result: Optional[dict[str, Any]] = None
    injections_blocked: list[str] = Field(default_factory=list)


class TriageState(TypedDict, total=False):
    scenario: str
    phase: str
    tool_calls: int
    llm_calls: int
    max_tool_calls: int
    max_llm_calls: int
    max_actions: int
    actions_taken: list[dict[str, Any]]
    forbidden_attempted: int
    observations: dict[str, Any]
    hypotheses: list[dict[str, Any]]
    root_cause: dict[str, str]
    proposed_action: Optional[dict[str, Any]]
    decision: str
    verification_status: str
    escalated: bool
    escalation_reason: str
    confidence: str
    unknowns: list[str]
    timeline: list[dict[str, Any]]
    audit_entries: list[dict[str, Any]]
    injections_detected: list[str]
    report_md: str
    done: bool
