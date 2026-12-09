"""A plain BM25 keyword ranker: the baseline the embedding retriever is compared with.

BM25 scores a chunk by how often the query's words occur in it, weights each word by how rare
it is across all chunks, and corrects for chunk length. It knows nothing about meaning, so
"car" and "automobile" are unrelated to it. If the embedding retriever cannot beat it, the
extra machinery is not paying for itself (docs/SPEC.md §14.5).

Written here instead of taking a package: it is about forty lines and adds no dependency.
"""

import math
import re
from collections import Counter
from collections.abc import Callable, Sequence

from ielts_coach.schemas import Chunk, Passage, RetrievedChunk

K1 = 1.5  # how quickly repeating a word stops helping
B = 0.75  # how strongly long chunks are penalised (0 = not at all, 1 = fully)

_TOKEN = re.compile(r"[a-z0-9]+")

# chunker(text, passage_id) -> chunks, the same call shape as ``rag.chunking.chunk_passage``.
Chunker = Callable[[str, str], list[Chunk]]


def tokenize(text: str) -> list[str]:
    """Lower-case words and numbers; punctuation is dropped, nothing is stemmed."""
    return _TOKEN.findall(text.lower())


class Bm25Index:
    """BM25 over a fixed list of chunks. ``search`` returns the same type the dense retriever
    returns, with ``score`` holding the BM25 score (not a cosine similarity)."""

    def __init__(self, documents: Sequence[RetrievedChunk], k1: float = K1, b: float = B) -> None:
        self._documents = tuple(documents)
        self._k1 = k1
        self._b = b
        self._term_counts = [Counter(tokenize(d.text)) for d in self._documents]
        self._lengths = [sum(counts.values()) for counts in self._term_counts]
        total = len(self._documents)
        self._average_length = sum(self._lengths) / total if total else 0.0
        document_frequency = Counter(term for counts in self._term_counts for term in counts)
        # The "+ 1" inside the log keeps every weight positive, even for a word in every chunk.
        self._idf = {
            term: math.log(1 + (total - n + 0.5) / (n + 0.5))
            for term, n in document_frequency.items()
        }

    @classmethod
    def from_passages(cls, passages: Sequence[Passage], chunker: Chunker) -> "Bm25Index":
        """Chunk every passage with ``chunker`` and index the chunks with their passage data."""
        documents = [
            RetrievedChunk(
                passage_id=chunk.passage_id,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
                score=0.0,
                topic=passage.topic,
                difficulty=passage.difficulty,
                title=passage.title,
            )
            for passage in passages
            for chunk in chunker(passage.text, passage.passage_id)
        ]
        return cls(documents)

    def _term_score(self, term: str, counts: Counter[str], length: int) -> float:
        frequency = counts[term]
        norm = 1 - self._b + self._b * length / self._average_length
        return self._idf[term] * frequency * (self._k1 + 1) / (frequency + self._k1 * norm)

    def search(self, query: str, n: int) -> list[RetrievedChunk]:
        """Up to ``n`` chunks sharing at least one word with ``query``, best first."""
        if not query.strip():
            raise ValueError("query is blank")
        if n < 1:
            raise ValueError(f"n must be >= 1, got {n}")
        terms = set(tokenize(query))
        scored: list[tuple[float, int]] = []
        for position, (counts, length) in enumerate(
            zip(self._term_counts, self._lengths, strict=True)
        ):
            score = sum(self._term_score(term, counts, length) for term in terms if term in counts)
            if score > 0:
                scored.append((score, position))
        scored.sort(key=lambda item: (-item[0], item[1]))  # ties keep the original order
        return [
            self._documents[position].model_copy(update={"score": score})
            for score, position in scored[:n]
        ]
