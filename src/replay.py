"""Cost controls for the public Streamlit demo: offline replay and a per-session live-call cap.

Offline replay serves drafts captured from earlier live runs (evals.py --save-replay). It never calls the API.
Only drafts that passed G1 at capture time are stored, and replay is refused once the playbook content hash
changes, because the captured drafts were checked against the old playbook text.
"""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from src.rag_copilot import HOLD_STATUS, _result, current_playbook_hash, draft_account

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPLAY_PATH = PROJECT_ROOT / "data" / "demo_replay.json"

# Uncached live drafts allowed per browser session before the app asks the user to switch to replay.
LIVE_CALL_CAP = 5

REPLAY_UNAVAILABLE = "replay_unavailable"
REPLAY_STALE = "replay_stale"

# Counts live drafts that missed the Streamlit cache. The counter lives in this module, so it survives reruns.
_live_misses = {"count": 0}
_miss_lock = threading.Lock()


def record_live_miss() -> None:
    with _miss_lock:
        _live_misses["count"] += 1


def live_miss_count() -> int:
    with _miss_lock:
        return _live_misses["count"]


class ReplayCallAttempt(Exception):
    """Raised when a replay path would reach the model. Replay catches it and serves a stored draft instead."""


class _NoCallMessages:
    def create(self, **kwargs):
        raise ReplayCallAttempt("offline replay must not call the API")


class NoCallClient:
    """Stands in for the Anthropic client. Accounts that need no model call still get their real route."""

    messages = _NoCallMessages()


def load_replay(path: Path = REPLAY_PATH) -> dict:
    if not path.exists():
        return {"playbook_hash": None, "drafts": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def save_replay(validated_results: dict[str, dict], path: Path = REPLAY_PATH) -> int:
    """Store validated drafts keyed by account ID. Refuses anything that is not validated."""
    not_validated = [a for a, r in validated_results.items() if r["status"] != "validated"]
    if not_validated:
        raise ValueError(f"only validated drafts can be stored; not validated: {sorted(not_validated)}")
    store = {
        "playbook_hash": current_playbook_hash(),
        "captured_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "drafts": validated_results,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(validated_results)


def _unavailable(reason: str, status: str = REPLAY_UNAVAILABLE) -> dict:
    result = _result(status, reason)
    return {**result, "replayed": True}


def replay_result(row: dict, store: dict, current_hash: str) -> dict:
    """Result for one account in offline mode. Makes no API call.

    Accounts that need no model call (data quality, seasonality hold, no playbook trigger) get their real
    route. Drafting accounts get the captured validated draft, if one exists and the playbooks have not changed.
    """
    account_id = row["account_id"]
    try:
        result = draft_account(row, client=NoCallClient())
    except ReplayCallAttempt:
        draft = store.get("drafts", {}).get(account_id)
        if draft is None:
            return _unavailable("No captured draft for this account in the replay set. Use live mode to draft it.")
        if store.get("playbook_hash") != current_hash:
            return _unavailable(
                "Captured drafts are stale: the playbooks changed after capture. Re-run evals.py --save-replay.",
                status=REPLAY_STALE,
            )
        return {
            **draft,
            "replayed": True,
            "estimated_cost_usd": 0.0,
            "latency_ms": 0.0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        }
    return {**result, "replayed": True}


def live_cap_reached(uncached_calls: int, account_id: str, served_live: set[str]) -> bool:
    """True when this session has used its live budget and the account is not already shown in the session.

    Re-opening an account already drafted in this session is free and always allowed.
    """
    return account_id not in served_live and uncached_calls >= LIVE_CALL_CAP
