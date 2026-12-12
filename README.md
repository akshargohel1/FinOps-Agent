# FinOps-Agent — Governed ERP & Dynamics 365 Finance Reconciliation Agent

[![CI](https://github.com/akshargohel1/FinOps-Agent/actions/workflows/ci.yml/badge.svg)](https://github.com/akshargohel1/FinOps-Agent/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-0F766E)
![MCP](https://img.shields.io/badge/Protocol-MCP-1E293B)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)

**FinOps-Agent** is a Python reference architecture for **governed Agentic AI in ERP-to-Finance operations**, built as the AI orchestration companion to [**FinBridge**](https://github.com/akshargohel1/FinBridge) (.NET 10, Apache Kafka, PostgreSQL, and zero-trust C# MCP server).

Rather than letting an LLM mutate financial ledgers directly, FinOps-Agent demonstrates how **multi-agent orchestration (LangGraph)**, **cited Policy RAG**, **read-only MCP tool guardrails**, and **human-in-the-loop RBAC approval** can safely automate root-cause triage for ERP ↔ Microsoft Dynamics 365 Finance synchronization discrepancies and Dead-Letter Queue (DLQ) failures.

> **Note:** All datasets, GL codes, invoices, and accounting runbooks in `data/` are 100% synthetic and modeled after common enterprise ERP-to-Dynamics 365 Finance integration failure modes.

---

## Architecture

```mermaid
flowchart LR
    API["FastAPI REST API / Client"] --> Graph["LangGraph Reconciliation Pipeline"]

    subgraph Agents["Multi-Agent Orchestration (LangGraph)"]
        Triage["1. TriageAgent\n(Read-Only MCP Inspection)"] --> Policy["2. PolicyRagAgent\n(SOP & Accounting Rule RAG)"]
        Policy --> Audit["3. AuditResolutionAgent\n(Root-Cause + Draft Payload)"]
    end

    Graph --> Triage
    Triage <--> MCP["Governed MCP Tool Layer\n(RBAC + Immutable Audit Log)"]
    MCP <--> Ledger[("Synthetic ERP / D365 Ledger\n& FinBridge MCP Interface")]
    Policy <--> RAG[("Policy Knowledge Base\nGL Rules • D365 SOPs • DLQ Runbooks")]
    Audit --> Gate{"Human-in-the-Loop Gate\n(FINANCE_APPROVER RBAC)"}
    Gate -->|Approved| Replay["Queued Corrective Action\n/ DLQ Replay"]
    Gate -->|Rejected| Hold["Audit Trail Preserved\n(No Ledger Mutation)"]
```

### Companion Relationship with FinBridge (.NET 10)
| Layer | Repository | Stack | Responsibility |
|---|---|---|---|
| **Transactional Finance Core** | [FinBridge](https://github.com/akshargohel1/FinBridge) | C# / .NET 10, Kafka (KRaft), PostgreSQL, C# MCP | Idempotent event processing, DLQ isolation, zero-trust C# MCP server |
| **AI Reconciliation & Triage** | **FinOps-Agent** (this repo) | Python, LangGraph, RAG, FastMCP, FastAPI | Policy-grounded root-cause diagnosis, cited SOP retrieval, human-gated resolution drafts |

---

## Key Engineering & Governance Capabilities

- **3-Agent LangGraph Workflow (`src/finops_agent/agents/graph.py`):**
  1. **TriageAgent:** Calls read-only MCP tools (`get_discrepancy`, `lookup_account_mapping`) to inspect failed ERP-to-D365 events and variance deltas.
  2. **PolicyRagAgent:** Queries a section-chunked Markdown knowledge base (`gl_account_mapping.md`, `d365_posting_rules.md`, `dlq_triage_runbook.md`) and attaches ranked source citations.
  3. **AuditResolutionAgent:** Produces a structured Pydantic `TriageReport` and draft corrective payload (optionally enriched via **Claude** when `FINOPS_ANTHROPIC_API_KEY` is set, with a deterministic local synthesizer for reproducible offline/CI runs).
- **Zero-Trust MCP Guardrails (`src/finops_agent/mcp/tools.py` & `server.py`):**
  - `AI_AGENT` actors are strictly read-only; attempting `execute_dlq_replay` raises `RBACViolationError` and writes a denied entry to the immutable audit log.
  - Exposes a standalone **FastMCP** server (`python -m finops_agent.mcp.server`) compatible with Claude Desktop and MCP clients.
- **Human-in-the-Loop Approval API (`src/finops_agent/api/app.py`):**
  - `POST /api/v1/approvals/{discrepancy_id}` enforces `FINANCE_APPROVER` role checks (`403 Forbidden` for `AI_AGENT` self-approval attempts).

---

## Supported Synthetic Discrepancy Scenarios

| ID | Error Code | Scenario | Proposed Governed Action |
|---|---|---|---|
| `DISC-1001` | `ERR_UNMAPPED_GL_ACCOUNT` | ERP GL code `4100-DE-NEW` missing in D365 Chart of Accounts | Propose GL mapping + DLQ replay |
| `DISC-1002` | `ERR_VAT_CODE_MISMATCH` | Swedish EU B2B invoice tagged with German `DE-DOM-19` instead of `EU-RC-0` | Propose tax code correction |
| `DISC-1003` | `ERR_IDEMPOTENCY_CONFLICT` | Duplicate idempotency key arrived with mutated amount (`+450.00 EUR`) | Propose delta adjustment journal (never overwrite posted voucher) |
| `DISC-1004` | `ERR_FX_TOLERANCE_EXCEEDED` | EUR/SEK settlement variance (`0.42 EUR`) exceeds `0.05 EUR` auto-tolerance | Propose FX variance journal to `689000` |

---

## Quick Start

### 1. Local Setup & Tests
```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Run linter and test suite
ruff check src tests
pytest --cov=finops_agent
```

### 2. Run the FastAPI Service
```bash
uvicorn finops_agent.api.app:app --reload
# Open interactive Swagger UI at http://localhost:8000/docs
```

### 3. Try an End-to-End Triage & Approval Flow
```bash
# 1. Inspect open ERP-to-D365 discrepancies
curl http://localhost:8000/api/v1/discrepancies

# 2. Run 3-agent LangGraph triage on DISC-1001
curl -X POST http://localhost:8000/api/v1/triage/DISC-1001

# 3. Approve as FINANCE_APPROVER (AI_AGENT role returns 403 Forbidden)
curl -X POST http://localhost:8000/api/v1/approvals/DISC-1001 \
  -H "Content-Type: application/json" \
  -d '{"approver_id": "controller@example.com", "approver_role": "FINANCE_APPROVER", "approve": true, "note": "Verified mapping"}'
```

### 4. Run the MCP Server (for Claude Desktop / MCP Clients)
```bash
python -m finops_agent.mcp.server
```

### 5. Run with Docker
```bash
docker compose up --build
```

---

## CI/CD Pipeline
GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request to `main`:
1. **Ruff** static lint & import-order verification (`ruff check src tests`)
2. **Pytest** unit & FastAPI integration suite with coverage reporting
3. **Docker image build** verification on Python 3.12-slim
