"""Pluggable LLM synthesis layer with Anthropic Claude support and deterministic fallback.

When `FINOPS_ANTHROPIC_API_KEY` is configured and `langchain-anthropic` is installed,
root-cause summaries are enriched via Claude. Otherwise, a deterministic domain
synthesizer generates structured, reproducible output suitable for offline demos and CI.
"""

from __future__ import annotations

from typing import List, Optional

from finops_agent.config import settings
from finops_agent.domain.models import AccountMapping, Discrepancy, PolicyCitation, ProposedAction


class SynthesisEngine:
    """Synthesizes structured root-cause analysis and proposed corrective actions."""

    def synthesize(
        self,
        discrepancy: Discrepancy,
        mapping: Optional[AccountMapping],
        citations: List[PolicyCitation],
    ) -> tuple[str, ProposedAction]:
        """Return `(root_cause, proposed_action)` for a discrepancy."""
        root_cause, proposed_action = self._deterministic_synthesis(discrepancy, mapping, citations)

        if settings.anthropic_api_key:
            enriched = self._try_claude_enrichment(discrepancy, citations, root_cause)
            if enriched:
                root_cause = enriched

        return root_cause, proposed_action

    @staticmethod
    def _try_claude_enrichment(
        discrepancy: Discrepancy,
        citations: List[PolicyCitation],
        baseline_root_cause: str,
    ) -> Optional[str]:
        try:
            from langchain_anthropic import ChatAnthropic  # type: ignore[import-not-found]
        except ImportError:
            return None

        cited_rules = "\n".join(f"- [{c.source_file} :: {c.section}]" for c in citations)
        prompt = (
            "You are a senior ERP & Dynamics 365 Finance integration architect. "
            "Write a concise 2-sentence root-cause diagnosis grounded strictly in these facts.\n"
            f"Discrepancy: {discrepancy.model_dump_json()}\n"
            f"Cited Rules:\n{cited_rules}\n"
            f"Baseline Diagnosis: {baseline_root_cause}"
        )
        try:
            llm = ChatAnthropic(
                model=settings.anthropic_model,
                api_key=settings.anthropic_api_key,
                temperature=0.0,
                max_tokens=200,
            )
            response = llm.invoke(prompt)
            content = getattr(response, "content", None)
            return str(content).strip() if content else None
        except Exception:
            return None

    @staticmethod
    def _deterministic_synthesis(
        discrepancy: Discrepancy,
        mapping: Optional[AccountMapping],
        citations: List[PolicyCitation],
    ) -> tuple[str, ProposedAction]:
        rule_refs = ", ".join(c.section for c in citations[:2]) or "Internal Finance SOP"

        if discrepancy.error_code == "ERR_UNMAPPED_GL_ACCOUNT":
            root_cause = (
                f"ERP GL code '{discrepancy.erp_gl_code}' on document {discrepancy.document_id} "
                f"({discrepancy.erp_amount:.2f} {discrepancy.currency}) has no active Dynamics 365 "
                f"Finance Main Account mapping. Per {rule_refs}, auto-substitution to a suspense "
                "account is prohibited and the event was isolated in the DLQ."
            )
            action = ProposedAction(
                action_type="PROPOSE_GL_MAPPING_AND_DLQ_REPLAY",
                target_system="D365-Finance",
                requires_human_approval=True,
                payload={
                    "erp_gl_code": discrepancy.erp_gl_code,
                    "suggested_d365_account": "400000",
                    "legal_entity": discrepancy.legal_entity,
                    "dlq_topic": discrepancy.dlq_topic,
                    "idempotency_key": discrepancy.idempotency_key,
                },
                rationale=(
                    "Request Finance Controller approval to register GL mapping and replay "
                    f"{discrepancy.document_id} from {discrepancy.dlq_topic}."
                ),
            )
            return root_cause, action

        if discrepancy.error_code == "ERR_VAT_CODE_MISMATCH":
            expected_tax = mapping.expected_tax_code if mapping else "EU-RC-0"
            root_cause = (
                f"Document {discrepancy.document_id} (country '{discrepancy.customer_country}') "
                f"arrived with tax code '{discrepancy.tax_code}', conflicting with expected "
                f"'{expected_tax}' for EU B2B reverse charge ({rule_refs})."
            )
            action = ProposedAction(
                action_type="PROPOSE_TAX_CODE_CORRECTION",
                target_system="D365-Finance",
                requires_human_approval=True,
                payload={
                    "document_id": discrepancy.document_id,
                    "current_tax_code": discrepancy.tax_code,
                    "corrected_tax_code": expected_tax,
                    "d365_account": discrepancy.d365_account or "412500",
                },
                rationale=(
                    "Require Finance Approver sign-off to correct tax code to EU-RC-0 before "
                    "re-posting to D365 Finance."
                ),
            )
            return root_cause, action

        if discrepancy.error_code == "ERR_IDEMPOTENCY_CONFLICT":
            root_cause = (
                f"Idempotency key '{discrepancy.idempotency_key}' was replayed with a mutated "
                f"amount ({discrepancy.erp_amount:.2f} vs posted {discrepancy.d365_amount:.2f} "
                f"{discrepancy.currency}, delta {discrepancy.variance_amount:+.2f}). "
                f"Per {rule_refs}, posted financial vouchers must never be overwritten."
            )
            action = ProposedAction(
                action_type="PROPOSE_DELTA_ADJUSTMENT_JOURNAL",
                target_system="D365-Finance",
                requires_human_approval=True,
                payload={
                    "original_document_id": discrepancy.document_id,
                    "delta_amount": discrepancy.variance_amount,
                    "currency": discrepancy.currency,
                    "d365_account": discrepancy.d365_account or "400000",
                },
                rationale=(
                    "Draft a separate delta adjustment journal instead of mutating the posted "
                    "voucher; requires Finance Controller approval."
                ),
            )
            return root_cause, action

        # Default / ERR_FX_TOLERANCE_EXCEEDED
        root_cause = (
            f"Settlement {discrepancy.document_id} has a variance of "
            f"{discrepancy.variance_amount:+.2f} {discrepancy.currency}, exceeding the automated "
            f"0.05 EUR FX rounding threshold ({rule_refs})."
        )
        action = ProposedAction(
            action_type="PROPOSE_FX_VARIANCE_JOURNAL",
            target_system="D365-Finance",
            requires_human_approval=True,
            payload={
                "document_id": discrepancy.document_id,
                "fx_variance_amount": discrepancy.variance_amount,
                "currency": discrepancy.currency,
                "d365_account": "689000",
            },
            rationale=(
                "Route FX rounding variance exceeding 0.05 EUR to Treasury / Finance Approver."
            ),
        )
        return root_cause, action
