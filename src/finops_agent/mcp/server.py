"""MCP Server entrypoint exposing read-only ERP/D365 Finance inspection tools.

Run with: `python -m finops_agent.mcp.server`
Compatible with Claude Desktop and MCP-compliant clients.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from finops_agent.config import settings
from finops_agent.domain.models import Role
from finops_agent.mcp.tools import GovernedFinanceMCPTools


def build_mcp_server() -> Any:
    """Create and configure a FastMCP server exposing read-only finance tools."""
    from mcp.server.fastmcp import FastMCP  # type: ignore[import-not-found]

    mcp = FastMCP("finops-agent-finance-mcp")
    tools = GovernedFinanceMCPTools(settings.data_dir / "synthetic_ledger.json")

    @mcp.tool()
    def list_discrepancies(severity: Optional[str] = None) -> List[Dict[str, Any]]:
        """List open ERP-to-Dynamics 365 Finance synchronization discrepancies."""
        items = tools.list_discrepancies(Role.AI_AGENT, severity)
        return [d.model_dump(mode="json") for d in items]

    @mcp.tool()
    def get_discrepancy(discrepancy_id: str) -> Dict[str, Any]:
        """Inspect a specific ERP-to-D365 Finance discrepancy by ID (e.g., DISC-1001)."""
        return tools.get_discrepancy(discrepancy_id, Role.AI_AGENT).model_dump(mode="json")

    @mcp.tool()
    def lookup_account_mapping(erp_gl_code: str) -> Dict[str, Any]:
        """Check whether an ERP GL code has an active Dynamics 365 Finance Main Account mapping."""
        mapping = tools.lookup_account_mapping(erp_gl_code, Role.AI_AGENT)
        if mapping is None:
            return {"erp_gl_code": erp_gl_code, "mapped": False, "mapping": None}
        return {
            "erp_gl_code": erp_gl_code,
            "mapped": True,
            "mapping": mapping.model_dump(mode="json"),
        }

    return mcp


if __name__ == "__main__":
    server = build_mcp_server()
    server.run()
