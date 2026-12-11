"""Enterprise Hybrid RAG Engine for UAE Banking Policies, SOPs, Circulars & Incentives.

Architecture:
    1. Structure-Aware Chunking: Splits Markdown policy documents on `## ` clause
       boundaries while preserving YAML frontmatter metadata (`doc_id`, `category`,
       `effective_date`, `applies_to`) so regulatory rules are never cut mid-clause.
    2. Hybrid Retrieval (BM25 + Semantic Dense Vectors + Reciprocal Rank Fusion):
       - BM25 catches exact CBUAE terms, percentages, codes (`DBR 50%`, `AED 10,000`, `POL-CBUAE-001`).
       - Dense TF-IDF + SVD semantic vectors catch paraphrased intent ("early loan payoff penalty").
       - RRF combines both rankings cleanly without fragile score-scale tuning.
    3. Strict Grounding & Refusal: If top retrieval evidence falls below the minimum
       relevance floor, the engine refuses to fabricate a policy answer.

Real-Bank Migration Path:
    Swap the in-memory index with Azure AI Search / OpenSearch / pgvector + SharePoint
    document connector. The retrieval schema, metadata filters, citation contract, and
    eval harness remain 100% identical.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np
from rank_bm25 import BM25Okapi
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import normalize

from banking_os.config import settings


@dataclass
class PolicyChunk:
    chunk_id: str
    doc_id: str
    title: str
    category: str
    effective_date: str
    applies_to: str
    section: str
    content: str
    source_file: str

    @property
    def citation_tag(self) -> str:
        return f"[{self.doc_id} § {self.section}]"


@dataclass
class RetrievalHit:
    chunk: PolicyChunk
    rrf_score: float
    bm25_score: float
    semantic_score: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk.chunk_id,
            "doc_id": self.chunk.doc_id,
            "title": self.chunk.title,
            "category": self.chunk.category,
            "effective_date": self.chunk.effective_date,
            "section": self.chunk.section,
            "citation_tag": self.chunk.citation_tag,
            "rrf_score": round(self.rrf_score, 4),
            "bm25_score": round(self.bm25_score, 4),
            "semantic_score": round(self.semantic_score, 4),
            "content": self.chunk.content,
            "source_file": self.chunk.source_file,
        }


STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "how", "i", "if", "in", "into", "is", "it", "me", "my", "of", "on",
    "or", "our", "should", "that", "the", "their", "this", "to", "us", "we",
    "what", "when", "where", "which", "who", "why", "will", "with", "you", "your",
}


def _tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9%]+", text.lower()) if t not in STOPWORDS and len(t) > 1]


def _parse_markdown_policy(file_path: Path) -> list[PolicyChunk]:
    raw = file_path.read_text(encoding="utf-8")
    meta: dict[str, str] = {
        "doc_id": file_path.stem.upper(),
        "title": file_path.stem,
        "category": "Policy",
        "effective_date": "2026-01-01",
        "applies_to": "All Staff",
    }

    body = raw
    fm_match = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", raw, flags=re.DOTALL)
    if fm_match:
        fm_block, body = fm_match.group(1), fm_match.group(2)
        for line in fm_block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()

    # Split body into semantic sections on `## ` headers
    sections = re.split(r"(?m)^##\s+", body)
    chunks: list[PolicyChunk] = []
    sec_idx = 0
    for block in sections:
        block = block.strip()
        if not block or block.startswith("# "):
            continue
        lines = block.splitlines()
        section_title = lines[0].strip()
        section_body = "\n".join(lines[1:]).strip()
        if not section_body:
            continue
        sec_idx += 1
        chunks.append(
            PolicyChunk(
                chunk_id=f"{meta['doc_id']}-S{sec_idx}",
                doc_id=meta["doc_id"],
                title=meta["title"],
                category=meta["category"],
                effective_date=meta["effective_date"],
                applies_to=meta["applies_to"],
                section=section_title,
                content=section_body,
                source_file=file_path.name,
            )
        )
    return chunks


class HybridKnowledgeEngine:
    """In-memory Hybrid BM25 + Latent Semantic Vector RAG Engine with Strict Citations."""

    def __init__(self, knowledge_dir: Path | None = None) -> None:
        self.knowledge_dir = knowledge_dir or settings.knowledge_base_dir
        self.chunks: list[PolicyChunk] = []
        self._bm25: BM25Okapi | None = None
        self._vectorizer: TfidfVectorizer | None = None
        self._svd: TruncatedSVD | None = None
        self._dense_matrix: np.ndarray | None = None
        self._build_index()

    def _build_index(self) -> None:
        self.chunks = []
        if not self.knowledge_dir.exists():
            raise FileNotFoundError(f"Knowledge base directory not found: {self.knowledge_dir}")

        for md_file in sorted(self.knowledge_dir.glob("*.md")):
            self.chunks.extend(_parse_markdown_policy(md_file))

        if not self.chunks:
            raise ValueError(f"No policy chunks parsed from {self.knowledge_dir}")

        corpus_texts = [
            f"{c.doc_id} {c.title} {c.category} {c.section}\n{c.content}"
            for c in self.chunks
        ]

        # 1. Lexical BM25 index
        tokenized_corpus = [_tokenize(t) for t in corpus_texts]
        self._bm25 = BM25Okapi(tokenized_corpus)

        # 2. Semantic dense vector index (word + char_wb TF-IDF -> SVD dense embeddings)
        self._vectorizer = TfidfVectorizer(
            ngram_range=(1, 2),
            stop_words="english",
            sublinear_tf=True,
            min_df=1,
        )
        tfidf = self._vectorizer.fit_transform(corpus_texts)
        n_components = min(32, max(2, min(tfidf.shape) - 1))
        self._svd = TruncatedSVD(n_components=n_components, random_state=42)
        dense = self._svd.fit_transform(tfidf)
        self._dense_matrix = normalize(dense, norm="l2")

    def list_documents(self) -> list[dict[str, Any]]:
        docs: dict[str, dict[str, Any]] = {}
        for c in self.chunks:
            if c.doc_id not in docs:
                docs[c.doc_id] = {
                    "doc_id": c.doc_id,
                    "title": c.title,
                    "category": c.category,
                    "effective_date": c.effective_date,
                    "applies_to": c.applies_to,
                    "source_file": c.source_file,
                    "sections": [],
                }
            docs[c.doc_id]["sections"].append(c.section)
        return list(docs.values())

    def search(
        self,
        query: str,
        top_k: int = 4,
        category: str | None = None,
        doc_id: str | None = None,
    ) -> list[RetrievalHit]:
        assert self._bm25 is not None and self._vectorizer is not None
        assert self._svd is not None and self._dense_matrix is not None

        q_tokens = _tokenize(query)
        bm25_scores = np.asarray(self._bm25.get_scores(q_tokens), dtype=float)

        q_tfidf = self._vectorizer.transform([query])
        if q_tfidf.nnz == 0:
            sem_scores = np.zeros(len(self.chunks), dtype=float)
        else:
            q_dense = normalize(self._svd.transform(q_tfidf), norm="l2")
            sem_scores = (self._dense_matrix @ q_dense.T).ravel()

        # Metadata pre-filter mask
        valid_indices = [
            i
            for i, c in enumerate(self.chunks)
            if (not category or c.category.lower() == category.lower())
            and (not doc_id or c.doc_id.upper() == doc_id.upper())
        ]
        if not valid_indices:
            return []

        # Rank within valid indices
        bm25_ranked = sorted(valid_indices, key=lambda i: bm25_scores[i], reverse=True)
        sem_ranked = sorted(valid_indices, key=lambda i: sem_scores[i], reverse=True)

        bm25_rank_map = {idx: r + 1 for r, idx in enumerate(bm25_ranked)}
        sem_rank_map = {idx: r + 1 for r, idx in enumerate(sem_ranked)}

        k_rrf = 60.0
        hits: list[RetrievalHit] = []
        for idx in valid_indices:
            rrf = (1.0 / (k_rrf + bm25_rank_map[idx])) + (1.0 / (k_rrf + sem_rank_map[idx]))
            hits.append(
                RetrievalHit(
                    chunk=self.chunks[idx],
                    rrf_score=float(rrf),
                    bm25_score=float(bm25_scores[idx]),
                    semantic_score=float(sem_scores[idx]),
                )
            )

        hits.sort(key=lambda h: (h.rrf_score, h.bm25_score), reverse=True)
        return hits[:top_k]

    def answer_with_citations(
        self,
        query: str,
        top_k: int = 3,
        category: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve relevant policy clauses and produce a strictly grounded,
        citation-backed response (or explicit compliance refusal if ungrounded).
        """
        hits = self.search(query=query, top_k=top_k, category=category)

        # Grounding gate: require meaningful lexical OR semantic signal
        if not hits or (hits[0].bm25_score < 0.85 and hits[0].semantic_score < 0.35):
            return {
                "query": query,
                "grounded": False,
                "answer": (
                    "I could not find an authoritative policy, SOP, or CBUAE circular in the "
                    "bank's Knowledge Base covering this question. Per compliance guidelines, "
                    "I cannot speculate on fees, limits, or regulatory rules without a verified source."
                ),
                "citations": [],
            }

        # Filter to genuinely relevant hits (avoid padding noisy low-relevance chunks)
        strong_hits = [
            h for i, h in enumerate(hits)
            if i == 0 or h.bm25_score >= 0.80 or h.semantic_score >= 0.32
        ]

        # Build clean, auditable, citation-tagged response with proper structured bullets
        key_points: list[dict[str, Any]] = []
        lines: list[str] = []
        for h in strong_hits:
            sec_lines = [ln.strip() for ln in h.chunk.content.splitlines() if ln.strip()]
            cleaned_bullets: list[str] = []
            for ln in sec_lines:
                if ln.startswith("- "):
                    cleaned_bullets.append(ln[2:].strip())
                elif re.match(r"^\d+\.\s+", ln):
                    cleaned_bullets.append(re.sub(r"^\d+\.\s+", "", ln).strip())
                else:
                    cleaned_bullets.append(ln)
            top_bullets = cleaned_bullets[:4]
            key_points.append(
                {
                    "doc_id": h.chunk.doc_id,
                    "title": h.chunk.title,
                    "section": h.chunk.section,
                    "category": h.chunk.category,
                    "effective_date": h.chunk.effective_date,
                    "citation_tag": h.chunk.citation_tag,
                    "bullets": top_bullets,
                }
            )
            lines.append(f"### {h.chunk.section} {h.chunk.citation_tag}")
            for b in top_bullets:
                lines.append(f"- {b}")
            lines.append("")

        return {
            "query": query,
            "grounded": True,
            "answer": "\n".join(lines).strip(),
            "key_points": key_points,
            "citations": [h.to_dict() for h in strong_hits],
        }


# Singleton lazy loader for FastAPI & Copilots
_rag_singleton: HybridKnowledgeEngine | None = None


def get_knowledge_engine() -> HybridKnowledgeEngine:
    global _rag_singleton
    if _rag_singleton is None:
        _rag_singleton = HybridKnowledgeEngine()
    return _rag_singleton
