"""BM25 keyword baseline used to judge the embedding retriever (docs/SPEC.md §14.5)."""

import pytest

from ielts_coach.evaluation.bm25 import Bm25Index
from ielts_coach.schemas import Passage, RetrievedChunk
from tests.fakes import paragraph_chunker


def doc(index: int, text: str, passage_id: str = "p_001") -> RetrievedChunk:
    return RetrievedChunk(
        passage_id=passage_id,
        chunk_index=index,
        text=text,
        score=0.0,
        topic="science",
        difficulty="band_6_7",
        title="A title",
    )


def test_the_chunk_with_the_rare_query_term_ranks_first() -> None:
    index = Bm25Index(
        [
            doc(0, "plants and roofs and cities and plants"),
            doc(1, "hippocampus stores memories during sleep"),
            doc(2, "cities grow and plants need water"),
        ]
    )

    results = index.search("hippocampus", 3)

    assert [r.chunk_index for r in results] == [1]


def test_a_chunk_that_repeats_the_term_ranks_above_one_that_has_it_once() -> None:
    index = Bm25Index(
        [
            doc(0, "sleep helps memory and attention and mood"),
            doc(1, "sleep sleep sleep matters and memory helps"),
            doc(2, "unrelated words about batteries"),
        ]
    )

    results = index.search("sleep", 3)

    assert [r.chunk_index for r in results] == [1, 0]


def test_a_shorter_chunk_beats_a_longer_one_with_the_same_term_count() -> None:
    padding = " ".join(["filler"] * 60)
    index = Bm25Index(
        [
            doc(0, f"sleep {padding}"),
            doc(1, "sleep helps memory"),
            doc(2, "batteries and pedals"),
        ]
    )

    results = index.search("sleep", 3)

    assert [r.chunk_index for r in results] == [1, 0]


def test_results_are_best_first_and_capped_at_n() -> None:
    index = Bm25Index([doc(i, f"roof {'roof ' * i} soil") for i in range(5)])

    results = index.search("roof", 2)

    assert len(results) == 2
    assert results[0].score >= results[1].score > 0


def test_a_query_with_no_matching_term_returns_nothing() -> None:
    index = Bm25Index([doc(0, "plants and roofs")])

    assert index.search("quantum", 3) == []


def test_matching_ignores_case_and_punctuation() -> None:
    index = Bm25Index([doc(0, "The Hippocampus, a structure deep in the brain."), doc(1, "other")])

    results = index.search("HIPPOCAMPUS!", 3)

    assert [r.chunk_index for r in results] == [0]


def test_a_blank_query_is_rejected() -> None:
    index = Bm25Index([doc(0, "plants")])

    with pytest.raises(ValueError, match="blank"):
        index.search("   ", 3)


def test_n_below_one_is_rejected() -> None:
    index = Bm25Index([doc(0, "plants")])

    with pytest.raises(ValueError, match="n must be"):
        index.search("plants", 0)


def test_an_empty_index_returns_nothing() -> None:
    assert Bm25Index([]).search("plants", 3) == []


def test_from_passages_keeps_the_passage_metadata(passages: dict[str, Passage]) -> None:
    index = Bm25Index.from_passages(list(passages.values()), paragraph_chunker)

    results = index.search("hippocampus memory consolidation", 3)

    top = results[0]
    source = passages[top.passage_id]
    assert (top.title, top.topic, top.difficulty) == (
        source.title,
        source.topic,
        source.difficulty,
    )
    assert top.passage_id == "p_003"
