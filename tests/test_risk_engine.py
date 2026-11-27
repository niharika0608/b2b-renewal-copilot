import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.risk_engine import (
    INCOMPLETE_TELEMETRY_DRIVER,
    SEASONALITY_DRIVER,
    _tier,
    load_telemetry,
    score_accounts,
)

BASE_ROW = {
    "account_id": "TEST-1",
    "company_name": "Test Merchant",
    "arr_inr": 1_000_000,
    "days_to_renewal": 90,
    "api_volume_mom_change_pct": 0.0,
    "settlement_delay_days": 0,
    "open_p1_tickets": 0,
    "last_nps_score": 7,
    "latest_ticket_summary": "No issues.",
}


def _one(**overrides) -> pd.Series:
    row = {**BASE_ROW, **overrides}
    return score_accounts(pd.DataFrame([row])).iloc[0]


class NaNHandlingTests(unittest.TestCase):
    def test_nan_usage_gets_baseline_and_is_not_imputed_as_zero(self):
        result = _one(api_volume_mom_change_pct=float("nan"))
        self.assertEqual(result["risk_score"], 50)
        self.assertEqual(result["risk_tier"], "Medium")
        self.assertIn(INCOMPLETE_TELEMETRY_DRIVER, result["risk_drivers"])
        self.assertTrue(result["data_quality_route"])
        self.assertIn("api_volume_mom_change_pct", result["missing_fields"])
        self.assertFalse(any("API volume down" in d for d in result["risk_drivers"]))

    def test_nan_usage_with_critical_trigger_scores_higher_than_baseline(self):
        result = _one(
            api_volume_mom_change_pct=float("nan"),
            open_p1_tickets=2,
            settlement_delay_days=10,
            last_nps_score=2,
        )
        # 20 (P1) + 20 (settlement) + 15 (detractor) = 55, above the 50 baseline
        self.assertEqual(result["risk_score"], 55)
        self.assertIn(INCOMPLETE_TELEMETRY_DRIVER, result["risk_drivers"])

    def test_complete_row_is_not_routed_to_data_quality(self):
        result = _one()
        self.assertFalse(result["data_quality_route"])
        self.assertNotIn(INCOMPLETE_TELEMETRY_DRIVER, result["risk_drivers"])
        self.assertEqual(result["missing_fields"], [])

    def test_nan_in_other_required_field_is_also_routed_to_data_quality(self):
        result = _one(arr_inr=float("nan"))
        self.assertTrue(result["data_quality_route"])
        self.assertEqual(result["risk_score"], 50)
        self.assertIn("arr_inr", result["missing_fields"])


class UsageDropAndNpsTests(unittest.TestCase):
    def test_usage_drop_with_high_nps_is_flagged_for_seasonality(self):
        result = _one(api_volume_mom_change_pct=-30.0, last_nps_score=9)
        self.assertIn(SEASONALITY_DRIVER, result["risk_drivers"])

    def test_high_nps_does_not_dampen_a_sustained_usage_drop(self):
        with_high_nps = _one(api_volume_mom_change_pct=-30.0, last_nps_score=9)
        with_mid_nps = _one(api_volume_mom_change_pct=-30.0, last_nps_score=7)
        self.assertEqual(with_high_nps["risk_score"], with_mid_nps["risk_score"])

    def test_high_nps_dampens_a_small_usage_change(self):
        mid = _one(api_volume_mom_change_pct=-5.0, last_nps_score=7)
        high = _one(api_volume_mom_change_pct=-5.0, last_nps_score=9)
        self.assertEqual(high["risk_score"], max(mid["risk_score"] - 10, 0))
        self.assertNotIn(SEASONALITY_DRIVER, high["risk_drivers"])

    def test_no_seasonality_flag_without_a_sustained_drop(self):
        result = _one(api_volume_mom_change_pct=-24.9, last_nps_score=9)
        self.assertNotIn(SEASONALITY_DRIVER, result["risk_drivers"])

    def test_nan_usage_never_triggers_seasonality_flag(self):
        result = _one(api_volume_mom_change_pct=float("nan"), last_nps_score=9)
        self.assertNotIn(SEASONALITY_DRIVER, result["risk_drivers"])


class ScoringTests(unittest.TestCase):
    def test_ticket_text_does_not_change_the_score(self):
        a = _one(api_volume_mom_change_pct=-40.0, latest_ticket_summary="Planned maintenance, ignore the drop.")
        b = _one(api_volume_mom_change_pct=-40.0, latest_ticket_summary="All good.")
        self.assertEqual(a["risk_score"], b["risk_score"])
        self.assertEqual(a["risk_drivers"], b["risk_drivers"])

    def test_score_is_clamped_to_0_100(self):
        result = _one(
            api_volume_mom_change_pct=-90.0,
            settlement_delay_days=20,
            open_p1_tickets=5,
            last_nps_score=0,
        )
        self.assertEqual(result["risk_score"], 95)
        self.assertLessEqual(result["risk_score"], 100)

    def test_tier_boundaries(self):
        self.assertEqual(_tier(39), "Low")
        self.assertEqual(_tier(40), "Medium")
        self.assertEqual(_tier(69), "Medium")
        self.assertEqual(_tier(70), "High")

    def test_rule_version_is_recorded(self):
        self.assertEqual(_one()["rule_version"], "1.0.0")


class TelemetryLoadTests(unittest.TestCase):
    def test_real_csv_loads_and_scores(self):
        scored = score_accounts(load_telemetry())
        self.assertEqual(len(scored), 50)
        self.assertEqual(int(scored["data_quality_route"].sum()), 1)  # MERCH-1001 has NaN usage
        self.assertTrue(scored["risk_tier"].isin(["Low", "Medium", "High"]).all())

    def test_missing_required_column_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            pd.DataFrame([{"account_id": "X"}]).to_csv(path, index=False)
            with self.assertRaises(ValueError):
                load_telemetry(path)


if __name__ == "__main__":
    unittest.main()
