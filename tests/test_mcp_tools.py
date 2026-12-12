"""Tests for governed MCP tools, RBAC enforcement, and immutable audit logging."""

from pathlib import Path

import pytest

from finops_agent.domain.models import Role
from finops_agent.mcp.tools import GovernedFinanceMCPTools, RBACViolationError

LEDGER_FILE = Path(__file__).resolve().parents[1] / "data" / "synthetic_ledger.json"


def test_ai_agent_can_read_discrepancies_and_mappings() -> None:
    tools = GovernedFinanceMCPTools(LEDGER_FILE)

    discrepancies = tools.list_discrepancies(actor_role=Role.AI_AGENT)
    assert len(discrepancies) == 4

    disc = tools.get_discrepancy("DISC-1001", actor_role=Role.AI_AGENT)
    assert disc.error_code == "ERR_UNMAPPED_GL_ACCOUNT"
    assert disc.variance_amount == 14250.00

    assert tools.lookup_account_mapping("4100-DE-NEW", actor_role=Role.AI_AGENT) is None
    mapped = tools.lookup_account_mapping("4125-EU-B2B", actor_role=Role.AI_AGENT)
    assert mapped is not None
    assert mapped.d365_account == "412500"
    assert mapped.expected_tax_code == "EU-RC-0"


def test_ai_agent_is_blocked_from_mutating_or_replaying_dlq() -> None:
    tools = GovernedFinanceMCPTools(LEDGER_FILE)

    with pytest.raises(RBACViolationError):
        tools.execute_dlq_replay(
            discrepancy_id="DISC-1001",
            payload={"suggested_d365_account": "400000"},
            actor_role=Role.AI_AGENT,
        )

    denied_entries = [entry for entry in tools.audit_log if not entry.allowed]
    assert len(denied_entries) == 1
    assert denied_entries[0].tool_name == "execute_dlq_replay"
    assert denied_entries[0].actor_role == Role.AI_AGENT


def test_finance_approver_can_authorize_dlq_replay() -> None:
    tools = GovernedFinanceMCPTools(LEDGER_FILE)

    result = tools.execute_dlq_replay(
        discrepancy_id="DISC-1001",
        payload={"suggested_d365_account": "400000"},
        actor_role=Role.FINANCE_APPROVER,
    )

    assert result["status"] == "QUEUED_FOR_REPLAY"
    assert result["discrepancy_id"] == "DISC-1001"
    assert any(
        e.tool_name == "execute_dlq_replay" and e.allowed and e.actor_role == Role.FINANCE_APPROVER
        for e in tools.audit_log
    )
