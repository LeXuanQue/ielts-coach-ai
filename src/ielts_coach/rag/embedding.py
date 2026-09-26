"""Text -> vector embeddings with a local sentence-transformers model."""

import logging
from collections.abc import Sequence
from functools import lru_cache
from typing import Any, Protocol

from ielts_coach.config import get_settings

logger = logging.getLogger(__name__)


class Embedder(Protocol):
    """Anything that turns texts into vectors. Tests use a fake with the same shape."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class SentenceTransformerEmbedder:
    """Wraps a sentence-transformers model; loads it lazily on first use.

    Vectors are L2-normalised, so the dot product of two vectors equals their
    cosine similarity (that is what the Chroma collection is configured for).
    """

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: Any = None

    def _get_model(self) -> Any:
        if self._model is None:
            # Imported here, not at module top: importing torch takes seconds, and the API
            # should start instantly even if no request ever needs an embedding.
            from sentence_transformers import SentenceTransformer

            logger.info("Loading embedding model %s", self.model_name)
            self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed ``texts``; returns one list of floats per input text."""
        if not texts:
            return []
        vectors = self._get_model().encode(
            list(texts),
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        result: list[list[float]] = vectors.tolist()
        return result


@lru_cache
def get_embedder() -> SentenceTransformerEmbedder:
    """Process-wide embedder, so the model is loaded at most once."""
    return SentenceTransformerEmbedder(get_settings().embedding_model)
