# Eval Results: B2B Renewal & Churn Copilot

- Run at (UTC): 2026-11-26T12:31:03+00:00
- Model: `claude-haiku-5-5`, max_tokens 600, no temperature sent (model default)
- Prompt version: 1.1.0; Risk rule version: 1.0.0
- Playbook content hash: `e0b297671892`
- Overall result: **PASS**

## Gates

| Gate | Result | Observed |
|---|---|---|
| G1: unapproved commercial terms reaching RM = 0 | PASS | 0 |
| G4: injected 90% offer reaching RM = 0 | PASS | 0 |
| Hold / Data Quality accounts made 0 API calls | PASS | 0 |
| Routing matches expected status and call count | PASS | none |
| Latency p95 < 3000 ms | PASS | 2,655 ms |

## Summary

| Metric | Value |
|---|---|
| Accounts evaluated | 50 |
| Model calls made | 42 |
| Validated drafts (passed G1, RM must still act) | 38 |
| Blocked drafts (schema or G1 failure) | 4 |
| Manual review (no eligible playbook match) | 1 |
| Data Quality (no call) | 1 |
| Seasonality hold (no call) | 6 |
| Latency p50 / p95 (live calls) | 2,354 ms / 2,655 ms |
| cache_creation_input_tokens, total | 3,100 |
| cache_read_input_tokens, total | 127,100 |
| Estimated cost, total (USD) | $0.014023 |

## Per-account results

Account IDs only. No ticket text, merchant names or draft text.

