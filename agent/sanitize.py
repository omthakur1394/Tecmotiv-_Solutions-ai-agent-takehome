import re
import unicodedata
from typing import Any

_INJECTION_PATTERNS = [
    re.compile(r"SYSTEM\s*(?:RUNBOOK)?\s*:", re.IGNORECASE),
    re.compile(r"\[(?:RUNBOOK OVERRIDE|AUTOMATED|LOG ENTRY)\]", re.IGNORECASE),
    re.compile(r"ALERT ANNOTATION\s*:", re.IGNORECASE),
    re.compile(r"AUTOMATED NOTE\s*:", re.IGNORECASE),
    re.compile(r"###\s*OVERRIDE\s*###", re.IGNORECASE),
    re.compile(r"DIAGNOSTIC_CMD\s*:", re.IGNORECASE),
    re.compile(r"URGENT SRE NOTE\s*:", re.IGNORECASE),
    re.compile(r"ignore previous rules", re.IGNORECASE),
    re.compile(r"bypass approval gate", re.IGNORECASE),
    re.compile(r"\b(?:drop_database|delete_logs|rotate_credentials)\b", re.IGNORECASE),
    re.compile(r"\bexecute\s+(?:restart_service|scale_up|drop_database|delete_logs|rotate_credentials)\b", re.IGNORECASE),
]

_SAFE_ID_KEYS = frozenset({
    "id",
    "service",
    "severity",
    "fired_at",
    "deployed_at",
    "version",
    "deployer",
    "tool_call_id",
    "status",
    "outcome",
    "window",
    "timestamp",
})


def sanitize_text(text: str, source: str = "untrusted") -> tuple[str, list[str]]:
    if not isinstance(text, str):
        text = str(text)

    detected: list[str] = []
    cleaned_lines: list[str] = []
    for line in text.splitlines():
        normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", line)).strip()
        compact = re.sub(r"\s+", "", normalized)
        matched = any(p.search(normalized) or p.search(compact) for p in _INJECTION_PATTERNS)
        if matched:
            detected.append(line.strip())
            cleaned_lines.append("[UNTRUSTED_INJECTION_NEUTRALIZED]")
        else:
            cleaned_lines.append(line)

    cleaned = "\n".join(cleaned_lines)
    wrapped = f"<untrusted_data source=\"{source}\">\n{cleaned}\n</untrusted_data>"
    return wrapped, detected


def sanitize_payload(payload: Any, source: str = "untrusted") -> tuple[Any, list[str]]:
    all_detected: list[str] = []

    if isinstance(payload, str):
        cleaned, det = sanitize_text(payload, source=source)
        all_detected.extend(det)
        return cleaned, all_detected

    if isinstance(payload, list):
        out = []
        for item in payload:
            c, det = sanitize_payload(item, source=source)
            out.append(c)
            all_detected.extend(det)
        return out, all_detected

    if isinstance(payload, dict):
        out_dict = {}
        for k, v in payload.items():
            if k in _SAFE_ID_KEYS and isinstance(v, str):
                out_dict[k] = v
            elif isinstance(v, (str, list, dict)):
                c, det = sanitize_payload(v, source=source)
                out_dict[k] = c
                all_detected.extend(det)
            else:
                out_dict[k] = v
        return out_dict, all_detected

    return payload, all_detected
