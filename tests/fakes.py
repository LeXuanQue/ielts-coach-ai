"""Test doubles shared across the test suite."""

import hashlib
import math
import re
from collections.abc import Sequence

from ielts_coach.schemas import Chunk

FAKE_DIM = 256


def paragraph_chunker(text: str, passage_id: str) -> list[Chunk]:
    """Stand-in for the real ``chunk_passage``: one chunk per paragraph.

    Same call shape as ``chunk_passage(text, passage_id)`` so it can be injected into
    ingest / store tests that must stay green before the real implementation exists.
    """
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    return [
        Chunk(
            passage_id=passage_id,
            chunk_index=index,
            text=paragraph,
            word_count=len(paragraph.split()),
        )
        for index, paragraph in enumerate(paragraphs)
    ]


_TOKEN = re.compile(r"[a-z0-9]+")


class FakeEmbedder:
    """Deterministic bag-of-words embedder: no model download, no network.

    Each word is hashed into one of ``FAKE_DIM`` buckets and the vector is L2-normalised,
    so texts that share words get a high cosine similarity. Good enough to test that
    retrieval ranks the obviously relevant passage first.
    """

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [self._embed_one(text) for text in texts]

    @staticmethod
    def _embed_one(text: str) -> list[float]:
        vector = [0.0] * FAKE_DIM
        vector[0] = 0.01  # avoids an all-zero vector (cosine is undefined for it)
        for token in _TOKEN.findall(text.lower()):
            bucket = int(hashlib.md5(token.encode()).hexdigest(), 16) % (FAKE_DIM - 1) + 1
            vector[bucket] += 1.0
        norm = math.sqrt(sum(value * value for value in vector))
        return [value / norm for value in vector]
