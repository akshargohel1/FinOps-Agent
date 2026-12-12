"""Lightweight, deterministic RAG retriever over Markdown accounting rules and runbooks.

Uses section-aware Markdown chunking and TF-IDF cosine similarity so the full RAG
pipeline runs deterministically in CI and offline environments without requiring an
external vector database container, while preserving a clean retriever interface for
pluggable dense vector stores (e.g., pgvector / Qdrant).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from finops_agent.domain.models import PolicyCitation

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_\-]{1,}")


def _tokenize(text: str) -> List[str]:
    tokens = _TOKEN_RE.findall(text.lower())
    expanded: List[str] = []
    for tok in tokens:
        expanded.append(tok)
        if "_" in tok or "-" in tok:
            for part in re.split(r"[_\-]+", tok):
                if len(part) >= 2:
                    expanded.append(part)
    return expanded


@dataclass(frozen=True)
class PolicyChunk:
    """Section-level chunk extracted from an accounting or runbook document."""

    source_file: str
    section: str
    content: str
    tokens: Counter[str]


class KnowledgeBaseRetriever:
    """Ingests Markdown knowledge base documents and retrieves top-k cited rules."""

    def __init__(self, knowledge_base_dir: Path) -> None:
        self.knowledge_base_dir = knowledge_base_dir
        self._chunks: List[PolicyChunk] = []
        self._idf: Dict[str, float] = {}
        self.ingest()

    @property
    def chunk_count(self) -> int:
        return len(self._chunks)

    def ingest(self) -> None:
        """Load and split Markdown documents by level-2 headings (`## `)."""
        chunks: List[PolicyChunk] = []
        if not self.knowledge_base_dir.exists():
            self._chunks = []
            self._idf = {}
            return

        for md_file in sorted(self.knowledge_base_dir.glob("*.md")):
            raw = md_file.read_text(encoding="utf-8")
            sections = re.split(r"(?m)^##\s+", raw)
            for idx, part in enumerate(sections):
                text = part.strip()
                if not text or (idx == 0 and text.startswith("#")):
                    continue
                lines = text.splitlines()
                heading = lines[0].strip()
                body = "\n".join(lines[1:]).strip()
                full_text = f"{heading}\n{body}".strip()
                chunks.append(
                    PolicyChunk(
                        source_file=md_file.name,
                        section=heading,
                        content=full_text,
                        tokens=Counter(_tokenize(full_text)),
                    )
                )

        self._chunks = chunks
        self._idf = self._compute_idf(chunks)

    @staticmethod
    def _compute_idf(chunks: List[PolicyChunk]) -> Dict[str, float]:
        doc_count = len(chunks)
        if doc_count == 0:
            return {}
        df: Counter[str] = Counter()
        for chunk in chunks:
            for term in chunk.tokens:
                df[term] += 1
        return {term: math.log((doc_count + 1) / (freq + 1)) + 1.0 for term, freq in df.items()}

    def _tfidf_vector(self, tokens: Counter[str]) -> Dict[str, float]:
        total = sum(tokens.values()) or 1
        return {
            term: (count / total) * self._idf.get(term, 1.0)
            for term, count in tokens.items()
        }

    @staticmethod
    def _cosine(vec_a: Dict[str, float], vec_b: Dict[str, float]) -> float:
        if not vec_a or not vec_b:
            return 0.0
        common = set(vec_a) & set(vec_b)
        dot = sum(vec_a[t] * vec_b[t] for t in common)
        norm_a = math.sqrt(sum(v * v for v in vec_a.values()))
        norm_b = math.sqrt(sum(v * v for v in vec_b.values()))
        if norm_a == 0.0 or norm_b == 0.0:
            return 0.0
        return dot / (norm_a * norm_b)

    def search(self, query: str, top_k: int = 3) -> List[PolicyCitation]:
        """Return top-k policy citations ranked by TF-IDF cosine similarity."""
        if not self._chunks or not query.strip():
            return []

        q_vec = self._tfidf_vector(Counter(_tokenize(query)))
        scored: List[tuple[float, PolicyChunk]] = []
        for chunk in self._chunks:
            c_vec = self._tfidf_vector(chunk.tokens)
            score = self._cosine(q_vec, c_vec)
            if score > 0.0:
                scored.append((score, chunk))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            PolicyCitation(
                source_file=chunk.source_file,
                section=chunk.section,
                content=chunk.content,
                score=round(min(score, 1.0), 4),
            )
            for score, chunk in scored[:top_k]
        ]
