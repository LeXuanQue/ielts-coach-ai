"""Application settings, read from environment variables and an optional .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All runtime configuration in one place.

    Each field maps to an upper-case env var (e.g. ``llm_model`` <- ``LLM_MODEL``).
    The API key is a ``SecretStr`` so it never shows up in logs or reprs.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # "anthropic" uses ANTHROPIC_API_KEY; "openai" talks to any OpenAI-compatible chat API
    # (Gemini, Groq, DeepSeek, a local Ollama...) at LLM_BASE_URL, with an optional LLM_API_KEY.
    llm_provider: Literal["anthropic", "openai"] = "anthropic"
    anthropic_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_api_key: SecretStr | None = None
    llm_model: str = "claude-sonnet-5"
    # Seconds to wait for one LLM reply. A small local model (Ollama on CPU) can need minutes to
    # grade a full essay; hosted APIs answer well inside the default.
    llm_timeout_seconds: float = Field(default=180.0, gt=0)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_dir: Path = Path("data/chroma")
    sqlite_url: str = "sqlite:///data/ielts_coach.db"
    passages_dir: Path = Path("data/raw/passages")  # seeded into SQLite on first request
    asr_model: str = "base.en"  # faster-whisper model size for Speaking


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (cached). Tests override this via FastAPI DI."""
    return Settings()
