"""Streamlit HITL dashboard for the B2B Renewal & Churn Copilot.

Run from the project root:  streamlit run src/app.py
Nothing leaves the dashboard. Every action is logged locally and no message is sent.
"""

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from src.audit import append_event, edit_ratio, read_events, text_sha256  # noqa: E402
from src.rag_copilot import (  # noqa: E402
    HOLD_STATUS,
    MAX_TOKENS,
    MODEL_ID,
    current_playbook_hash,
    draft_account,
    get_playbook_status,
    get_playbook_text,
    is_usable_api_key,
)
from src.replay import (  # noqa: E402
    LIVE_CALL_CAP,
    live_cap_reached,
    live_miss_count,
    load_replay,
    record_live_miss,
    replay_result,
)
from src.risk_engine import INCOMPLETE_TELEMETRY_DRIVER, SEASONALITY_DRIVER, load_telemetry, score_accounts  # noqa: E402
from src.validator import validate_grounding  # noqa: E402

TIERS = ["High", "Medium", "Low"]
AUDIT_DISPLAY_COLUMNS = [
    "timestamp_utc", "event", "action", "account_id", "rm_id", "status", "cited_playbook_id",
    "validator_result", "latency_ms", "estimated_cost_usd", "edit_pct", "model_id", "prompt_version",
]


def resolve_api_key() -> str:
    """Read ANTHROPIC_API_KEY from the environment or .env first, then st.secrets."""
    load_dotenv(PROJECT_ROOT / ".env")  # does not override variables already set
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not is_usable_api_key(key):
        try:
            key = str(st.secrets["ANTHROPIC_API_KEY"]).strip()
        except Exception:  # no secrets file, or the key is not set in it
            key = ""
        if is_usable_api_key(key):
            os.environ["ANTHROPIC_API_KEY"] = key  # rag_copilot reads it from here
        else:
            key = ""
    return key


LIVE_MODE = "Live API (Claude Haiku 5.5)"
REPLAY_MODE = "Offline Demo Replay ($0 Cost)"


class TransientDraftError(Exception):
    """A model call failed. Raised so st.cache_data does not store the failure for an hour."""


@st.cache_data
def load_portfolio() -> pd.DataFrame:
    return score_accounts(load_telemetry())


@st.cache_data(ttl=3600, show_spinner=False)
def generate_retention_brief(account_id: str, playbook_hash: str) -> dict:
    """Live draft for one account. Cached for an hour per account and playbook version, so repeat clicks cost $0.00.

    playbook_hash is part of the cache key, so a playbook change makes old drafts miss the cache.
    """
    row = load_portfolio().loc[lambda d: d["account_id"] == account_id].iloc[0].to_dict()
    record_live_miss()
    result = draft_account(row)
    if result["status"] == "blocked" and result["block_reason"] == "Model call failed":
        raise TransientDraftError(account_id)
    return result


def fmt_inr(amount) -> str:
    """Format as Indian digit grouping, e.g. 1,35,10,000."""
    if pd.isna(amount):
        return "Missing"
    digits = str(int(round(float(amount))))
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return "₹" + ",".join(groups + [tail])


def md(text) -> str:
    """Escape $ so Streamlit does not render it as LaTeX."""
    return str(text).replace("$", r"\$")


def driver_badge(driver: str) -> str:
    if driver in (INCOMPLETE_TELEMETRY_DRIVER, SEASONALITY_DRIVER):
        return f":orange-badge[{md(driver)}]"
    return f":red-badge[{md(driver)}]"


def render_account_header(row: pd.Series) -> None:
    st.subheader(row["company_name"])
    days = "Missing" if pd.isna(row["days_to_renewal"]) else f"{int(row['days_to_renewal'])} days"
    st.caption(f"{row['account_id']} · ARR {fmt_inr(row['arr_inr'])} · Renewal in {days}")

    api, settle, p1, nps = (
        row["api_volume_mom_change_pct"],
        row["settlement_delay_days"],
        row["open_p1_tickets"],
        row["last_nps_score"],
    )
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("API MoM %", "Missing" if pd.isna(api) else f"{api:+.1f}%")
    m2.metric("Settlement Delay", "Missing" if pd.isna(settle) else f"{int(settle)} days")
    m3.metric("Open P1s", "Missing" if pd.isna(p1) else int(p1))
    m4.metric("NPS", "Missing" if pd.isna(nps) else int(nps))

    st.markdown("**Risk Drivers** (deterministic, rule version " + row["rule_version"] + ")")
    drivers = row["risk_drivers"]
    if drivers:
        st.markdown(" ".join(driver_badge(d) for d in drivers))
    else:
        st.caption("No risk triggers fired.")

    if row["data_quality_route"]:
        st.warning(
            "Data Quality queue: missing " + ", ".join(row["missing_fields"])
            + ". No draft is generated for this account until the telemetry is fixed."
        )


