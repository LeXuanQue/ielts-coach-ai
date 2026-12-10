"""Choose the LLM client from settings, so routes never name a provider.

Each ``make_*`` returns ``None`` when the provider is not configured; the routes turn that into
HTTP 503 with ``not_configured_message``. Tests override the route dependencies with fakes.
"""

from pydantic import SecretStr

from ielts_coach.config import Settings
from ielts_coach.generation.openai_compat import OpenAICompatibleLLM
from ielts_coach.generation.question_gen import AnthropicLLM, LLMClient
from ielts_coach.generation.rubric import AnthropicRubricLLM, RubricLLM


def _has_secret(key: SecretStr | None) -> bool:
    return key is not None and bool(key.get_secret_value().strip())


def _openai_client(settings: Settings) -> OpenAICompatibleLLM | None:
    base_url = (settings.llm_base_url or "").strip()
    if not base_url:
        return None
    return OpenAICompatibleLLM(base_url, settings.llm_api_key, settings.llm_model)


def make_rubric_llm(settings: Settings) -> RubricLLM | None:
    """The grading client for Writing and Speaking, or ``None`` if not configured."""
    if settings.llm_provider == "openai":
        return _openai_client(settings)
    if not _has_secret(settings.anthropic_api_key) or settings.anthropic_api_key is None:
        return None
    return AnthropicRubricLLM(settings.anthropic_api_key, settings.llm_model)


def make_question_llm(settings: Settings) -> LLMClient | None:
    """The client for question generation, or ``None`` if not configured."""
    if settings.llm_provider == "openai":
        return _openai_client(settings)
    if not _has_secret(settings.anthropic_api_key) or settings.anthropic_api_key is None:
        return None
    return AnthropicLLM(settings.anthropic_api_key, settings.llm_model)


def not_configured_message(settings: Settings) -> str:
    """Name the setting the user has to fill in for the chosen provider."""
    if settings.llm_provider == "openai":
        return "LLM_BASE_URL is not configured"
    return "ANTHROPIC_API_KEY is not configured"
