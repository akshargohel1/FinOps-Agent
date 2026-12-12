"""Typed Pydantic v2 domain models for financial reconciliation workflows."""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class Role(str, Enum):
    AI_AGENT = "AI_AGENT"
    FINANCE_ANALYST = "FINANCE_ANALYST"
    FINANCE_APPROVER = "FINANCE_APPROVER"


class ApprovalStatus(str, Enum):
    PENDING_APPROVAL = "PENDING_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Discrepancy(BaseModel):
    """Financial synchronization discrepancy between ERP Core and Dynamics 365 Finance."""

    id: str
    error_code: str
    severity: Severity
    status: str = "OPEN"
    source_system: str
    target_system: str
    document_id: str
    idempotency_key: str
    legal_entity: str
    currency: str
    erp_amount: float
    d365_amount: float
    erp_gl_code: str
    d365_account: Optional[str] = None
    tax_code: str
    customer_country: str
    dlq_topic: str
    summary: str

    @property
    def variance_amount(self) -> float:
        return round(self.erp_amount - self.d365_amount, 2)


class AccountMapping(BaseModel):
    """Mapping between ERP GL code and Dynamics 365 Finance Main Account."""

    erp_gl_code: str
    d365_account: str
    description: str
    expected_tax_code: str


class PolicyCitation(BaseModel):
    """Retrieved RAG policy chunk with source metadata and relevance score."""

    source_file: str
    section: str
    content: str
    score: float = Field(ge=0.0, le=1.0)


class ProposedAction(BaseModel):
    """Draft corrective action requiring human approval before execution."""

    action_type: str
    target_system: str
    requires_human_approval: bool = True
    payload: Dict[str, Any] = Field(default_factory=dict)
    rationale: str


class AuditLogEntry(BaseModel):
    """Immutable audit record for governed MCP tool calls."""

    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    actor_role: Role
    tool_name: str
    arguments: Dict[str, Any]
    allowed: bool
    reason: Optional[str] = None


class TriageReport(BaseModel):
    """Structured output produced by the multi-agent reconciliation pipeline."""

    discrepancy_id: str
    document_id: str
    error_code: str
    severity: Severity
    root_cause: str
    variance_amount: float
    currency: str
    citations: List[PolicyCitation] = Field(default_factory=list)
    proposed_action: ProposedAction
    approval_status: ApprovalStatus = ApprovalStatus.PENDING_APPROVAL
    approved_by: Optional[str] = None
    approval_note: Optional[str] = None
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ApprovalDecision(BaseModel):
    """Human-in-the-loop approval or rejection decision."""

    approver_id: str = Field(min_length=2)
    approver_role: Role
    approve: bool
    note: str = ""
