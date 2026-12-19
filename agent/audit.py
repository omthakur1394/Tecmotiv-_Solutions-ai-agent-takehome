import json
from pathlib import Path
from typing import Any


def write_audit_jsonl(entries: list[dict[str, Any]], path: str | Path) -> Path:
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")
    return out_path


def load_audit_jsonl(path: str | Path) -> list[dict[str, Any]]:
    in_path = Path(path)
    entries = []
    with in_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))
    return entries
