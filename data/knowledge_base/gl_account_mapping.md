# GL Account Mapping Specification (ERP Core -> Dynamics 365 Finance)

## Rule GL-01: German Domestic Sales Revenue
- ERP Cost Center `DE-MUN-SALES` maps to D365 Main Account `400000` (Domestic Revenue 19% VAT).
- Posting requires valid German tax group `DE-DOM-19`.

## Rule GL-02: EU Intra-Community B2B Reverse Charge
- Customer accounts with verified EU VAT ID outside Germany (`DE`) must map to D365 Main Account `412500` (EU B2B Reverse Charge).
- Tax code MUST be `EU-RC-0` (0% VAT). Posting `DE-DOM-19` on an EU reverse-charge invoice is a compliance violation and must be rejected into the Dead-Letter Queue (DLQ) for finance review.

## Rule GL-03: Unmapped Cost Center / Account Handling
- If an ERP ledger event references a GL code not present in the D365 Finance mapping table (e.g., `4100-DE-NEW`), the integration layer MUST NOT auto-substitute a default suspense account.
- Action: Route event to DLQ with error code `ERR_UNMAPPED_GL_ACCOUNT`, alert Finance Operations, and require a Finance Controller to approve the mapping table addition before replay.