def run_generation(row: pd.Series, rm_id: str, live: bool) -> None:
    account_id = row["account_id"]
    served_live = st.session_state.setdefault("served_live", set())
    uncached_calls = st.session_state.get("uncached_calls", 0)
    if live and live_cap_reached(uncached_calls, account_id, served_live):
        return  # the button is disabled in this state; this guard is a second check

    misses_before = live_miss_count()
    try:
        with st.spinner("Retrieving playbook and drafting..."):
            if live:
                result = generate_retention_brief(account_id, current_playbook_hash())
            else:
                result = replay_result(row.to_dict(), load_replay(), current_playbook_hash())
    except TransientDraftError:
        st.error("The model call failed. Nothing was cached, so you can try again.")
        return

    if live:
        served_live.add(account_id)
        # Only real cache misses count against the budget. A cache hit costs nothing.
        st.session_state["uncached_calls"] = uncached_calls + (live_miss_count() - misses_before)

    append_event({
        "event": "draft_generated",
        "inference_mode": LIVE_MODE if live else REPLAY_MODE,
        "account_id": account_id,
        "rm_id": rm_id,
        "status": result["status"],
        "block_reason": result["block_reason"],
        "cited_playbook_id": result["cited_playbook_id"],
        "playbook_hash": result["playbook_hash"],
        "model_id": result["model_id"],
        "prompt_version": result["prompt_version"],
        "validator_result": result["validator_result"],
        "latency_ms": result["latency_ms"],
        "estimated_cost_usd": result["estimated_cost_usd"],
        "cache_creation_input_tokens": result["cache_creation_input_tokens"],
        "cache_read_input_tokens": result["cache_read_input_tokens"],
        "draft_sha256": text_sha256(result["draft_rm_email"] or ""),
    })
    st.session_state.setdefault("drafts", {})[account_id] = result
    st.session_state[f"rm_text_{account_id}"] = result["draft_rm_email"] or ""


def handle_rm_action(action: str, row: pd.Series, result: dict, final_text: str, rm_id: str) -> None:
    ratio = edit_ratio(result["draft_rm_email"], final_text)
    event = {
        "event": "rm_action",
        "account_id": row["account_id"],
        "rm_id": rm_id,
        "status": result["status"],
        "cited_playbook_id": result["cited_playbook_id"],
        "playbook_hash": result["playbook_hash"],
        "model_id": result["model_id"],
        "prompt_version": result["prompt_version"],
        "validator_result": result["validator_result"],
        "latency_ms": result["latency_ms"],
        "estimated_cost_usd": result["estimated_cost_usd"],
        "cache_creation_input_tokens": result["cache_creation_input_tokens"],
        "cache_read_input_tokens": result["cache_read_input_tokens"],
        "edit_pct": round(ratio * 100, 1),
        "draft_sha256": text_sha256(result["draft_rm_email"] or ""),
        "final_sha256": text_sha256(final_text),
    }

    if action == "approve":
        # Re-run G1 on the RM's final wording. An RM edit can add an unapproved term.
        grounding = validate_grounding(
            [result["approved_commercial_offer"], final_text],
            get_playbook_text(result["cited_playbook_id"]),
        )
        if final_text.strip() and grounding.passed:
            append_event({**event, "action": "approved", "g1_recheck": grounding.summary()})
            st.success("Approval logged to the local audit trail. Nothing was sent to the merchant.")
        else:
            reason = grounding.summary() if final_text.strip() else "failed: empty draft"
            append_event({**event, "action": "approval_refused", "g1_recheck": reason})
            st.error(f"Approval refused. The edited draft did not pass the grounding check ({reason}).")
    elif action == "escalate":
        append_event({**event, "action": "escalated_risk_legal"})
        st.warning("Escalation logged for Risk/Legal review.")
    else:
        append_event({**event, "action": "rejected"})
        st.info("Draft rejected and logged.")


