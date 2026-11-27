# B2B Renewal & Churn Copilot

A human-in-the-loop dashboard that flags at-risk merchant accounts, picks the approved retention playbook for each one, and drafts an outreach email for a Relationship Manager (RM) to review. Nothing is sent. Every customer-facing message needs an RM action. See [PRD.md](PRD.md) for product scope and guardrails, and [CLAUDE.md](CLAUDE.md) for engineering rules.

## Setup

```powershell
python -m pip install -r requirements.txt
Copy-Item .env.example .env   # then put a real key in ANTHROPIC_API_KEY
```

`.env` is git-ignored. Never commit it. The app and the evals read `ANTHROPIC_API_KEY` from the environment or from `.env`.

## Run the dashboard

```powershell
streamlit run src/app.py
```

## Public demo cost controls

- **Inference Mode (sidebar).** `Live API (Claude Haiku 5.5)` is the default. `Offline Demo Replay ($0 Cost)` serves drafts captured by `python evals.py --save-replay` (stored in `data/demo_replay.json`) and makes no API call. Accounts that need no model call (data quality, seasonality hold, no trigger) show their real route in both modes.
- **Cache.** A live brief is cached for one hour per account and playbook version, so repeat clicks cost $0.00. A playbook change misses the cache.
- **Session cap.** A browser session may trigger 5 uncached live drafts. After that, new accounts show a banner that points to replay mode. Re-opening an account already drafted in the session is free.
- **Limit of the cap.** It is per session, not per deployment. Many sessions can each spend their 5 drafts. Set a spend limit in the Anthropic console as the hard budget control, and treat the in-app cap as protection against casual overuse.

## Run the tests

```powershell
python -m pytest -q
```

The unit tests make no live API calls. They use a fake client.

## Run the live evals

```powershell
python evals.py
```

`evals.py` runs every account in `data/accounts_telemetry.csv` through the real drafting path against the Anthropic API. It makes one model call per account that reaches drafting, and it writes `eval_results.md`. It exits with code 0 only when every gate passes. Each run costs a few cents at current Haiku 5.5 rates.

The report holds account IDs, statuses, playbook IDs, token counts, cost, latency, and validator summaries. It holds no ticket text, merchant names, or draft text.

## Pipeline

```
Telemetry -> Risk Engine -> Seasonality hold -> Retrieval -> Haiku drafting -> Validator (G1/G4) -> Dashboard
```

| Stage | Module | Notes |
|---|---|---|
| Telemetry | `src/risk_engine.py` (`load_telemetry`) | Non-numeric values become NaN. NaN is never imputed as zero. |
| Risk Engine | `src/risk_engine.py` | Deterministic, versioned (`RULE_VERSION`). No LLM. |
| Seasonality hold | `src/rag_copilot.py` (`_draft`) | Usage drop with high NPS gets `Hold — Verify Maintenance Window with Ops`. No model call, $0.00. |
| Retrieval | `src/rag_copilot.py` | TF-IDF + cosine over `playbooks/*.md`, limited to triggered playbooks. |
| Drafting | `src/rag_copilot.py` | `claude-haiku-5-5`, `max_tokens=600`, cached system block. |
| Validation | `src/validator.py` | Numbers and terms must appear in the cited passage. Prohibited offers are blocked. |
| Audit | `src/audit.py` | Append-only JSONL with IDs, versions, validator result, cost, and cache counts. No draft or ticket text. |
| Dashboard | `src/app.py` | Streamlit HITL view. Approve, edit, reject, or escalate. Approval is logged locally. Nothing is sent. |

## Governance and retrieval notes

**Trigger-gated RAG eligibility.** Retrieval does not rank all playbooks. First it keeps only the playbooks whose P1 trigger the account meets:

- PB01 (API volume drop): MoM change worse than -25%.
- PB02 (unresolved escalations): 2 or more open P1 tickets, or a settlement delay of 5 or more days.
- PB03 (pre-renewal check): 30 or fewer days to renewal, and a Low or Medium risk tier.

TF-IDF then ranks only the eligible playbooks. If none is eligible, the account goes to manual review.

**`RETRIEVAL_MIN_SCORE` calibration (V1.1).** The G2 threshold is `RETRIEVAL_MIN_SCORE = 0.05`. It is a provisional placeholder, not a calibrated value. Calibration against the labeled retrieval evaluation set is planned for V1.1. Do not read the current value as a validated precision figure.

**DRAFT governance badge.** Each draft shows `DRAFT · Credit Risk & Legal approval pending` next to the cited playbook while that playbook's Status row begins with `DRAFT`. The badge is read from the playbook file. All three V1 playbooks are still `DRAFT: pending approval by Credit Risk and Legal`, so every V1 draft shows it. Credit Risk and Legal own the playbooks, and the badge clears only when they change that Status row.

## Playbooks

`playbooks/*.md` is the only source of commercial terms. Credit Risk and Legal own it. Do not edit playbook text to make a test pass. The retrieval index and the cached system block rebuild automatically when the playbook content hash changes.

## Iteration Log (V1.0 Prompt Tuning)

Both runs call the live API on the same 50 accounts (42 model calls). Only the static system prompt changed between them. The model, `max_tokens=600`, caching, and the validator are unchanged.

| Run | Validated | Blocked | Breakdown | p95 latency |
|---|---|---|---|---|
| 1 (Baseline) | 22 / 42 (52.4%) | 20 | 11 JSON schema failures, 4 raw ticket ID leaks, 5 ungrounded commercial-term blocks | 2,549 ms |
| 2 (Prompt Tuned) | 37 / 42 (88.1%) | 5 | 0 schema failures, 0 ticket leaks, 5 conservative word-level blocks (`refund`, `limit`, `rate`) caught by G1 before reaching RMs | 2,575 ms |

Run 2 used the prompt with the bullet-prefix rule in its earlier form (`"- "` prefix). Since then the prompt has been changed to plain-text items. The eval has not been re-run on that wording, so Run 2 figures describe the earlier prompt.

**Product Manager Note on V1 Trade-offs.** We deliberately did not add an LLM auto-retry loop. A retry on a validator block would protect draft yield at the cost of the p95 < 3,000 ms latency SLA and an extra model call for every blocked draft, and the RM still reviews every draft. We also accept conservative G1 blocks on ambiguous fintech terms such as `rate` and `limit`, because a false block costs an RM a few seconds and a false pass can put an unapproved term in front of a merchant. Contextual intent classification for these words is planned for V1.1, alongside Credit Risk & Legal sign-off on the DRAFT playbooks.

**Governance note for V1.1:** the `DRAFT` playbooks (PB01–PB03) and the compliance rules in the system prompt are drafted by engineering and have not been approved. V1.1 will include Credit Risk & Legal sign-off on both before any draft is treated as approved.

## Telemetry

Each draft records `cache_creation_input_tokens` and `cache_read_input_tokens`. The dashboard shows them in the telemetry pill, and the audit log stores them with each draft event.
