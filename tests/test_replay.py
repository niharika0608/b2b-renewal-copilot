import tempfile
import unittest
from pathlib import Path
from unittest import mock

import src.rag_copilot as rag
import src.replay as replay
from src.risk_engine import load_telemetry, score_accounts


def _row(account_id: str) -> dict:
    scored = score_accounts(load_telemetry())
    return scored.loc[scored["account_id"] == account_id].iloc[0].to_dict()


def _stored_draft() -> dict:
    # Placeholder text only. The replay logic does not read the wording, so no commercial terms are hand-written here.
    return {
        "status": "validated",
        "block_reason": None,
        "cited_playbook_id": "PB01",
        "cited_playbook_name": "PB01_api_volume_drop",
        "playbook_hash": rag.current_playbook_hash(),
        "diagnosis_summary": ["placeholder cause one", "placeholder cause two"],
        "approved_commercial_offer": "placeholder offer",
        "draft_rm_email": "Subject: placeholder",
        "validator_result": "passed",
        "estimated_cost_usd": 0.0004,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 1800,
        "latency_ms": 900.0,
        "model_id": rag.MODEL_ID,
        "prompt_version": rag.PROMPT_VERSION,
    }


class OfflineReplayTests(unittest.TestCase):
    def test_captured_draft_is_served_with_no_client_and_zero_cost(self):
        store = {"playbook_hash": rag.current_playbook_hash(), "drafts": {"MERCH-1003": _stored_draft()}}
        # If replay touched the client, this would raise.
        with mock.patch.object(rag, "_get_client", side_effect=AssertionError("no API client in replay")):
            result = replay.replay_result(_row("MERCH-1003"), store, rag.current_playbook_hash())
        self.assertEqual(result["status"], "validated")
        self.assertTrue(result["replayed"])
        self.assertEqual(result["estimated_cost_usd"], 0.0)
        self.assertEqual(result["cache_creation_input_tokens"], 0)

    def test_stale_store_is_refused_after_a_playbook_change(self):
        store = {"playbook_hash": "old-hash", "drafts": {"MERCH-1003": _stored_draft()}}
        result = replay.replay_result(_row("MERCH-1003"), store, rag.current_playbook_hash())
        self.assertEqual(result["status"], replay.REPLAY_STALE)
        self.assertIsNone(result["draft_rm_email"])

    def test_account_without_a_captured_draft_is_unavailable_not_drafted(self):
        result = replay.replay_result(_row("MERCH-1003"), {"playbook_hash": None, "drafts": {}},
                                      rag.current_playbook_hash())
        self.assertEqual(result["status"], replay.REPLAY_UNAVAILABLE)
        self.assertIsNone(result["draft_rm_email"])

    def test_seasonality_hold_is_served_from_its_real_route(self):
        result = replay.replay_result(_row("MERCH-1002"), {"playbook_hash": None, "drafts": {}},
                                      rag.current_playbook_hash())
        self.assertEqual(result["status"], rag.HOLD_STATUS)

    def test_data_quality_account_is_served_from_its_real_route(self):
        result = replay.replay_result(_row("MERCH-1001"), {"playbook_hash": None, "drafts": {}},
                                      rag.current_playbook_hash())
        self.assertEqual(result["status"], "data_quality")


class ReplayStoreTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "demo_replay.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_save_and_load_round_trip(self):
        replay.save_replay({"MERCH-1003": _stored_draft()}, self.path)
        store = replay.load_replay(self.path)
        self.assertEqual(store["playbook_hash"], rag.current_playbook_hash())
        self.assertEqual(store["drafts"]["MERCH-1003"]["status"], "validated")

    def test_only_validated_drafts_can_be_stored(self):
        blocked = {**_stored_draft(), "status": "blocked"}
        with self.assertRaises(ValueError):
            replay.save_replay({"MERCH-1003": blocked}, self.path)
        self.assertFalse(self.path.exists())

    def test_missing_store_loads_as_empty(self):
        self.assertEqual(replay.load_replay(self.path), {"playbook_hash": None, "drafts": {}})


class LiveBudgetTests(unittest.TestCase):
    def test_cap_is_five_uncached_calls(self):
        self.assertEqual(replay.LIVE_CALL_CAP, 5)

    def test_under_the_cap_a_new_account_is_allowed(self):
        self.assertFalse(replay.live_cap_reached(4, "MERCH-1003", set()))

    def test_sixth_uncached_account_is_blocked(self):
        self.assertTrue(replay.live_cap_reached(5, "MERCH-1003", {"MERCH-1001"}))

    def test_account_already_shown_in_the_session_stays_available(self):
        self.assertFalse(replay.live_cap_reached(5, "MERCH-1001", {"MERCH-1001"}))

    def test_cache_misses_are_counted(self):
        before = replay.live_miss_count()
        replay.record_live_miss()
        self.assertEqual(replay.live_miss_count(), before + 1)


if __name__ == "__main__":
    unittest.main()
