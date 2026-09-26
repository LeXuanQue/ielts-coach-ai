"""Tests for the ChromaDB wrapper, using a temp directory and a fake embedder."""

from pathlib import Path

import pytest

from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Chunk, Passage
from tests.fakes import FakeEmbedder, paragraph_chunker


@pytest.fixture
def store(tmp_path: Path) -> ChunkStore:
    return ChunkStore(make_client(tmp_path / "chroma"), FakeEmbedder())


def paragraph_chunks(passage: Passage) -> list[Chunk]:
    return paragraph_chunker(passage.text, passage.passage_id)


def fill(store: ChunkStore, passages: dict[str, Passage]) -> None:
    for passage in passages.values():
        store.add_chunks(paragraph_chunks(passage), passage)


def test_new_store_is_empty(store: ChunkStore) -> None:
    assert store.count() == 0


def test_add_chunks_stores_every_chunk(store: ChunkStore, passages: dict[str, Passage]) -> None:
    passage = passages["p_001"]

    added = store.add_chunks(paragraph_chunks(passage), passage)

    assert added == 5
    assert store.count() == 5


def test_add_chunks_is_idempotent(store: ChunkStore, passages: dict[str, Passage]) -> None:
    passage = passages["p_001"]

    store.add_chunks(paragraph_chunks(passage), passage)
    store.add_chunks(paragraph_chunks(passage), passage)

    assert store.count() == 5


def test_add_chunks_rejects_chunks_from_another_passage(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    with pytest.raises(ValueError, match="p_002"):
        store.add_chunks(paragraph_chunks(passages["p_002"]), passages["p_001"])


def test_add_no_chunks_is_a_no_op(store: ChunkStore, passages: dict[str, Passage]) -> None:
    assert store.add_chunks([], passages["p_001"]) == 0
    assert store.count() == 0


def test_delete_passage_removes_only_its_chunks(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    fill(store, passages)
    before = store.count()

    store.delete_passage("p_001")

    assert store.count() == before - 5


def test_query_by_embedding_returns_scored_chunks_with_metadata(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    fill(store, passages)
    [query_vector] = store.embedder.embed(["hippocampus memory consolidation sleep"])

    results = store.query_by_embedding(query_vector, n_results=3)

    assert len(results) == 3
    top = results[0]
    assert top.passage_id == "p_003"
    assert top.topic == "health"
    assert top.difficulty == "band_7_8"
    assert top.chunk_id == f"p_003__c{top.chunk_index:03d}"
    assert -1.0 <= top.score <= 1.0
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)


def test_query_by_embedding_applies_where_filter(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    fill(store, passages)
    [query_vector] = store.embedder.embed(["hippocampus memory"])

    results = store.query_by_embedding(query_vector, n_results=10, where={"topic": "technology"})

    assert results
    assert {r.passage_id for r in results} == {"p_002"}


def test_scores_are_cosine_similarity(store: ChunkStore, passages: dict[str, Passage]) -> None:
    fill(store, passages)
    target = paragraph_chunks(passages["p_002"])[3]
    [query_vector] = store.embedder.embed([target.text])

    results = store.query_by_embedding(query_vector, n_results=15)

    # Identical text -> similarity 1. The fake vectors are non-negative, so cosine similarity
    # stays in [0, 1]; the L2 default would give negative scores for unrelated chunks.
    assert results[0].chunk_id == target.chunk_id
    assert results[0].score == pytest.approx(1.0, abs=1e-4)
    assert all(-1e-6 <= r.score <= 1.0 + 1e-6 for r in results)


def test_query_on_empty_store_returns_empty_list(store: ChunkStore) -> None:
    [query_vector] = store.embedder.embed(["anything"])

    assert store.query_by_embedding(query_vector, n_results=3) == []


def test_query_n_results_larger_than_collection(
    store: ChunkStore, passages: dict[str, Passage]
) -> None:
    passage = passages["p_002"]
    store.add_chunks(paragraph_chunks(passage), passage)
    [query_vector] = store.embedder.embed(["battery"])

    results = store.query_by_embedding(query_vector, n_results=50)

    assert len(results) == 5


def test_query_rejects_non_positive_n_results(store: ChunkStore) -> None:
    with pytest.raises(ValueError):
        store.query_by_embedding([0.1] * 8, n_results=0)


def test_data_persists_across_clients(tmp_path: Path, passages: dict[str, Passage]) -> None:
    passage = passages["p_001"]
    ChunkStore(make_client(tmp_path / "db"), FakeEmbedder()).add_chunks(
        paragraph_chunks(passage), passage
    )

    reopened = ChunkStore(make_client(tmp_path / "db"), FakeEmbedder())

    assert reopened.count() == 5
