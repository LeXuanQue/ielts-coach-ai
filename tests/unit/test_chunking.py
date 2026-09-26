"""Tests for the leader-owned ``chunk_passage`` (see docs/LEARNING.md).

They fail with NotImplementedError until you implement ``rag/chunking.py``.
Run just these while you work:

    uv run pytest tests/unit/test_chunking.py -m needs_rag_core -x

Sentences are detected with a simple rule (split after . ! or ? followed by whitespace),
and the test texts avoid abbreviations such as "e.g." so that rule is unambiguous.
"""

import re

import pytest

from ielts_coach.rag.chunking import chunk_passage
from ielts_coach.schemas import Chunk, Passage, normalize_whitespace

pytestmark = pytest.mark.needs_rag_core

_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")


# --- helpers ---------------------------------------------------------------


def sentences(text: str) -> list[str]:
    return [s for s in _SENTENCE_BREAK.split(normalize_whitespace(text)) if s]


def make_sentence(number: int, n_words: int) -> str:
    """A unique sentence of exactly ``n_words`` words: 'Sentence3 word word ... end.'."""
    filler = ["word"] * (n_words - 2)
    return " ".join([f"Sentence{number}", *filler, "end."])


def make_paragraph(first: int, n_sentences: int, words_each: int) -> str:
    return " ".join(make_sentence(first + i, words_each) for i in range(n_sentences))


def ordered_unique_sentences(chunks: list[Chunk]) -> list[str]:
    seen: list[str] = []
    for chunk in chunks:
        for sentence in sentences(chunk.text):
            if sentence not in seen:
                seen.append(sentence)
    return seen


def overlap_between(previous: Chunk, current: Chunk) -> list[str]:
    """Longest run of sentences that ends ``previous`` and starts ``current``."""
    prev, cur = sentences(previous.text), sentences(current.text)
    for size in range(min(len(prev), len(cur)), 0, -1):
        if prev[-size:] == cur[:size]:
            return cur[:size]
    return []


# 600 words in ONE paragraph: must be split.
LONG_PARAGRAPH = make_paragraph(first=1, n_sentences=50, words_each=12)
# 6 paragraphs x 16 words: each is below the default min_words, so they must be merged.
SHORT_PARAGRAPHS = "\n\n".join(
    make_paragraph(first=10 * i, n_sentences=2, words_each=8) for i in range(6)
)


# --- structure -------------------------------------------------------------


def test_returns_chunks_with_ids_and_sequential_indexes(passages: dict[str, Passage]) -> None:
    passage = passages["p_001"]

    chunks = chunk_passage(passage.text, passage.passage_id)

    assert chunks, "expected at least one chunk"
    assert all(isinstance(chunk, Chunk) for chunk in chunks)
    assert {chunk.passage_id for chunk in chunks} == {"p_001"}
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))
    assert all(chunk.word_count == len(chunk.text.split()) for chunk in chunks)


# --- sentence integrity & coverage -----------------------------------------


@pytest.mark.parametrize("passage_id", ["p_001", "p_002", "p_003"])
def test_never_splits_mid_sentence(passages: dict[str, Passage], passage_id: str) -> None:
    passage = passages[passage_id]
    original = set(sentences(passage.text))

    chunks = chunk_passage(passage.text, passage_id)

    for chunk in chunks:
        broken = [s for s in sentences(chunk.text) if s not in original]
        assert not broken, f"chunk {chunk.chunk_index} has partial sentences: {broken}"


@pytest.mark.parametrize("text", [LONG_PARAGRAPH, SHORT_PARAGRAPHS])
def test_never_splits_mid_sentence_in_synthetic_text(text: str) -> None:
    original = set(sentences(text))

    chunks = chunk_passage(text, "p_test")

    assert all(set(sentences(chunk.text)) <= original for chunk in chunks)


@pytest.mark.parametrize("passage_id", ["p_001", "p_002", "p_003"])
def test_chunks_cover_the_full_text_in_order(passages: dict[str, Passage], passage_id: str) -> None:
    passage = passages[passage_id]

    chunks = chunk_passage(passage.text, passage_id)

    # Removing the repeated (overlap) sentences must give back the original text.
    assert ordered_unique_sentences(chunks) == sentences(passage.text)


