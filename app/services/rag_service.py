"""RAG service using ChromaDB for semantic retrieval of listening history
and trending tracks to enrich LLM prompts.
"""

import json
import logging
from typing import Any, Dict, List

from app.config import settings

logger = logging.getLogger(__name__)

_HISTORY_COLLECTION = "listening_history"
_TRENDING_COLLECTION = "trending_tracks"


def _get_client():
    """Return a persistent ChromaDB client."""
    import chromadb

    return chromadb.PersistentClient(path=settings.chroma_persist_directory)


def _get_or_create(collection_name: str):
    """Return (or create) a ChromaDB collection."""
    client = _get_client()
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


# ── Upsert helpers ────────────────────────────────────────────────────────────

def upsert_listening_history(history: Dict[str, Any]) -> None:
    """Store user listening history in the vector store."""
    if not settings.rag_enabled:
        return
    try:
        col = _get_or_create(_HISTORY_COLLECTION)
        docs, ids, metas = [], [], []
        for i, track in enumerate(history.get("tracks", [])):
            doc_id = f"hist_{i}"
            docs.append(track)
            ids.append(doc_id)
            metas.append({"source": history.get("source", "unknown")})
        if docs:
            col.upsert(documents=docs, ids=ids, metadatas=metas)
            logger.info("Upserted %d listening history entries into RAG.", len(docs))
    except Exception as exc:
        logger.warning("RAG upsert (history) failed: %s", exc)


def upsert_trending_tracks(trending: Dict[str, Any]) -> None:
    """Store trending tracks in the vector store."""
    if not settings.rag_enabled:
        return
    try:
        col = _get_or_create(_TRENDING_COLLECTION)
        docs, ids, metas = [], [], []
        for i, track in enumerate(trending.get("tracks", [])):
            doc_id = f"trend_{i}"
            docs.append(track)
            ids.append(doc_id)
            metas.append({"source": ",".join(trending.get("sources", []))})
        if docs:
            col.upsert(documents=docs, ids=ids, metadatas=metas)
            logger.info("Upserted %d trending entries into RAG.", len(docs))
    except Exception as exc:
        logger.warning("RAG upsert (trending) failed: %s", exc)


# ── Query helpers ─────────────────────────────────────────────────────────────

def query_similar_history(query: str, n_results: int = 10) -> List[str]:
    """Return history tracks semantically similar to *query*."""
    if not settings.rag_enabled:
        return []
    try:
        col = _get_or_create(_HISTORY_COLLECTION)
        count = col.count()
        if count == 0:
            return []
        results = col.query(
            query_texts=[query],
            n_results=min(n_results, count),
        )
        return results.get("documents", [[]])[0]
    except Exception as exc:
        logger.warning("RAG query (history) failed: %s", exc)
        return []


def query_similar_trending(query: str, n_results: int = 10) -> List[str]:
    """Return trending tracks semantically similar to *query*."""
    if not settings.rag_enabled:
        return []
    try:
        col = _get_or_create(_TRENDING_COLLECTION)
        count = col.count()
        if count == 0:
            return []
        results = col.query(
            query_texts=[query],
            n_results=min(n_results, count),
        )
        return results.get("documents", [[]])[0]
    except Exception as exc:
        logger.warning("RAG query (trending) failed: %s", exc)
        return []
