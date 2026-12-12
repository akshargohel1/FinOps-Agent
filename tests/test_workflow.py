"""End-to-end tests for the 3-agent LangGraph reconciliation pipeline."""

from pathlib import Path

import pytest

from finops_agent.agents.graph import ReconciliationOrchestrator
from finops_agent.domain.models import ApprovalStatus
from finops_agent.mcp.tools import GovernedFinanceMCPTools
from finops_agent.rag.retriever import KnowledgeBaseRetriever

DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def _build_orchestrator() -> ReconciliationOrchestrator:
    tools = GovernedFinanceMCPTools(DATA_DIR / "synthetic_ledger.json")
    retriever = KnowledgeBaseRetriever(DATA_DIR / "knowledge_base")
    return ReconciliationOrchestrator(mcp_tools=tools, retriever=retriever)


@pytest.mark.parametrize(
    ("discrepancy_id", "expected_action_type"),
    [
        ("DISC-1001", "PROPOSE_GL_MAPPING_AND_DLQ_REPLAY"),
        ("DISC-1002", "PROPOSE_TAX_CODE_CORRECTION"),
        ("DISC-1003", "PROPOSE_DELTA_ADJUSTMENT_JOURNAL"),
        ("DISC-1004", "PROPOSE_FX_VARIANCE_JOURNAL"),
    ],
)
def test_orchestrator_triages_all_discrepancy_types(
    discrepancy_id: str, expected_action_type: str
) -> None:
    orchestrator = _build_orchestrator()
    report = orchestrator.run(discrepancy_id)

    assert report.discrepancy_id == discrepancy_id
    assert report.proposed_action.action_type == expected_action_type
    assert report.proposed_action.requires_human_approval is True
    assert report.approval_status == ApprovalStatus.PENDING_APPROVAL
    assert len(report.citations) >= 1
    assert report.root_cause
