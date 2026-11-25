"""RAG core (owner: leader): split a passage into chunks for retrieval.

Guide: docs/LEARNING.md. Tests:
    uv run pytest tests/unit/test_chunking.py -m needs_rag_core -x
"""

import re

from ielts_coach.schemas import Chunk, normalize_whitespace

# Sentence end = . ! or ? followed by whitespace. Simple on purpose: an abbreviation such as
# "e.g." is split too, which only makes a sentence shorter; no text is ever lost or altered.
_SENTENCE_BREAK = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def _check_settings(min_words: int, max_words: int, overlap_words: int) -> None:
    if min_words < 1:
        raise ValueError(f"min_words must be >= 1, got {min_words}")
    if min_words > max_words:
        raise ValueError(f"min_words ({min_words}) cannot exceed max_words ({max_words})")
    if overlap_words < 0:
        raise ValueError(f"overlap_words must be >= 0, got {overlap_words}")
    if overlap_words >= max_words:
        raise ValueError(f"overlap_words ({overlap_words}) must be smaller than max_words")


def _split_paragraphs(text: str) -> list[list[str]]:
    """Return the paragraphs of ``text`` as lists of whole sentences (blank ones dropped)."""
    paragraphs = []
    for raw in _PARAGRAPH_BREAK.split(text):
        sentences = [s for s in _SENTENCE_BREAK.split(normalize_whitespace(raw)) if s]
        if sentences:
            paragraphs.append(sentences)
    return paragraphs


def _count_words(sentences: list[str]) -> int:
    return sum(len(sentence.split()) for sentence in sentences)


def _overlap_tail(sentences: list[str], budget: int) -> list[str]:
    """The last whole sentences of ``sentences`` that together fit in ``budget`` words."""
    tail: list[str] = []
    used = 0
    for sentence in reversed(sentences):
        words = len(sentence.split())
        if used + words > budget:
            break
        tail = [sentence, *tail]
        used += words
    return tail


def chunk_passage(
    text: str,
    passage_id: str,
    min_words: int = 50,
    max_words: int = 250,
    overlap_words: int = 20,
) -> list[Chunk]:
    """Split ``text`` into chunks that are small enough to embed but still make sense alone.

    Why chunk at all? An embedding squeezes a whole text into one vector. Embed a full
    passage and every topic in it gets blurred together; embed single sentences and each
    vector lacks context. Chunks of roughly a paragraph are the usual middle ground.

    Rules (each one is checked by tests/unit/test_chunking.py):
      1. Never cut a sentence in half. A chunk is always a run of whole sentences.
      2. Paragraphs are separated by a blank line (``"\\n\\n"``). Paragraphs shorter than
         ``min_words`` are merged with their neighbours; every chunk except the last must
         have at least ``min_words`` words.
      3. No chunk may exceed ``max_words`` words, so a long paragraph is split. Consecutive
         pieces of a split paragraph overlap: the next piece starts by repeating the last
         whole sentence(s) of the previous one, totalling at most ``overlap_words`` words.
         With ``overlap_words=0`` no sentence is ever repeated.
      4. Nothing is lost or reordered: dropping the repeated overlap sentences and joining
         the chunks gives back every sentence of ``text``, in the original order.
      5. ``chunk_index`` runs 0, 1, 2, ... and ``word_count == len(chunk.text.split())``.

    Edge cases:
      - Blank or whitespace-only ``text`` -> ``ValueError``.
      - Text shorter than ``min_words`` -> exactly one chunk.
      - A single sentence longer than ``max_words`` -> keep it whole as its own chunk
        (rule 1 beats rule 3).
      - Invalid settings -> ``ValueError``: ``min_words < 1``, ``min_words > max_words``,
        ``overlap_words < 0`` or ``overlap_words >= max_words``.

    Args:
        text: Passage text; paragraphs separated by ``"\\n\\n"``.
        passage_id: Copied onto every chunk.
        min_words: Target minimum words per chunk (all but the last chunk).
        max_words: Hard maximum words per chunk (except for a single over-long sentence).
        overlap_words: Maximum words repeated between consecutive pieces of a split paragraph.

    Returns:
        The chunks, in reading order.
    """
    _check_settings(min_words, max_words, overlap_words)
    paragraphs = _split_paragraphs(text)
    if not paragraphs:
        raise ValueError("text is empty or only whitespace")

    groups: list[list[str]] = []
    buffer: list[str] = []
    for paragraph in paragraphs:
        for position, sentence in enumerate(paragraph):
            words = len(sentence.split())
            if buffer and _count_words(buffer) + words > max_words:
                # The next sentence does not fit: close this chunk. Inside a paragraph the
                # next chunk starts by repeating the tail of this one (the overlap), trimmed
                # so that overlap + the new sentence still fit within max_words.
                groups.append(buffer)
                budget = min(overlap_words, max_words - words) if position > 0 else 0
                buffer = _overlap_tail(buffer, budget)
            buffer = [*buffer, sentence]
        # A paragraph boundary is a natural cut once the chunk is big enough; a smaller
        # buffer keeps growing into the next paragraph (this is the "merge short ones" rule).
        if _count_words(buffer) >= min_words:
            groups.append(buffer)
            buffer = []
    if buffer:
        groups.append(buffer)

    return [
        Chunk(
            passage_id=passage_id,
            chunk_index=index,
            text=" ".join(group),
            word_count=_count_words(group),
        )
        for index, group in enumerate(groups)
    ]
