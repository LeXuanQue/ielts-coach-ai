"""Tests for application settings loaded from environment variables."""

from pathlib import Path

import pytest

from ielts_coach.config import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # A developer's real .env or shell vars must not leak into these tests.
    for name in ("ANTHROPIC_API_KEY", "LLM_MODEL", "CHROMA_DIR", "SQLITE_URL", "EMBEDDING_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_defaults_when_env_is_empty() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_model == "claude-sonnet-5"
    assert settings.chroma_dir == Path("data/chroma")
    assert settings.sqlite_url == "sqlite:///data/ielts_coach.db"
    assert settings.anthropic_api_key is None
    assert settings.embedding_model == "sentence-transformers/all-MiniLM-L6-v2"


def test_reads_values_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LLM_MODEL", "some-model")
    monkeypatch.setenv("CHROMA_DIR", str(tmp_path / "chroma"))
    monkeypatch.setenv("SQLITE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-123")

    settings = Settings(_env_file=None)

    assert settings.llm_model == "some-model"
    assert settings.chroma_dir == tmp_path / "chroma"
    assert settings.sqlite_url == "sqlite:///:memory:"
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == "sk-test-123"


def test_api_key_is_not_leaked_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret")

    settings = Settings(_env_file=None)

    assert "sk-test-secret" not in repr(settings)
    assert "sk-test-secret" not in str(settings.model_dump())
