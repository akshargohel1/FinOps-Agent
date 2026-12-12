# Dead-Letter Queue (DLQ) Triage Runbook

## Procedure DLQ-01: Unmapped GL Account (`ERR_UNMAPPED_GL_ACCOUNT`)
1. Verify the source ERP cost center and invoice category.
2. Confirm the target D365 Finance Main Account in the Chart of Accounts.
3. Draft a mapping update request and queue the DLQ message for replay **only after** Finance Controller sign-off.

## Procedure DLQ-02: Tax Code Mismatch (`ERR_VAT_CODE_MISMATCH`)
1. Validate customer country code and EU VAT registration status.
2. Recompute expected tax code (`EU-RC-0` for EU B2B reverse charge, `DE-DOM-19` for domestic Germany).
3. Draft corrective invoice credit/re-post payload for human review.

## Procedure DLQ-03: Idempotency Conflict (`ERR_IDEMPOTENCY_CONFLICT`)
1. Compare original posted D365 voucher against incoming ERP event payload.
2. Never overwrite an already-posted financial voucher; propose a delta adjustment journal if the ERP amendment is legitimate.

## Procedure DLQ-04: FX Tolerance Exceeded (`ERR_FX_TOLERANCE_EXCEEDED`)
1. Compare ERP settlement FX rate against ECB reference rate on the posting date.
2. Draft FX variance adjustment journal to account `689000` pending Treasury approval.
