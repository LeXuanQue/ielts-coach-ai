"""RAG core (owner: leader): find the chunks most relevant to a query.

Implement ``retrieve`` yourself. Guide: docs/LEARNING.md. Tests:
    uv run pytest tests/unit/test_retriever.py -m needs_rag_core -x
"""

from ielts_coach.rag.store import ChunkStore
from ielts_coach.schemas import RetrievedChunk

# The only metadata fields callers may filter on (they are stored on every chunk).
ALLOWED_FILTER_KEYS = frozenset({"topic", "difficulty"})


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
        raise ValueError("query is blank")
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    filters = filters or {}
    unknown = set(filters) - ALLOWED_FILTER_KEYS
    if unknown:
        raise ValueError(f"unknown filter keys: {sorted(unknown)}")

    clauses = [{key: value} for key, value in filters.items()]
    where = None if not clauses else clauses[0] if len(clauses) == 1 else {"$and": clauses}

    vector = store.embedder.embed([query])[0]
    results = store.query_by_embedding(vector, k, where)
    if min_score is not None:
        results = [r for r in results if r.score >= min_score]
    return sorted(results, key=lambda r: r.score, reverse=True)[:k]