def render_draft(row: pd.Series, result: dict, rm_id: str) -> None:
    account_id = row["account_id"]
    playbook_status = get_playbook_status(result["cited_playbook_id"])
    governance = ":orange-badge[DRAFT · Credit Risk & Legal approval pending]" if playbook_status.startswith("DRAFT") else ""
    st.markdown(
        f":blue-badge[{md(result['cited_playbook_name'])}] {governance} "
        f":green-badge[{'Replay' if result.get('replayed') else 'Live'} · {result['latency_ms']:,.0f} ms | "
        f"\\${result['estimated_cost_usd']:.4f} | "
        f"cache write {result['cache_creation_input_tokens']:,} · read {result['cache_read_input_tokens']:,}]"
    )

    with st.container(border=True):
        st.markdown("**AI Risk Diagnosis**")
        for bullet in result["diagnosis_summary"]:
            st.markdown(f"- {md(bullet)}")

    st.info(f"**Approved Commercial Offer** (from {result['cited_playbook_id']})\n\n{md(result['approved_commercial_offer'])}")
    st.caption(f"G1 grounding check: {result['validator_result']}")

    st.text_area("Draft RM email (edit before acting)", key=f"rm_text_{account_id}", height=260)
    final_text = st.session_state.get(f"rm_text_{account_id}", "")
    st.caption(f"Text edited by RM so far: {edit_ratio(result['draft_rm_email'], final_text) * 100:.1f}%")

    st.markdown("**Human-in-the-loop controls**")
    c1, c2, c3 = st.columns(3)
    if c1.button("✅ Approve & Log (local audit)", key=f"approve_{account_id}", width="stretch"):
        handle_rm_action("approve", row, result, final_text, rm_id)
    if c2.button("⚠️ Escalate to Risk/Legal", key=f"escalate_{account_id}", width="stretch"):
        handle_rm_action("escalate", row, result, final_text, rm_id)
    if c3.button("❌ Reject Draft", key=f"reject_{account_id}", width="stretch"):
        handle_rm_action("reject", row, result, final_text, rm_id)


def render_action_center(row: pd.Series, api_key: str, rm_id: str, live: bool) -> None:
    render_account_header(row)
    account_id = row["account_id"]
    dq = bool(row["data_quality_route"])
    cap_blocked = live and not dq and live_cap_reached(
        st.session_state.get("uncached_calls", 0), account_id, st.session_state.get("served_live", set())
    )
    if cap_blocked:
        st.info(
            f"This session has used its {LIVE_CALL_CAP} live drafts. To keep the public demo within its budget, "
            f"switch **Inference Mode** to \"{REPLAY_MODE}\" to view captured drafts, or re-open an account "
            "already drafted in this session."
        )

    disabled = (live and not api_key) or (live and dq) or cap_blocked
    if st.button("Generate AI Retention Brief", type="primary", disabled=disabled, key=f"gen_{account_id}"):
        run_generation(row, rm_id, live)

    result = st.session_state.get("drafts", {}).get(account_id)
    if result is None:
        st.info(f"Model {MODEL_ID}, max {MAX_TOKENS} tokens. Generate a brief to see the diagnosis, cited SOP and draft.")
    elif result["status"] == "validated":
        render_draft(row, result, rm_id)
    elif result["status"] == HOLD_STATUS:
        st.info(f"**{HOLD_STATUS}**\n\nNo draft and no model call. {result['block_reason']}")
    else:
        st.warning(f"No draft for this account: {result['block_reason']}.")
        if result["status"] == "manual_review":
            st.caption("No approved playbook matched strongly enough. Route this account to manual review.")
        if result["validator_result"] != "not_run":
            st.caption(f"G1 grounding check: {result['validator_result']}")


