"""Governed MCP toolset enforcing read-only RBAC guardrails and full audit logging.

Designed to mirror the zero-trust governance model of FinBridge's C# MCP server:
- AI_AGENT actors may invoke read-only inspection tools only.
- Mutating operations (e.g., posting a journal or replaying a DLQ event) are
  explicitly denied for AI_AGENT actors and require FINANCE_APPROVER authorization.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from finops_agent.domain.models import AccountMapping, AuditLogEntry, Discrepancy, Role


class RBACViolationError(PermissionError):
    """Raised when an actor attempts a tool invocation outside its RBAC permissions."""


class GovernedFinanceMCPTools:
    """In-process governed MCP tool backend over synthetic ERP & D365 Finance data."""

    def __init__(self, ledger_file: Path) -> None:
        self.ledger_file = ledger_file
        self._discrepancies: Dict[str, Discrepancy] = {}
        self._mappings: Dict[str, AccountMapping] = {}
        self._audit_log: List[AuditLogEntry] = []
        self._load_data()

    def _load_data(self) -> None:
        raw = json.loads(self.ledger_file.read_text(encoding="utf-8"))
        self._discrepancies = {
            item["id"]: Discrepancy.model_validate(item) for item in raw.get("discrepancies", [])
        }
        self._mappings = {
            code: AccountMapping(erp_gl_code=code, **mapping)
            for code, mapping in raw.get("account_mappings", {}).items()
        }

    def _record_audit(
        self,
        actor_role: Role,
        tool_name: str,
        arguments: Dict[str, Any],
        allowed: bool,
        reason: Optional[str] = None,
    ) -> None:
        self._audit_log.append(
            AuditLogEntry(
                actor_role=actor_role,
                tool_name=tool_name,
                arguments=arguments,
                allowed=allowed,
                reason=reason,
            )
        )

    @property
    def audit_log(self) -> List[AuditLogEntry]:
        return list(self._audit_log)

    def list_discrepancies(
        self,
        actor_role: Role = Role.AI_AGENT,
        severity: Optional[str] = None,
    ) -> List[Discrepancy]:
        """Read-only MCP tool: list open ERP-to-D365 Finance discrepancies."""
        self._record_audit(actor_role, "list_discrepancies", {"severity": severity}, allowed=True)
        items = list(self._discrepancies.values())
        if severity:
            items = [d for d in items if d.severity.value == severity.upper()]
        return items

    def get_discrepancy(self, discrepancy_id: str, actor_role: Role = Role.AI_AGENT) -> Discrepancy:
        """Read-only MCP tool: fetch a single discrepancy by ID."""
        self._record_audit(
            actor_role,
            "get_discrepancy",
            {"discrepancy_id": discrepancy_id},
            allowed=True,
        )
        if discrepancy_id not in self._discrepancies:
            raise KeyError(f"Discrepancy '{discrepancy_id}' not found")
        return self._discrepancies[discrepancy_id]

    def lookup_account_mapping(
        self,
        erp_gl_code: str,
        actor_role: Role = Role.AI_AGENT,
    ) -> Optional[AccountMapping]:
        """Read-only MCP tool: look up D365 Finance Main Account mapping for an ERP GL code."""
        self._record_audit(
            actor_role,
            "lookup_account_mapping",
            {"erp_gl_code": erp_gl_code},
            allowed=True,
        )
        return self._mappings.get(erp_gl_code)

    def execute_dlq_replay(
        self,
        discrepancy_id: str,
        payload: Dict[str, Any],
        actor_role: Role = Role.AI_AGENT,
    ) -> Dict[str, Any]:
        """Mutating MCP tool: strictly blocked for AI_AGENT; requires FINANCE_APPROVER."""
        if actor_role != Role.FINANCE_APPROVER:
            reason = (
                f"RBAC guardrail: role '{actor_role.value}' is not permitted to mutate "
                "financial ledgers or replay DLQ events. FINANCE_APPROVER required."
            )
            self._record_audit(
                actor_role,
                "execute_dlq_replay",
                {"discrepancy_id": discrepancy_id, "payload_keys": sorted(payload.keys())},
                allowed=False,
                reason=reason,
            )
            raise RBACViolationError(reason)

        discrepancy = self.get_discrepancy(discrepancy_id, actor_role=actor_role)
        self._record_audit(
            actor_role,
            "execute_dlq_replay",
            {"discrepancy_id": discrepancy_id},
            allowed=True,
            reason="Approved by FINANCE_APPROVER",
        )
        return {
            "status": "QUEUED_FOR_REPLAY",
            "discrepancy_id": discrepancy.id,
            "document_id": discrepancy.document_id,
            "dlq_topic": discrepancy.dlq_topic,
            "payload": payload,
        }
