"""Tests for the sentence-transformers embedder wrapper (model is mocked)."""

import os
import sys
import types
from collections.abc import Sequence
from typing import Any

import numpy as np
import pytest

from ielts_coach.rag.embedding import SentenceTransformerEmbedder


class _FakeSentenceTransformer:
    instances: list["_FakeSentenceTransformer"] = []

    def __init__(self, model_name: str, device: str) -> None:
        self.model_name = model_name
        self.device = device
        self.encode_kwargs: list[dict[str, Any]] = []
        _FakeSentenceTransformer.instances.append(self)

    def encode(self, texts: Sequence[str], **kwargs: Any) -> np.ndarray:
        self.encode_kwargs.append(kwargs)
        return np.ones((len(texts), 3), dtype=np.float32)


@pytest.fixture
def fake_st(monkeypatch: pytest.MonkeyPatch) -> type[_FakeSentenceTransformer]:
    _FakeSentenceTransformer.instances = []
    module = types.ModuleType("sentence_transformers")
    module.SentenceTransformer = _FakeSentenceTransformer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    return _FakeSentenceTransformer


def test_model_is_not_loaded_until_first_embed(fake_st: type[_FakeSentenceTransformer]) -> None:
    SentenceTransformerEmbedder("some/model")

    assert fake_st.instances == []


def test_embed_returns_plain_float_lists(fake_st: type[_FakeSentenceTransformer]) -> None:
    embedder = SentenceTransformerEmbedder("some/model")

    vectors = embedder.embed(["a", "b"])

    assert vectors == [[1.0, 1.0, 1.0], [1.0, 1.0, 1.0]]
    assert all(isinstance(value, float) for value in vectors[0])


def test_embed_normalizes_and_runs_on_cpu(fake_st: type[_FakeSentenceTransformer]) -> None:
    embedder = SentenceTransformerEmbedder("some/model")

    embedder.embed(["a"])

    [model] = fake_st.instances
    assert model.model_name == "some/model"
    assert model.device == "cpu"
    assert model.encode_kwargs[0]["normalize_embeddings"] is True


def test_model_is_loaded_only_once(fake_st: type[_FakeSentenceTransformer]) -> None:
    embedder = SentenceTransformerEmbedder("some/model")

    embedder.embed(["a"])
    embedder.embed(["b"])

    assert len(fake_st.instances) == 1


def test_empty_input_does_not_load_model(fake_st: type[_FakeSentenceTransformer]) -> None:
    embedder = SentenceTransformerEmbedder("some/model")

    assert embedder.embed([]) == []
    assert fake_st.instances == []


@pytest.mark.slow
@pytest.mark.skipif(os.environ.get("RUN_SLOW") != "1", reason="set RUN_SLOW=1 to run")
def test_real_minilm_model_gives_similar_vectors_for_paraphrases() -> None:
    embedder = SentenceTransformerEmbedder("sentence-transformers/all-MiniLM-L6-v2")

    roof, roof_paraphrase, bikes = embedder.embed(
        [
            "Green roofs keep buildings cool in summer.",
            "Plants on rooftops reduce the temperature of houses.",
            "Electric bicycles have a battery and a motor.",
        ]
    )

    def cosine(a: list[float], b: list[float]) -> float:
        return float(np.dot(a, b))  # vectors are already normalised

    assert len(roof) == 384
    assert cosine(roof, roof_paraphrase) > cosine(roof, bikes)
