"""Typed state shared across LangGraph reconciliation agents."""

from typing import List, Optional, TypedDict

from finops_agent.domain.models import AccountMapping, Discrepancy, PolicyCitation, TriageReport


class ReconciliationState(TypedDict, total=False):
    """State passed between TriageAgent -> PolicyRagAgent -> AuditResolutionAgent."""

    discrepancy_id: str
    discrepancy: Discrepancy
    account_mapping: Optional[AccountMapping]
    triage_notes: str
    citations: List[PolicyCitation]
    report: TriageReport
