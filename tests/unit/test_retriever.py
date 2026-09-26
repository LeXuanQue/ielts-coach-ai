"""Tests for the leader-owned ``retrieve`` (see docs/LEARNING.md).

They fail with NotImplementedError until you implement ``rag/retriever.py``.
Run just these while you work:

    uv run pytest tests/unit/test_retriever.py -m needs_rag_core -x

The store is filled with one chunk per paragraph and uses a fake bag-of-words embedder,
so these tests do not depend on your chunker and never download a model.
"""

from pathlib import Path

import pytest

from ielts_coach.rag.retriever import retrieve
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Passage, RetrievedChunk
from tests.fakes import FakeEmbedder, paragraph_chunker

pytestmark = pytest.mark.needs_rag_core


@pytest.fixture
def empty_store(tmp_path: Path) -> ChunkStore:
    return ChunkStore(make_client(tmp_path / "chroma"), FakeEmbedder())


@pytest.fixture
def store(empty_store: ChunkStore, passages: dict[str, Passage]) -> ChunkStore:
    for passage in passages.values():
        empty_store.add_chunks(paragraph_chunker(passage.text, passage.passage_id), passage)
    return empty_store


# --- ranking ---------------------------------------------------------------


def test_returns_retrieved_chunks(store: ChunkStore) -> None:
    results = retrieve("green roof soil plants", store=store)

    assert results
    assert all(isinstance(result, RetrievedChunk) for result in results)


def test_returns_at_most_k_results_sorted_by_score(store: ChunkStore) -> None:
    results = retrieve("green roof soil plants", k=3, store=store)

    assert len(results) == 3
    scores = [result.score for result in results]
    assert scores == sorted(scores, reverse=True)


def test_default_k_is_three(store: ChunkStore) -> None:
    assert len(retrieve("battery charger", store=store)) == 3


def test_most_relevant_passage_comes_first(store: ChunkStore) -> None:
    results = retrieve("hippocampus memory sleep", store=store)

    assert results[0].passage_id == "p_003"


# --- filters ---------------------------------------------------------------


def test_topic_filter(store: ChunkStore) -> None:
    results = retrieve("memory sleep", k=5, filters={"topic": "technology"}, store=store)

    assert results
    assert {result.passage_id for result in results} == {"p_002"}


def test_difficulty_filter(store: ChunkStore) -> None:
    results = retrieve("roof bike sleep", k=5, filters={"difficulty": "band_7_8"}, store=store)

    assert results
    assert {result.difficulty for result in results} == {"band_7_8"}


def test_topic_and_difficulty_filters_combined(store: ChunkStore) -> None:
    both_match = retrieve(
        "sleep", k=5, filters={"topic": "health", "difficulty": "band_7_8"}, store=store
    )
    contradictory = retrieve(
        "sleep", k=5, filters={"topic": "health", "difficulty": "band_5_6"}, store=store
    )

    assert {result.passage_id for result in both_match} == {"p_003"}
    assert contradictory == []


def test_unknown_filter_key_raises_value_error(store: ChunkStore) -> None:
    with pytest.raises(ValueError):
        retrieve("sleep", filters={"colour": "red"}, store=store)


# --- min_score -------------------------------------------------------------


def test_min_score_drops_weaker_results(store: ChunkStore) -> None:
    everything = retrieve("green roof soil plants", k=15, store=store)
    threshold = everything[len(everything) // 2].score

    kept = retrieve("green roof soil plants", k=15, min_score=threshold, store=store)

    assert 0 < len(kept) < len(everything)
    assert all(result.score >= threshold for result in kept)


def test_min_score_above_every_result_returns_empty_list(store: ChunkStore) -> None:
    assert retrieve("green roof", k=5, min_score=1.01, store=store) == []


# --- edge cases ------------------------------------------------------------


@pytest.mark.parametrize("query", ["", "   ", "\n"])
def test_empty_query_raises_value_error(store: ChunkStore, query: str) -> None:
    with pytest.raises(ValueError):
        retrieve(query, store=store)


@pytest.mark.parametrize("k", [0, -1])
def test_non_positive_k_raises_value_error(store: ChunkStore, k: int) -> None:
    with pytest.raises(ValueError):
        retrieve("sleep", k=k, store=store)


def test_no_match_returns_empty_list_not_error(store: ChunkStore) -> None:
    assert retrieve("sleep", filters={"topic": "history"}, store=store) == []


def test_empty_store_returns_empty_list(empty_store: ChunkStore) -> None:
    assert retrieve("sleep", store=empty_store) == []
