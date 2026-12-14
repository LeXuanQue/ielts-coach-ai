"""Tests for application settings loaded from environment variables."""

from pathlib import Path

import pytest

from ielts_coach.config import Settings


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # A developer's real .env or shell vars must not leak into these tests.
    for name in (
        "ANTHROPIC_API_KEY",
        "LLM_MODEL",
        "LLM_PROVIDER",
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_TIMEOUT_SECONDS",
        "CHROMA_DIR",
        "SQLITE_URL",
        "EMBEDDING_MODEL",
    ):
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


def test_llm_provider_defaults_to_anthropic() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "anthropic"
    assert settings.llm_base_url is None
    assert settings.llm_api_key is None


def test_reads_openai_compatible_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("LLM_API_KEY", "k-123")

    settings = Settings(_env_file=None)

    assert settings.llm_provider == "openai"
    assert settings.llm_base_url == "https://llm.example.test/v1"
    assert settings.llm_api_key is not None
    assert settings.llm_api_key.get_secret_value() == "k-123"


def test_unknown_llm_provider_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "mystery")

    with pytest.raises(ValueError, match="llm_provider"):
        Settings(_env_file=None)


def test_llm_api_key_is_not_leaked_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "k-secret-456")

    settings = Settings(_env_file=None)

    assert "k-secret-456" not in repr(settings)
    assert "k-secret-456" not in str(settings.model_dump())


def test_api_key_is_not_leaked_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret")

    settings = Settings(_env_file=None)

    assert "sk-test-secret" not in repr(settings)
    assert "sk-test-secret" not in str(settings.model_dump())


def test_llm_timeout_defaults_to_three_minutes() -> None:
    assert Settings(_env_file=None).llm_timeout_seconds == 180.0


def test_reads_llm_timeout_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "300")

    assert Settings(_env_file=None).llm_timeout_seconds == 300.0


def test_non_positive_llm_timeout_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_TIMEOUT_SECONDS", "0")

    with pytest.raises(ValueError, match="llm_timeout_seconds"):
        Settings(_env_file=None)
