"""Multi-agent reconciliation pipeline orchestrated via LangGraph StateGraph.

Workflow stages:
    1. TriageAgent          -> Inspects ERP/D365 discrepancy & GL mapping via governed MCP tools
    2. PolicyRagAgent       -> Retrieves cited accounting rules & DLQ runbooks via RAG
    3. AuditResolutionAgent -> Synthesizes root-cause report + draft payload gated by human approval
"""

from __future__ import annotations

from typing import Any, Dict

from finops_agent.agents.llm import SynthesisEngine
from finops_agent.agents.state import ReconciliationState
from finops_agent.domain.models import ApprovalStatus, Role, TriageReport
from finops_agent.mcp.tools import GovernedFinanceMCPTools
from finops_agent.rag.retriever import KnowledgeBaseRetriever


class ReconciliationOrchestrator:
    """Orchestrates the 3-agent ERP/D365 Finance reconciliation workflow."""

    def __init__(
        self,
        mcp_tools: GovernedFinanceMCPTools,
        retriever: KnowledgeBaseRetriever,
        synthesizer: SynthesisEngine | None = None,
    ) -> None:
        self.mcp_tools = mcp_tools
        self.retriever = retriever
        self.synthesizer = synthesizer or SynthesisEngine()
        self._compiled_graph = self._build_graph()

    def _triage_agent_node(self, state: ReconciliationState) -> Dict[str, Any]:
        """Agent 1: Inspects discrepancy & account mapping through read-only MCP tools."""
        discrepancy_id = state["discrepancy_id"]
        discrepancy = self.mcp_tools.get_discrepancy(discrepancy_id, actor_role=Role.AI_AGENT)
        mapping = self.mcp_tools.lookup_account_mapping(
            discrepancy.erp_gl_code, actor_role=Role.AI_AGENT
        )
        mapping_status = (
            f"mapped to D365 {mapping.d365_account} (expected tax {mapping.expected_tax_code})"
            if mapping
            else "UNMAPPED in D365 Finance"
        )
        notes = (
            f"Inspected {discrepancy.id} ({discrepancy.error_code}): "
            f"ERP GL '{discrepancy.erp_gl_code}' is {mapping_status}; "
            f"variance={discrepancy.variance_amount:+.2f} {discrepancy.currency}."
        )
        return {
            "discrepancy": discrepancy,
            "account_mapping": mapping,
            "triage_notes": notes,
        }

    def _policy_rag_agent_node(self, state: ReconciliationState) -> Dict[str, Any]:
        """Agent 2: Retrieves relevant accounting policies and DLQ runbooks with citations."""
        discrepancy = state["discrepancy"]
        query = (
            f"{discrepancy.error_code} {discrepancy.summary} "
            f"{discrepancy.tax_code} {discrepancy.erp_gl_code} human approval"
        )
        citations = self.retriever.search(query, top_k=3)
        return {"citations": citations}

    def _audit_resolution_agent_node(self, state: ReconciliationState) -> Dict[str, Any]:
        """Agent 3: Drafts auditable root-cause report and human-gated corrective payload."""
        discrepancy = state["discrepancy"]
        mapping = state.get("account_mapping")
        citations = state.get("citations", [])

        root_cause, proposed_action = self.synthesizer.synthesize(
            discrepancy=discrepancy,
            mapping=mapping,
            citations=citations,
        )

        # Hard governance invariant: AI agents may never bypass human approval
        proposed_action.requires_human_approval = True

        report = TriageReport(
            discrepancy_id=discrepancy.id,
            document_id=discrepancy.document_id,
            error_code=discrepancy.error_code,
            severity=discrepancy.severity,
            root_cause=root_cause,
            variance_amount=discrepancy.variance_amount,
            currency=discrepancy.currency,
            citations=citations,
            proposed_action=proposed_action,
            approval_status=ApprovalStatus.PENDING_APPROVAL,
        )
        return {"report": report}

    def _build_graph(self) -> Any:
        """Build a compiled LangGraph StateGraph when langgraph is available."""
        try:
            from langgraph.graph import END, START, StateGraph  # type: ignore[import-not-found]
        except ImportError:
            return None

        builder: Any = StateGraph(ReconciliationState)
        builder.add_node("triage_agent", self._triage_agent_node)
        builder.add_node("policy_rag_agent", self._policy_rag_agent_node)
        builder.add_node("audit_resolution_agent", self._audit_resolution_agent_node)

        builder.add_edge(START, "triage_agent")
        builder.add_edge("triage_agent", "policy_rag_agent")
        builder.add_edge("policy_rag_agent", "audit_resolution_agent")
        builder.add_edge("audit_resolution_agent", END)
        return builder.compile()

    @property
    def uses_langgraph(self) -> bool:
        return self._compiled_graph is not None

    def run(self, discrepancy_id: str) -> TriageReport:
        """Execute the 3-agent reconciliation workflow for a discrepancy ID."""
        initial_state: ReconciliationState = {"discrepancy_id": discrepancy_id}
        if self._compiled_graph is not None:
            final_state = self._compiled_graph.invoke(initial_state)
            return final_state["report"]

        # Deterministic fallback runner when running without optional langgraph package
        state: ReconciliationState = dict(initial_state)
        state.update(self._triage_agent_node(state))
        state.update(self._policy_rag_agent_node(state))
        state.update(self._audit_resolution_agent_node(state))
        return state["report"]