def render_audit_trail() -> None:
    with st.expander("Governance & Audit Trail", expanded=False):
        events = read_events()
        if not events:
            st.caption("No events logged yet.")
            return
        df = pd.DataFrame(events)
        columns = [c for c in AUDIT_DISPLAY_COLUMNS if c in df.columns]
        st.dataframe(df[columns].iloc[::-1], hide_index=True, width="stretch")


def render_kpis(portfolio: pd.DataFrame, slot) -> None:
    events = read_events()
    # Only attempts that called the model. Data-quality and manual-review outcomes skip the call and would skew the average.
    latencies = [
        e["latency_ms"]
        for e in events
        if e["event"] == "draft_generated" and e["status"] in ("validated", "blocked") and e.get("latency_ms") is not None
    ]
    actions = [e for e in events if e["event"] == "rm_action"]
    high_arr = portfolio.loc[portfolio["risk_tier"] == "High", "arr_inr"].sum()

    with slot:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Total Portfolio ARR (₹)", fmt_inr(portfolio["arr_inr"].sum()))
        c2.metric("High-Risk ARR at Stake (₹)", fmt_inr(high_arr))
        c3.metric("Avg Copilot Latency (ms)", f"{sum(latencies) / len(latencies):,.0f}" if latencies else "—")
        c4.metric("HITL Actions Logged", len(actions))


st.set_page_config(page_title="B2B Renewal & Churn Copilot", page_icon="🛡️", layout="wide")

api_key = resolve_api_key()
portfolio = load_portfolio()

with st.sidebar:
    st.header("Session")
    rm_id = st.text_input("RM ID (recorded in the audit log)", value="rm_local")
    inference_mode = st.radio(
        "Inference Mode",
        [LIVE_MODE, REPLAY_MODE],
        index=0,
        key="inference_mode",
        help="Replay serves captured drafts from evals.py --save-replay and makes no API call.",
    )
    if api_key:
        st.success("ANTHROPIC_API_KEY loaded.")
    else:
        st.warning(
            "ANTHROPIC_API_KEY not found. Add it to `.env` (copy `.env.example`) "
            "or to `.streamlit/secrets.toml`. Draft generation is disabled until it is set."
        )
    st.caption(f"Model {MODEL_ID} · max_tokens {MAX_TOKENS}")

st.title("Autonomous B2B Renewal & Churn Copilot")
st.caption("Enterprise Fintech SaaS & Payments Portfolio Governance")
kpi_slot = st.container()  # filled at the end of the run, so it counts actions taken in this run

left, right = st.columns([45, 55], gap="large")

with left:
    st.subheader("Account Health Leaderboard")
    f1, f2 = st.columns(2)
    tiers = f1.multiselect("Risk Tier", TIERS, default=TIERS)
    min_days, max_possible = int(portfolio["days_to_renewal"].min()), int(portfolio["days_to_renewal"].max())
    max_days = f2.slider("Max Days to Renewal", min_days, max_possible, max_possible)

    view = portfolio[portfolio["risk_tier"].isin(tiers) & (portfolio["days_to_renewal"] <= max_days)]
    view = view.sort_values("risk_score", ascending=False)

    st.dataframe(
        pd.DataFrame({
            "account_id": view["account_id"],
            "company_name": view["company_name"],
            "ARR (₹)": view["arr_inr"].map(fmt_inr),
            "days_to_renewal": view["days_to_renewal"],
            "risk_tier": view["risk_tier"],
            "risk_score": view["risk_score"],
        }),
        hide_index=True,
        width="stretch",
        height=420,
    )

    if view.empty:
        st.info("No accounts match the current filters.")
        selected_row = None
    else:
        labels = {
            r.account_id: f"{r.company_name} · {r.risk_tier} · score {r.risk_score}"
            for r in view.itertuples()
        }
        selected_id = st.selectbox(
            "Select account (highest risk first)",
            options=view["account_id"].tolist(),
            format_func=lambda a: f"{a} — {labels[a]}",
            key="selected_account",
        )
        selected_row = view.loc[view["account_id"] == selected_id].iloc[0]

with right:
    st.subheader("AI Copilot & HITL Action Center")
    if selected_row is None:
        st.info("Adjust the filters to select an account.")
    else:
        render_action_center(selected_row, api_key, rm_id, live=inference_mode == LIVE_MODE)

st.divider()
render_audit_trail()
render_kpis(portfolio, kpi_slot)