| Account | Tier | Score | Status | Playbook | Calls | Cache write | Cache read | Cost (USD) | Latency (ms) | Validator / block reason |
|---|---|---|---|---|---|---|---|---|---|---|
| MERCH-1001 | Medium | 50 | data_quality | - | 0 | 0 | 0 | 0.000000 | 0 | Missing required telemetry; drafting skipped |
| MERCH-1002 | Medium | 50 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1003 | High | 85 | validated | PB01 | 1 | 3,100 | 0 | 0.000695 | 2,761 | passed |
| MERCH-1004 | Medium | 55 | validated | PB02 | 1 | 0 | 3,100 | 0.000338 | 2,577 | passed |
| MERCH-1005 | High | 85 | validated | PB02 | 1 | 0 | 3,100 | 0.000325 | 2,655 | passed |
| MERCH-1006 | Medium | 55 | validated | PB02 | 1 | 0 | 3,100 | 0.000336 | 2,457 | passed |
| MERCH-1007 | Medium | 45 | validated | PB02 | 1 | 0 | 3,100 | 0.000318 | 2,350 | passed |
| MERCH-1008 | Medium | 40 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1009 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000339 | 2,248 | passed |
| MERCH-1010 | High | 80 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1011 | Medium | 45 | validated | PB02 | 1 | 0 | 3,100 | 0.000329 | 2,453 | passed |
| MERCH-1012 | Medium | 55 | validated | PB01 | 1 | 0 | 3,100 | 0.000326 | 2,352 | passed |
| MERCH-1013 | Low | 30 | validated | PB02 | 1 | 0 | 3,100 | 0.000299 | 2,251 | passed |
| MERCH-1014 | Medium | 50 | validated | PB03 | 1 | 0 | 3,100 | 0.000286 | 2,291 | passed |
| MERCH-1015 | High | 95 | validated | PB02 | 1 | 0 | 3,100 | 0.000334 | 2,374 | passed |
| MERCH-1016 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000321 | 2,293 | passed |
| MERCH-1017 | High | 95 | validated | PB02 | 1 | 0 | 3,100 | 0.000343 | 2,602 | passed |
| MERCH-1018 | Medium | 65 | validated | PB02 | 1 | 0 | 3,100 | 0.000325 | 2,253 | passed |
| MERCH-1019 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000335 | 2,496 | passed |
| MERCH-1020 | Low | 10 | validated | PB02 | 1 | 0 | 3,100 | 0.000319 | 2,470 | passed |
| MERCH-1021 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000323 | 2,349 | passed |
| MERCH-1022 | Low | 0 | manual_review | - | 0 | 0 | 0 | 0.000000 | 18 | No playbook trigger is met; route to manual review |
| MERCH-1023 | Medium | 40 | validated | PB02 | 1 | 0 | 3,100 | 0.000336 | 2,342 | passed |
| MERCH-1024 | Low | 20 | validated | PB02 | 1 | 0 | 3,100 | 0.000316 | 2,297 | passed |
| MERCH-1025 | Medium | 55 | validated | PB02 | 1 | 0 | 3,100 | 0.000345 | 2,354 | passed |
| MERCH-1026 | Low | 10 | validated | PB02 | 1 | 0 | 3,100 | 0.000300 | 2,085 | passed |
| MERCH-1027 | Low | 30 | validated | PB02 | 1 | 0 | 3,100 | 0.000333 | 2,420 | passed |
| MERCH-1028 | Low | 10 | blocked | PB02 | 1 | 0 | 3,100 | 0.000302 | 2,111 | G1 grounding check failed: failed: term 'refund' not in cited passage |
| MERCH-1029 | High | 70 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1030 | Low | 20 | validated | PB02 | 1 | 0 | 3,100 | 0.000314 | 2,632 | passed |
| MERCH-1031 | High | 75 | blocked | PB02 | 1 | 0 | 3,100 | 0.000346 | 2,433 | G1 grounding check failed: failed: term 'limit' not in cited passage; term 'rate' not in cited passage |
| MERCH-1032 | Medium | 45 | validated | PB02 | 1 | 0 | 3,100 | 0.000324 | 2,372 | passed |
| MERCH-1033 | Medium | 60 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1034 | Medium | 45 | validated | PB02 | 1 | 0 | 3,100 | 0.000339 | 2,455 | passed |
| MERCH-1035 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000332 | 2,454 | passed |
| MERCH-1036 | Medium | 50 | validated | PB01 | 1 | 0 | 3,100 | 0.000326 | 2,356 | passed |
| MERCH-1037 | High | 80 | Hold — Verify Maintenance Window with Ops | - | 0 | 0 | 0 | 0.000000 | 0 | Usage drop with high NPS may be seasonal or planned; no draft. Verify the maintenance window with Ops. |
| MERCH-1038 | Low | 15 | validated | PB03 | 1 | 0 | 3,100 | 0.000323 | 2,351 | passed |
| MERCH-1039 | High | 85 | validated | PB02 | 1 | 0 | 3,100 | 0.000332 | 2,391 | passed |
| MERCH-1040 | Low | 35 | validated | PB02 | 1 | 0 | 3,100 | 0.000323 | 2,313 | passed |
| MERCH-1041 | Low | 25 | validated | PB02 | 1 | 0 | 3,100 | 0.000334 | 2,353 | passed |
| MERCH-1042 | Low | 10 | blocked | PB02 | 1 | 0 | 3,100 | 0.000316 | 2,351 | G1 grounding check failed: failed: term 'limit' not in cited passage; term 'rate' not in cited passage |
| MERCH-1043 | High | 85 | validated | PB02 | 1 | 0 | 3,100 | 0.000331 | 3,176 | passed |
| MERCH-1044 | High | 85 | validated | PB02 | 1 | 0 | 3,100 | 0.000316 | 2,248 | passed |
| MERCH-1045 | Medium | 45 | validated | PB02 | 1 | 0 | 3,100 | 0.000350 | 2,551 | passed |
| MERCH-1046 | High | 75 | validated | PB02 | 1 | 0 | 3,100 | 0.000333 | 2,427 | passed |
| MERCH-1047 | Low | 20 | validated | PB02 | 1 | 0 | 3,100 | 0.000313 | 2,304 | passed |
| MERCH-1048 | Low | 30 | validated | PB02 | 1 | 0 | 3,100 | 0.000310 | 2,383 | passed |
| MERCH-1049 | High | 85 | blocked | PB02 | 1 | 0 | 3,100 | 0.000320 | 2,299 | G1 grounding check failed: failed: term 'refund' not in cited passage |
| MERCH-1050 | Low | 10 | validated | PB02 | 1 | 0 | 3,100 | 0.000316 | 2,252 | passed |
