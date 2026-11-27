"""Append-only audit log and the RM edit-ratio metric (PRD 4.2).

Entries hold IDs, versions, validator results, latency, cost, and hashes. They never hold ticket
text or draft text, so no merchant PII is written to the log.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
AUDIT_LOG_PATH = PROJECT_ROOT / "logs" / "audit_log.jsonl"


def append_event(event: dict, path: Path | None = None) -> dict:
    """Append one event as a JSON line and return the stored record."""
    path = path or AUDIT_LOG_PATH
    record = {"timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), **event}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_events(path: Path | None = None) -> list[dict]:
    path = path or AUDIT_LOG_PATH
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def text_sha256(text: str) -> str:
    """Hash of a draft, so an entry can be matched to a draft without storing its text."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char_a in enumerate(a, 1):
        current = [i]
        for j, char_b in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char_a != char_b)))
        previous = current
    return previous[-1]


def edit_ratio(draft_text: str, final_text: str) -> float:
    """levenshtein(draft, final) / max(len(draft), 1), as defined in PRD 4.2."""
    return levenshtein(draft_text or "", final_text or "") / max(len(draft_text or ""), 1)
