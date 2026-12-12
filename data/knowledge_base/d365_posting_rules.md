# Dynamics 365 Finance Posting & Reconciliation Rules

## Rule FIN-01: Idempotency & Duplicate Protection
- Every ERP-to-D365 financial voucher carries a deterministic `idempotency_key` (`{source_system}:{document_id}:{revision}`).
- If a duplicate key arrives with an identical payload hash, the consumer safely ignores it as an idempotent replay.
- If a duplicate key arrives with a **different amount or line-item hash**, the consumer MUST block posting and raise `ERR_IDEMPOTENCY_CONFLICT` for manual audit.

## Rule FIN-02: Foreign Exchange (FX) Rounding Tolerance
- Multi-currency settlements (EUR / SEK / NOK / GBP) between ERP sub-ledgers and D365 Finance allow an automatic FX rounding delta up to **0.05 EUR** posted to account `689000` (FX Rounding Variance).
- Any variance exceeding **0.05 EUR** (`ERR_FX_TOLERANCE_EXCEEDED`) requires Treasury / Finance Controller approval before posting an adjustment journal.

## Rule FIN-03: Human-in-the-Loop Governance
- AI agents operating on financial workflows are strictly **read-only** against production ERP and D365 Finance ledgers.
- Agents may diagnose root cause, cite accounting rules, and draft a corrective journal or replay payload, but **no financial mutation or DLQ replay** may execute without explicit human approval (`APPROVER` role).
