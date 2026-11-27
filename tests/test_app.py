import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import streamlit as st
from streamlit.testing.v1 import AppTest

import src.audit as audit
import src.rag_copilot as rag

APP = str(Path(__file__).resolve().parents[1] / "src" / "app.py")
OFFER = "Free 30-day Sandbox Engineering Audit."


def _button(at, label_part):
    return next(b for b in at.button if label_part in b.label)


class AppWithoutKeyTests(unittest.TestCase):
    def test_missing_key_shows_warning_and_disables_generation(self):
        # An empty value counts as "set", so the app's load_dotenv() does not fill it in from .env.
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        env["ANTHROPIC_API_KEY"] = ""
        with mock.patch.dict(os.environ, env, clear=True):
            at = AppTest.from_file(APP, default_timeout=30).run()
        self.assertFalse(at.exception)
        self.assertTrue(any("ANTHROPIC_API_KEY not found" in w.value for w in at.sidebar.warning))
        self.assertTrue(_button(at, "Generate AI Retention Brief").disabled)


class AppFlowTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.log_path = Path(self._tmp.name) / "audit_log.jsonl"
        self._patches = [
            mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-key-not-real"}),
            mock.patch.object(audit, "AUDIT_LOG_PATH", self.log_path),
        ]
        for p in self._patches:
            p.start()
        st.cache_data.clear()  # cached briefs would otherwise leak between tests

    def tearDown(self):
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()

    def _fake_result(self, **overrides):
        result = {
            "status": "validated",
            "block_reason": None,
            "diagnosis_summary": ["Usage has dropped sharply.", "Two P1 tickets are open."],
            "cited_playbook_id": "PB01",
            "cited_playbook_name": "PB01_api_volume_drop",
            "playbook_hash": "abc",
            "approved_commercial_offer": OFFER,
            "draft_rm_email": "Subject: Checking in\n\nWe would like to offer: " + OFFER,
            "validator_result": "passed",
            "estimated_cost_usd": 0.0004,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 1800,
            "latency_ms": 840.0,
            "model_id": "claude-haiku-5-5",
            "prompt_version": "1.0.0",
        }
        result.update(overrides)
        return result

    def _events(self):
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines()]

    def test_generate_then_approve_logs_an_audit_entry(self):
        with mock.patch.object(rag, "draft_account", return_value=self._fake_result()) as draft:
            at = AppTest.from_file(APP, default_timeout=30).run()
            _button(at, "Generate AI Retention Brief").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(draft.call_count, 1)
        self.assertTrue(any("PB01_api_volume_drop" in m.value for m in at.markdown))
        self.assertTrue(any("Credit Risk & Legal approval pending" in m.value for m in at.markdown))  # DRAFT badge

        _button(at, "Approve").click().run()
        self.assertFalse(at.exception)
        actions = [e for e in self._events() if e["event"] == "rm_action"]
        self.assertEqual(actions[-1]["action"], "approved")
        self.assertEqual(actions[-1]["edit_pct"], 0.0)
        self.assertEqual(actions[-1]["cache_read_input_tokens"], 1800)
        generated = [e for e in self._events() if e["event"] == "draft_generated"]
        self.assertEqual(generated[-1]["cache_creation_input_tokens"], 0)
        self.assertNotIn("Subject", self.log_path.read_text(encoding="utf-8"))  # no draft text in the log

    def test_rm_edit_that_adds_an_unapproved_figure_refuses_approval(self):
        with mock.patch.object(rag, "draft_account", return_value=self._fake_result()):
            at = AppTest.from_file(APP, default_timeout=30).run()
            _button(at, "Generate AI Retention Brief").click().run()
        text_area = at.text_area[0]
        text_area.input(text_area.value + " We will also waive 90% of fees.").run()
        _button(at, "Approve").click().run()
        actions = [e for e in self._events() if e["event"] == "rm_action"]
        self.assertEqual(actions[-1]["action"], "approval_refused")
        self.assertGreater(actions[-1]["edit_pct"], 0)

    def test_seasonality_hold_shows_the_hold_message_and_no_draft(self):
        hold = self._fake_result(
            status=rag.HOLD_STATUS,
            block_reason="Usage drop with high NPS may be seasonal or planned; no draft.",
            draft_rm_email="", approved_commercial_offer=None, diagnosis_summary=None,
            cited_playbook_id=None, cited_playbook_name=None, validator_result="not_run",
            estimated_cost_usd=0.0,
        )
        with mock.patch.object(rag, "draft_account", return_value=hold):
            at = AppTest.from_file(APP, default_timeout=30).run()
            _button(at, "Generate AI Retention Brief").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any(rag.HOLD_STATUS in i.value for i in at.info))
        self.assertEqual(len(at.text_area), 0)

    def test_repeat_clicks_on_the_same_account_make_one_live_call(self):
        with mock.patch.object(rag, "draft_account", return_value=self._fake_result()) as draft:
            at = AppTest.from_file(APP, default_timeout=30).run()
            _button(at, "Generate AI Retention Brief").click().run()
            _button(at, "Generate AI Retention Brief").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(draft.call_count, 1)  # the second click is served from st.cache_data

    def test_replay_mode_never_creates_an_api_client(self):
        with mock.patch.object(rag, "_get_client", side_effect=AssertionError("no API client in replay")):
            at = AppTest.from_file(APP, default_timeout=30).run()
            at.sidebar.radio[0].set_value("Offline Demo Replay ($0 Cost)").run()
            _button(at, "Generate AI Retention Brief").click().run()
        self.assertFalse(at.exception)

    def test_blocked_draft_shows_reason_and_no_draft_text(self):
        blocked = self._fake_result(status="blocked", block_reason="G1 grounding check failed",
                                    draft_rm_email=None, validator_result="failed: number '90%' not in cited passage")
        with mock.patch.object(rag, "draft_account", return_value=blocked):
            at = AppTest.from_file(APP, default_timeout=30).run()
            _button(at, "Generate AI Retention Brief").click().run()
        self.assertFalse(at.exception)
        self.assertEqual(len(at.text_area), 0)
        self.assertTrue(any("G1 grounding check failed" in w.value for w in at.warning))


if __name__ == "__main__":
    unittest.main()
