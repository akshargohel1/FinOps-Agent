"""Integration tests for the FastAPI REST endpoints and approval governance."""

from fastapi.testclient import TestClient

from finops_agent.api.app import create_app


def test_health_and_discrepancy_listing() -> None:
    client = TestClient(create_app())

    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["rag_chunks_indexed"] >= 9
    assert body["read_only_mcp_enforced"] is True

    listing = client.get("/api/v1/discrepancies")
    assert listing.status_code == 200
    assert len(listing.json()) == 4

    critical = client.get("/api/v1/discrepancies?severity=CRITICAL")
    assert critical.status_code == 200
    assert len(critical.json()) == 1
    assert critical.json()[0]["id"] == "DISC-1003"


def test_triage_and_human_in_the_loop_approval_flow() -> None:
    client = TestClient(create_app())

    triage = client.post("/api/v1/triage/DISC-1002")
    assert triage.status_code == 200
    report = triage.json()
    assert report["approval_status"] == "PENDING_APPROVAL"
    assert report["proposed_action"]["action_type"] == "PROPOSE_TAX_CODE_CORRECTION"
    assert report["proposed_action"]["payload"]["corrected_tax_code"] == "EU-RC-0"

    # AI_AGENT must be rejected from self-approving
    denied = client.post(
        "/api/v1/approvals/DISC-1002",
        json={
            "approver_id": "agent-bot",
            "approver_role": "AI_AGENT",
            "approve": True,
            "note": "Attempting self-approval",
        },
    )
    assert denied.status_code == 403

    # FINANCE_APPROVER can approve
    approved = client.post(
        "/api/v1/approvals/DISC-1002",
        json={
            "approver_id": "finance.controller@example.com",
            "approver_role": "FINANCE_APPROVER",
            "approve": True,
            "note": "Verified EU VAT ID; approved tax code fix.",
        },
    )
    assert approved.status_code == 200
    approved_body = approved.json()
    assert approved_body["approval_status"] == "APPROVED"
    assert approved_body["approved_by"] == "finance.controller@example.com"

    # Audit log captures MCP invocations
    audit = client.get("/api/v1/audit-log")
    assert audit.status_code == 200
    assert len(audit.json()) >= 3


def test_rag_search_and_404_handling() -> None:
    client = TestClient(create_app())

    rag = client.get("/api/v1/rag/search?q=idempotency+conflict&top_k=2")
    assert rag.status_code == 200
    assert len(rag.json()) >= 1

    missing = client.post("/api/v1/triage/DISC-9999")
    assert missing.status_code == 404