# --- merging short paragraphs ----------------------------------------------


def test_short_paragraphs_are_merged() -> None:
    chunks = chunk_passage(SHORT_PARAGRAPHS, "p_test", min_words=50, max_words=250)

    assert len(chunks) < 6
    assert all(chunk.word_count >= 50 for chunk in chunks[:-1])
    assert ordered_unique_sentences(chunks) == sentences(SHORT_PARAGRAPHS)


def test_text_shorter_than_min_words_gives_a_single_chunk() -> None:
    text = "Roofs are hot. Plants help.\n\nSoil holds water."

    chunks = chunk_passage(text, "p_test", min_words=50)

    assert len(chunks) == 1
    assert sentences(chunks[0].text) == sentences(text)


# --- splitting long paragraphs ---------------------------------------------


def test_long_paragraph_is_split_within_max_words() -> None:
    chunks = chunk_passage(LONG_PARAGRAPH, "p_test", max_words=250, overlap_words=20)

    assert len(chunks) >= 3
    assert all(chunk.word_count <= 250 for chunk in chunks)
    assert ordered_unique_sentences(chunks) == sentences(LONG_PARAGRAPH)


def test_consecutive_chunks_of_a_long_paragraph_overlap() -> None:
    # Sentences are 12 words, overlap_words=20 -> exactly one sentence fits in the overlap.
    chunks = chunk_passage(LONG_PARAGRAPH, "p_test", max_words=250, overlap_words=20)

    for previous, current in zip(chunks, chunks[1:], strict=False):
        shared = overlap_between(previous, current)
        shared_words = sum(len(s.split()) for s in shared)
        assert shared, f"no overlap between chunk {previous.chunk_index} and {current.chunk_index}"
        assert shared_words <= 20


def test_zero_overlap_repeats_no_sentence() -> None:
    chunks = chunk_passage(LONG_PARAGRAPH, "p_test", max_words=250, overlap_words=0)

    all_sentences = [s for chunk in chunks for s in sentences(chunk.text)]
    assert len(all_sentences) == len(set(all_sentences))


def test_sentence_longer_than_max_words_is_kept_whole() -> None:
    giant = make_sentence(999, 300)
    text = f"{make_paragraph(1, 5, 12)}\n\n{giant}\n\n{make_paragraph(100, 5, 12)}"

    chunks = chunk_passage(text, "p_test", max_words=250)

    assert any(giant in chunk.text for chunk in chunks), "the 300-word sentence was split"
    assert ordered_unique_sentences(chunks) == sentences(text)


@pytest.mark.parametrize("passage_id", ["p_001", "p_002", "p_003"])
def test_fixture_passages_respect_default_limits(
    passages: dict[str, Passage], passage_id: str
) -> None:
    chunks = chunk_passage(passages[passage_id].text, passage_id)

    assert all(chunk.word_count <= 250 for chunk in chunks)
    assert all(chunk.word_count >= 50 for chunk in chunks[:-1])


# --- input validation ------------------------------------------------------


@pytest.mark.parametrize("text", ["", "   ", "\n\n  \n"])
def test_blank_text_raises_value_error(text: str) -> None:
    with pytest.raises(ValueError):
        chunk_passage(text, "p_test")


@pytest.mark.parametrize(
    ("min_words", "max_words", "overlap_words"),
    [
        (0, 250, 20),  # min_words must be >= 1
        (300, 250, 20),  # min_words cannot exceed max_words
        (50, 250, -1),  # overlap cannot be negative
        (50, 250, 250),  # overlap must be smaller than max_words
    ],
)
def test_invalid_parameters_raise_value_error(
    min_words: int, max_words: int, overlap_words: int
) -> None:
    with pytest.raises(ValueError):
        chunk_passage(
            LONG_PARAGRAPH,
            "p_test",
            min_words=min_words,
            max_words=max_words,
            overlap_words=overlap_words,
        )
