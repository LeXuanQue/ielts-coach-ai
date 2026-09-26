"""RAG core (owner: leader): split a passage into chunks for retrieval.

Implement ``chunk_passage`` yourself. Guide: docs/LEARNING.md. Tests:
    uv run pytest tests/unit/test_chunking.py -m needs_rag_core -x
"""

from ielts_coach.schemas import Chunk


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
    raise NotImplementedError("TODO(leader): implement chunk_passage (see docs/LEARNING.md)")
