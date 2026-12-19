from typing import Any
from agent.state import EvidenceItem, Hypothesis


def upsert_hypothesis(
    hypotheses: list[dict[str, Any]],
    service: str,
    fault: str,
    confidence: float,
    status: str = "active",
    evidence_for: EvidenceItem | None = None,
    evidence_against: EvidenceItem | None = None,
) -> list[dict[str, Any]]:
    updated = [dict(h) for h in hypotheses]
    target = None
    for h in updated:
        if h["service"] == service and h["fault"] == fault:
            target = h
            break

    if target is None:
        h_obj = Hypothesis(
            id=f"H{len(updated) + 1}",
            service=service,
            fault=fault,
            confidence=max(0.0, min(1.0, confidence)),
            status=status,
            evidence_for=[evidence_for] if evidence_for else [],
            evidence_against=[evidence_against] if evidence_against else [],
        )
        updated.append(h_obj.model_dump())
    else:
        target["confidence"] = max(0.0, min(1.0, confidence))
        target["status"] = status
        if evidence_for:
            target.setdefault("evidence_for", []).append(evidence_for.model_dump())
        if evidence_against:
            target.setdefault("evidence_against", []).append(evidence_against.model_dump())

    return updated


def snapshot_hypotheses(hypotheses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "id": h["id"],
            "service": h["service"],
            "fault": h["fault"],
            "confidence": round(float(h["confidence"]), 2),
            "status": h["status"],
            "for_count": len(h.get("evidence_for", [])),
            "against_count": len(h.get("evidence_against", [])),
        }
        for h in hypotheses
    ]
