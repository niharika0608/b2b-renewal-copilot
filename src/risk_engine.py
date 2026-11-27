"""Deterministic churn-risk rules. No LLM calls happen in this module.

Every rule either adds points, subtracts points, or appends a human-readable
driver. Bump RULE_VERSION on any change to a rule (CLAUDE.md Section 6).
"""

from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TELEMETRY_PATH = PROJECT_ROOT / "data" / "accounts_telemetry.csv"

RULE_VERSION = "1.0.0"

INCOMPLETE_TELEMETRY_DRIVER = "Incomplete Telemetry - Manual Verification Required"
SEASONALITY_DRIVER = "Usage Drop with High NPS (Verify Seasonality)"

# Fields the rules need. A NaN here is never imputed as zero (PRD 8.1).
REQUIRED_FIELDS = [
    "api_volume_mom_change_pct",
    "settlement_delay_days",
    "open_p1_tickets",
    "last_nps_score",
    "arr_inr",
    "days_to_renewal",
]

INCOMPLETE_BASELINE_SCORE = 50
SUSTAINED_DROP_PCT = -25.0  # same threshold as PB01 trigger
HIGH_NPS = 8
DETRACTOR_NPS_MAX = 6
TIER_HIGH_MIN = 70
TIER_MEDIUM_MIN = 40

RISK_COLUMNS = ["risk_score", "risk_tier", "risk_drivers", "missing_fields", "data_quality_route", "rule_version"]


def load_telemetry(path: Path = TELEMETRY_PATH) -> pd.DataFrame:
    """Load the account telemetry CSV and check the required columns exist.

    Non-numeric entries in numeric columns become NaN so they route to the
    Data Quality path instead of crashing the run.
    """
    df = pd.read_csv(path)

    required_columns = ["account_id", "company_name", "latest_ticket_summary", *REQUIRED_FIELDS]
    missing_columns = [c for c in required_columns if c not in df.columns]
    if missing_columns:
        raise ValueError(f"Telemetry file is missing required columns: {missing_columns}")

    for field in REQUIRED_FIELDS:
        df[field] = pd.to_numeric(df[field], errors="coerce")
    return df


def _tier(score: int) -> str:
    if score >= TIER_HIGH_MIN:
        return "High"
    if score >= TIER_MEDIUM_MIN:
        return "Medium"
    return "Low"


def _score_row(row: pd.Series) -> dict:
    drivers: list[str] = []
    points = 0

    missing_fields = [f for f in REQUIRED_FIELDS if pd.isna(row[f])]

    api = row["api_volume_mom_change_pct"]
    nps = row["last_nps_score"]
    api_known = not pd.isna(api)
    nps_known = not pd.isna(nps)

    # Usage volume change
    if api_known:
        if api <= -50:
            points += 40
        elif api <= -25:
            points += 30
        elif api <= -10:
            points += 10
        if api <= -10:
            drivers.append(f"API volume down {abs(api):.1f}% MoM")

    # Settlement delay
    delay = row["settlement_delay_days"]
    if not pd.isna(delay):
        if delay >= 10:
            points += 20
        elif delay >= 5:
            points += 10
        if delay >= 5:
            drivers.append(f"Settlement delayed {int(delay)} days")

    # Open P1 tickets
    p1 = row["open_p1_tickets"]
    if not pd.isna(p1) and p1 >= 2:
        points += 20
        drivers.append(f"{int(p1)} open P1 tickets")

    # NPS: detractors add risk; high NPS dampens risk but never cancels a sustained usage drop
    if nps_known:
        if nps <= DETRACTOR_NPS_MAX:
            points += 15
            drivers.append(f"Detractor NPS score ({int(nps)})")
        elif nps >= HIGH_NPS and api_known and api > SUSTAINED_DROP_PCT:
            points -= 10

    # Flag only. Seasonality is verified by Ops, not inferred here.
    if api_known and nps_known and api <= SUSTAINED_DROP_PCT and nps >= HIGH_NPS:
        drivers.append(SEASONALITY_DRIVER)

    score = points
    if missing_fields:
        # Baseline for incomplete telemetry; other critical triggers can push it higher.
        score = max(score, INCOMPLETE_BASELINE_SCORE)
        drivers.append(INCOMPLETE_TELEMETRY_DRIVER)

    score = int(min(max(score, 0), 100))

    return {
        "risk_score": score,
        "risk_tier": _tier(score),
        "risk_drivers": drivers,
        "missing_fields": missing_fields,
        # Missing required fields go to the Data Quality queue and skip drafting.
        "data_quality_route": bool(missing_fields),
        "rule_version": RULE_VERSION,
    }


def score_accounts(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df with the RISK_COLUMNS added, one row per account."""
    records = [_score_row(row) for _, row in df.iterrows()]
    scored = pd.DataFrame(records, index=df.index, columns=RISK_COLUMNS)
    return df.join(scored)


if __name__ == "__main__":
    # Prints only IDs and tiers. Ticket text and merchant names are not printed.
    scored = score_accounts(load_telemetry())
    for _, row in scored.iterrows():
        print(f"{row['account_id']}  {row['risk_tier']:<6}  score={row['risk_score']:>3}  dq={row['data_quality_route']}")
