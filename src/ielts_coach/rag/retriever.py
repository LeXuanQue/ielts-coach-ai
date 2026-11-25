"""RAG core (owner: leader): find the chunks most relevant to a query.

Guide: docs/LEARNING.md. Tests:
    uv run pytest tests/unit/test_retriever.py -m needs_rag_core -x
"""

from typing import Any

from ielts_coach.rag.store import ChunkStore
from ielts_coach.schemas import RetrievedChunk

# The only metadata fields callers may filter on (they are stored on every chunk).
ALLOWED_FILTER_KEYS = frozenset({"topic", "difficulty"})


def _build_where(filters: dict[str, str] | None) -> dict[str, Any] | None:
    """Turn ``filters`` into a Chroma ``where`` clause (or ``None`` for no filtering)."""
    if not filters:
        return None
    unknown = sorted(set(filters) - ALLOWED_FILTER_KEYS)
    if unknown:
        allowed = ", ".join(sorted(ALLOWED_FILTER_KEYS))
        raise ValueError(f"unknown filter key(s) {unknown}; allowed: {allowed}")
    conditions = [{key: filters[key]} for key in sorted(filters)]
    # Chroma wants a bare condition for one filter and an explicit $and for several.
    return conditions[0] if len(conditions) == 1 else {"$and": conditions}


def retrieve(
    query: str,
    k: int = 3,
    filters: dict[str, str] | None = None,
    min_score: float | None = None,
    *,
    store: ChunkStore,
) -> list[RetrievedChunk]:
    """Return the ``k`` chunks whose meaning is closest to ``query``, best first.

    Dense retrieval in one paragraph: the query is embedded with the SAME model as the
    chunks, and the vector database returns the stored vectors nearest to it. "Nearest"
    here is cosine distance; ``RetrievedChunk.score`` is cosine similarity
    (``1 - distance``), so a higher score means more relevant. Metadata filters narrow the
    search *before* ranking (e.g. only ``band_7_8`` health passages).

    Building blocks you can use:
      - ``store.embedder.embed([text])`` -> ``[vector]``
      - ``store.query_by_embedding(vector, n_results, where)`` -> results sorted by score;
        ``where`` uses Chroma's filter syntax (see docs/LEARNING.md for links).

    Behaviour (each point is checked by tests/unit/test_retriever.py):
      - At most ``k`` results, sorted by ``score`` from high to low.
      - ``filters`` may contain ``"topic"`` and/or ``"difficulty"``; every result must
        match all given filters. Any other key -> ``ValueError``.
      - If ``min_score`` is given, results with ``score < min_score`` are dropped.
      - Empty or whitespace-only ``query`` -> ``ValueError``; ``k < 1`` -> ``ValueError``.
      - Nothing matches (empty store, filters exclude everything, all below ``min_score``)
        -> return ``[]``; that is a normal answer, not an error.

    Args:
        query: Free text, e.g. "how do plants cool cities".
        k: Maximum number of results.
        filters: Optional ``{"topic": ..., "difficulty": ...}``.
        min_score: Optional minimum cosine similarity.
        store: The chunk store to search (injected so tests can use a temp database).

    Returns:
        Up to ``k`` ``RetrievedChunk`` objects, best first.
    """
    if not query.strip():
        raise ValueError("query must not be empty")
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    where = _build_where(filters)

    # Same embedding model as the stored chunks, otherwise the vectors are not comparable.
    [vector] = store.embedder.embed([query])
    results = store.query_by_embedding(vector, n_results=k, where=where)

    if min_score is not None:
        results = [result for result in results if result.score >= min_score]
    # The store already sorts best first; sorting again makes the contract independent of it.
    return sorted(results, key=lambda result: result.score, reverse=True)[:k]
