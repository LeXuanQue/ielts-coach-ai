"""Tests for choosing the LLM client from settings."""

import pytest
from pydantic import SecretStr

from ielts_coach.config import Settings
from ielts_coach.generation.llm_factory import (
    make_question_llm,
    make_rubric_llm,
    not_configured_message,
)
from ielts_coach.generation.openai_compat import OpenAICompatibleLLM
from ielts_coach.generation.question_gen import AnthropicLLM
from ielts_coach.generation.rubric import AnthropicRubricLLM


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "ANTHROPIC_API_KEY",
        "LLM_PROVIDER",
        "LLM_BASE_URL",
        "LLM_API_KEY",
        "LLM_MODEL",
        "LLM_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)


def settings(**values: object) -> Settings:
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def test_anthropic_is_the_default_and_needs_a_key() -> None:
    assert make_rubric_llm(settings()) is None
    assert make_question_llm(settings()) is None


def test_anthropic_with_key_builds_the_anthropic_clients() -> None:
    configured = settings(anthropic_api_key=SecretStr("sk-ant-test"))

    assert isinstance(make_rubric_llm(configured), AnthropicRubricLLM)
    assert isinstance(make_question_llm(configured), AnthropicLLM)


def test_openai_provider_builds_the_compatible_client_for_both_uses() -> None:
    configured = settings(
        llm_provider="openai",
        llm_base_url="https://llm.example.test/v1",
        llm_api_key=SecretStr("k"),
        llm_model="some-model",
    )

    assert isinstance(make_rubric_llm(configured), OpenAICompatibleLLM)
    assert isinstance(make_question_llm(configured), OpenAICompatibleLLM)


def test_openai_provider_works_without_a_key_for_local_servers() -> None:
    configured = settings(llm_provider="openai", llm_base_url="http://localhost:11434/v1")

    assert isinstance(make_rubric_llm(configured), OpenAICompatibleLLM)


def test_openai_provider_without_base_url_is_not_configured() -> None:
    configured = settings(llm_provider="openai", llm_api_key=SecretStr("k"))

    assert make_rubric_llm(configured) is None
    assert make_question_llm(configured) is None


def test_anthropic_key_is_ignored_when_provider_is_openai() -> None:
    configured = settings(llm_provider="openai", anthropic_api_key=SecretStr("sk-ant-test"))

    assert make_rubric_llm(configured) is None


def test_not_configured_message_names_the_missing_setting() -> None:
    assert "ANTHROPIC_API_KEY" in not_configured_message(settings())
    assert "LLM_BASE_URL" in not_configured_message(settings(llm_provider="openai"))


def test_openai_client_uses_configured_timeout() -> None:
    configured = settings(
        llm_provider="openai",
        llm_base_url="https://llm.example.test/v1",
        llm_timeout_seconds=120.0,
    )

    rubric_llm = make_rubric_llm(configured)
    question_llm = make_question_llm(configured)

    assert isinstance(rubric_llm, OpenAICompatibleLLM)
    assert isinstance(question_llm, OpenAICompatibleLLM)
    assert rubric_llm._client.timeout.read == 120.0
    assert question_llm._client.timeout.read == 120.0


def test_anthropic_clients_use_configured_timeout() -> None:
    configured = settings(anthropic_api_key=SecretStr("sk-ant-test"), llm_timeout_seconds=240.0)

    rubric_llm = make_rubric_llm(configured)
    question_llm = make_question_llm(configured)

    assert isinstance(rubric_llm, AnthropicRubricLLM)
    assert isinstance(question_llm, AnthropicLLM)
    assert rubric_llm._client.timeout == 240.0
    assert question_llm._client.timeout == 240.0
