"""FastAPI application exposing ERP/D365 reconciliation triage, RAG, and approval endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query

from finops_agent import __version__
from finops_agent.agents.graph import ReconciliationOrchestrator
from finops_agent.config import settings
from finops_agent.domain.models import (
    ApprovalDecision,
    ApprovalStatus,
    AuditLogEntry,
    Discrepancy,
    PolicyCitation,
    Role,
    TriageReport,
)
from finops_agent.mcp.tools import GovernedFinanceMCPTools, RBACViolationError
from finops_agent.rag.retriever import KnowledgeBaseRetriever


def create_app(data_dir: Optional[Path] = None) -> FastAPI:
    """Application factory for testability and clean dependency wiring."""
    base_dir = data_dir or settings.data_dir
    mcp_tools = GovernedFinanceMCPTools(base_dir / "synthetic_ledger.json")
    retriever = KnowledgeBaseRetriever(base_dir / "knowledge_base")
    orchestrator = ReconciliationOrchestrator(mcp_tools=mcp_tools, retriever=retriever)
    reports_store: Dict[str, TriageReport] = {}

    api = FastAPI(
        title="FinOps-Agent API",
        version=__version__,
        description=(
            "Governed multi-agent ERP & Dynamics 365 Finance reconciliation service "
            "combining RAG policy retrieval, read-only MCP tool guardrails, LangGraph "
            "orchestration, and human-in-the-loop approval."
        ),
    )

    @api.get("/health")
    def health() -> Dict[str, object]:
        return {
            "status": "ok",
            "version": __version__,
            "rag_chunks_indexed": retriever.chunk_count,
            "langgraph_enabled": orchestrator.uses_langgraph,
            "read_only_mcp_enforced": settings.enforce_read_only_mcp,
        }

    @api.get("/api/v1/discrepancies", response_model=List[Discrepancy])
    def list_discrepancies(severity: Optional[str] = Query(default=None)) -> List[Discrepancy]:
        return mcp_tools.list_discrepancies(actor_role=Role.FINANCE_ANALYST, severity=severity)

    @api.post("/api/v1/triage/{discrepancy_id}", response_model=TriageReport)
    def run_triage(discrepancy_id: str) -> TriageReport:
        try:
            report = orchestrator.run(discrepancy_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        reports_store[discrepancy_id] = report
        return report

    @api.post("/api/v1/approvals/{discrepancy_id}", response_model=TriageReport)
    def decide_approval(discrepancy_id: str, decision: ApprovalDecision) -> TriageReport:
        report = reports_store.get(discrepancy_id)
        if report is None:
            raise HTTPException(
                status_code=404,
                detail=f"No pending triage report found for '{discrepancy_id}'. Run triage first.",
            )

        if decision.approver_role != Role.FINANCE_APPROVER:
            raise HTTPException(
                status_code=403,
                detail=(
                    "RBAC violation: only FINANCE_APPROVER may approve or reject "
                    "financial actions."
                ),
            )

        if decision.approve:
            try:
                mcp_tools.execute_dlq_replay(
                    discrepancy_id=discrepancy_id,
                    payload=report.proposed_action.payload,
                    actor_role=decision.approver_role,
                )
            except RBACViolationError as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
            report.approval_status = ApprovalStatus.APPROVED
        else:
            report.approval_status = ApprovalStatus.REJECTED

        report.approved_by = decision.approver_id
        report.approval_note = decision.note
        return report

    @api.get("/api/v1/rag/search", response_model=List[PolicyCitation])
    def search_policies(
        q: str = Query(..., min_length=2),
        top_k: int = Query(default=3, ge=1, le=10),
    ) -> List[PolicyCitation]:
        return retriever.search(query=q, top_k=top_k)

    @api.get("/api/v1/audit-log", response_model=List[AuditLogEntry])
    def get_audit_log() -> List[AuditLogEntry]:
        return mcp_tools.audit_log

    return api


app = create_app()
