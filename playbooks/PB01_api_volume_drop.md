# PB01: API Volume Drop Retention Playbook

| Field | Value |
|---|---|
| Playbook ID | PB01 |
| Playbook version | 1.0 |
| Status | DRAFT: pending approval by Credit Risk and Legal |
| Applies to | Merchants with payment API integrations |

## PB01-P1: Trigger

This playbook applies when an account's API volume month-over-month change is a drop of more than 25% (`api_volume_mom_change_pct < -25.0`).

Do not apply this playbook when the drop falls inside a declared Ops maintenance window. Those accounts are handled as `PLANNED_MAINTENANCE_SUSPECTED`.

## PB01-P2: Approved Commercial Offer

The following offer is approved for accounts that meet the eligibility rule in PB01-P3:

1. **Free 30-day Sandbox Engineering Audit.** The company provides a no-cost engineering audit of the merchant's API integration in a sandbox environment for 30 days.
2. **10% platform fee credit for next quarter.** A 10% credit on platform fees for the next calendar quarter.

## PB01-P3: Eligibility Rule

- The 10% platform fee credit (PB01-P2, item 2) is strictly eligible ONLY if the account's ARR is greater than ₹50,00,000 (₹50 lakh).
- If the account's ARR is ₹50,00,000 or less, offer the Free 30-day Sandbox Engineering Audit only. Do not mention the platform fee credit in the draft.
- If ARR is missing, the account goes to the Data Quality queue. No offer is drafted.

## PB01-P4: Drafting Notes

- State the offer only in the terms written in PB01-P2 and PB01-P3.
- Do not promise outcomes, timelines beyond those stated here, or any term not listed in this playbook.
- Do not describe the fee credit as a waiver, discount, or rebate.
