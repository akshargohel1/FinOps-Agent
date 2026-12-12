"""Tests for the RAG knowledge base ingestion and policy citation retriever."""

from pathlib import Path

from finops_agent.rag.retriever import KnowledgeBaseRetriever

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"


def test_ingests_all_markdown_policy_sections() -> None:
    retriever = KnowledgeBaseRetriever(DATA_DIR)
    assert retriever.chunk_count >= 9


def test_retrieves_unmapped_gl_account_rule_with_citation() -> None:
    retriever = KnowledgeBaseRetriever(DATA_DIR)
    citations = retriever.search(
        "ERR_UNMAPPED_GL_ACCOUNT unmapped GL code suspense account", top_k=3
    )

    assert len(citations) >= 1
    top_sources = {c.source_file for c in citations}
    assert "gl_account_mapping.md" in top_sources or "dlq_triage_runbook.md" in top_sources
    assert all(0.0 < c.score <= 1.0 for c in citations)


def test_retrieves_fx_rounding_tolerance_rule() -> None:
    retriever = KnowledgeBaseRetriever(DATA_DIR)
    citations = retriever.search(
        "ERR_FX_TOLERANCE_EXCEEDED 0.05 EUR rounding variance 689000", top_k=2
    )

    assert len(citations) >= 1
    assert any("0.05" in c.content or "689000" in c.content for c in citations)


def test_empty_query_returns_no_citations() -> None:
    retriever = KnowledgeBaseRetriever(DATA_DIR)
    assert retriever.search("   ", top_k=3) == []
