from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

KB_DIR = Path(__file__).resolve().parent.parent / "knowledge_base"


@dataclass
class KnowledgeChunk:
    doc_id: str
    source: str
    title: str
    section: str
    content: str
    metadata: dict[str, Any]


# Synonym expansion helps Hindi/Hinglish queries match English policy docs cleanly.
MULTILINGUAL_ALIASES: dict[str, str] = {
    "kharcha": "cost price estimate charge fee rupay",
    "kitna": "how much cost price fee",
    "paisa": "cost price fee payment",
    "paise": "cost price fee payment",
    "charge": "cost price fee inspection",
    "cost": "cost price estimate fee inspection",
    "price": "cost price estimate fee inspection",
    "jalne": "burning smell smoke sparks fire switch off",
    "jal": "burning smell smoke sparks",
    "badbu": "burning smell smoke",
    "dhua": "smoke burning smell",
    "spark": "sparks burning smell electrical",
    "current": "electric shock safety switch off",
    "cancel": "cancellation cancel waitlist",
    "radd": "cancellation cancel",
    "band": "cancel stop switch off",
    "reschedule": "reschedule slot time change",
    "badalna": "reschedule slot time change",
    "samay": "time slot hours availability",
    "baje": "time slot hours",
    "dopahar": "afternoon lunch 12:00 14:00 16:00 slot",
    "lunch": "afternoon 12:00 14:00 16:00 slot",
    "kal": "tomorrow slot",
    "parso": "day after tomorrow slot",
    "taiyari": "preparation checklist access",
    "prepare": "preparation checklist access",
    "warranty": "warranty parts workmanship",
    "do not call": "opt out dnd do not call",
    "mat karo": "opt out dnd do not call",
}


def _expand_query(query: str) -> str:
    lowered = query.lower()
    extras = [exp for key, exp in MULTILINGUAL_ALIASES.items() if key in lowered]
    return f"{query} {' '.join(extras)}".strip()


class KnowledgeBaseRAG:
    """Local vector RAG index over knowledge_base/*.md with citations."""

    def __init__(self, kb_dir: Path = KB_DIR) -> None:
        self.kb_dir = kb_dir
        self.chunks: list[KnowledgeChunk] = []
        self.word_vectorizer: TfidfVectorizer | None = None
        self.char_vectorizer: TfidfVectorizer | None = None
        self.word_matrix = None
        self.char_matrix = None
        self._gemini_embeddings = None
        self._chunk_vectors: np.ndarray | None = None
        self.reload()

    def reload(self) -> None:
        """Load markdown files, split into section-aware chunks, and build vector index."""
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=520,
            chunk_overlap=80,
            separators=["\n## ", "\n### ", "\n- ", "\n\n", "\n", " "],
        )
        chunks: list[KnowledgeChunk] = []
        if self.kb_dir.exists():
            for path in sorted(self.kb_dir.glob("*.md")):
                raw = path.read_text(encoding="utf-8")
                title_match = re.search(r"^#\s+(.+)$", raw, flags=re.MULTILINE)
                title = title_match.group(1).strip() if title_match else path.stem
                sections = re.split(r"(?=^##\s+)", raw, flags=re.MULTILINE)
                chunk_idx = 0
                for sec in sections:
                    sec = sec.strip()
                    if not sec:
                        continue
                    sec_match = re.search(r"^##\s+(.+)$", sec, flags=re.MULTILINE)
                    sec_title = sec_match.group(1).strip() if sec_match else title
                    for piece in splitter.split_text(sec):
                        piece = piece.strip()
                        if not piece:
                            continue
                        chunk_idx += 1
                        chunks.append(
                            KnowledgeChunk(
                                doc_id=f"{path.stem}#{chunk_idx}",
                                source=f"knowledge_base/{path.name}",
                                title=title,
                                section=sec_title,
                                content=piece,
                                metadata={
                                    "source": f"knowledge_base/{path.name}",
                                    "title": title,
                                    "section": sec_title,
                                    "chunk_index": chunk_idx,
                                },
                            )
                        )

        self.chunks = chunks
        if not chunks:
            self.word_vectorizer = None
            self.char_vectorizer = None
            self.word_matrix = None
            self.char_matrix = None
            return

        corpus = [f"{c.title} | {c.section}\n{c.content}" for c in chunks]
        self.word_vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english")
        self.char_vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        self.word_matrix = self.word_vectorizer.fit_transform(corpus)
        self.char_matrix = self.char_vectorizer.fit_transform(corpus)
        self._chunk_vectors = None

    def _maybe_dense_scores(self, query: str) -> np.ndarray | None:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or os.getenv("SHRAMII_DISABLE_LIVE_EMBEDDINGS") == "1":
            return None
        try:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings

            if self._gemini_embeddings is None:
                self._gemini_embeddings = GoogleGenerativeAIEmbeddings(
                    model="models/text-embedding-004",
                    google_api_key=api_key,
                )
            if self._chunk_vectors is None:
                texts = [f"{c.section}: {c.content}" for c in self.chunks]
                self._chunk_vectors = np.array(self._gemini_embeddings.embed_documents(texts), dtype=float)
            q_vec = np.array(self._gemini_embeddings.embed_query(query), dtype=float).reshape(1, -1)
            return cosine_similarity(q_vec, self._chunk_vectors)[0]
        except Exception:
            return None

    def retrieve(self, query: str, top_k: int = 3) -> dict[str, Any]:
        """Retrieve top-k knowledge chunks with similarity scores and source citations."""
        if not self.chunks or not query.strip():
            return {"query": query, "results": [], "citations": [], "max_score": 0.0}

        expanded = _expand_query(query)
        q_word = self.word_vectorizer.transform([expanded])
        q_char = self.char_vectorizer.transform([expanded])
        word_scores = cosine_similarity(q_word, self.word_matrix)[0]
        char_scores = cosine_similarity(q_char, self.char_matrix)[0]
        scores = 0.7 * word_scores + 0.3 * char_scores

        dense_scores = self._maybe_dense_scores(query)
        if dense_scores is not None and len(dense_scores) == len(scores):
            scores = 0.55 * dense_scores + 0.45 * scores

        order = np.argsort(scores)[::-1][:top_k]
        results = []
        citations = []
        for idx in order:
            score = float(scores[idx])
            if score < 0.03:
                continue
            chunk = self.chunks[int(idx)]
            citation = f"{chunk.source} ({chunk.section})"
            results.append(
                {
                    "doc_id": chunk.doc_id,
                    "source": chunk.source,
                    "title": chunk.title,
                    "section": chunk.section,
                    "content": chunk.content,
                    "score": round(score, 4),
                    "citation": citation,
                }
            )
            if citation not in citations:
                citations.append(citation)

        max_score = results[0]["score"] if results else 0.0
        return {
            "query": query,
            "results": results,
            "citations": citations,
            "max_score": max_score,
            "retriever": "hybrid-gemini-tfidf" if dense_scores is not None else "local-tfidf-vector",
        }


_rag_singleton: KnowledgeBaseRAG | None = None


def get_rag() -> KnowledgeBaseRAG:
    global _rag_singleton
    if _rag_singleton is None:
        _rag_singleton = KnowledgeBaseRAG()
    return _rag_singleton
