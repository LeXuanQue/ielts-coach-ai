"""Tests for the OpenAI-compatible chat-completions adapter (no network: httpx.MockTransport)."""

import json
from collections.abc import Callable

import httpx
import pytest
from pydantic import SecretStr

from ielts_coach.generation.openai_compat import OpenAICompatibleLLM
from ielts_coach.generation.question_gen import LLMUpstreamError

BASE = "https://llm.example.test/v1"
SECRET = "sk-very-secret"
KEY = SecretStr(SECRET)


def make_llm(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    api_key: SecretStr | None = KEY,
    base_url: str = BASE,
    max_tokens: int = 4096,
) -> OpenAICompatibleLLM:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatibleLLM(
        base_url, api_key, "test-model", max_tokens=max_tokens, client=client
    )


def reply(content: str | None) -> httpx.Response:
    message = {"role": "assistant", "content": content}
    return httpx.Response(200, json={"choices": [{"message": message}]})


def test_returns_the_message_content() -> None:
    llm = make_llm(lambda request: reply('{"ok": true}'))

    assert llm.complete("Say it") == '{"ok": true}'


def test_posts_to_chat_completions_with_model_and_bearer_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply("hi")

    make_llm(handler).complete("Hello")

    request = seen[0]
    assert request.method == "POST"
    assert str(request.url) == f"{BASE}/chat/completions"
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    body = json.loads(request.content)
    assert body["model"] == "test-model"
    assert body["messages"] == [{"role": "user", "content": "Hello"}]


def test_system_prompt_is_sent_first() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return reply("hi")

    make_llm(handler).complete("Grade this", system="You are an examiner")

    assert seen[0]["messages"] == [
        {"role": "system", "content": "You are an examiner"},
        {"role": "user", "content": "Grade this"},
    ]


def test_sends_temperature_zero_and_max_tokens_for_stable_grading() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return reply("hi")

    make_llm(handler, max_tokens=123).complete("Hello")

    assert seen[0]["temperature"] == 0
    assert seen[0]["max_tokens"] == 123


def test_no_authorization_header_when_key_is_none() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply("hi")

    make_llm(handler, api_key=None).complete("Hello")

    assert "authorization" not in seen[0].headers


def test_trailing_slash_in_base_url_is_ignored() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return reply("hi")

    make_llm(handler, base_url=BASE + "/").complete("Hello")

    assert str(seen[0].url) == f"{BASE}/chat/completions"


def test_null_content_becomes_empty_text() -> None:
    llm = make_llm(lambda request: reply(None))

    assert llm.complete("Hello") == ""


def test_http_error_raises_upstream_error_without_leaking_the_key() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key"}})

    llm = make_llm(handler)

    with pytest.raises(LLMUpstreamError) as caught:
        llm.complete("Hello")

    assert "401" in str(caught.value)
    assert SECRET not in str(caught.value)


def test_network_error_raises_upstream_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(LLMUpstreamError):
        make_llm(handler).complete("Hello")


@pytest.mark.parametrize(
    "body",
    [
        {"choices": []},
        {"unexpected": "shape"},
        {"choices": [{"message": {}}]},
        {"choices": ["not an object"]},
    ],
)
def test_unexpected_response_shape_raises_upstream_error(body: dict[str, object]) -> None:
    llm = make_llm(lambda request: httpx.Response(200, json=body))

    with pytest.raises(LLMUpstreamError):
        llm.complete("Hello")


def test_non_json_response_raises_upstream_error() -> None:
    llm = make_llm(lambda request: httpx.Response(200, text="<html>gateway</html>"))

    with pytest.raises(LLMUpstreamError):
        llm.complete("Hello")


def test_http_error_echoing_secret_is_redacted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"Invalid key provided: Bearer {SECRET}")

    with pytest.raises(LLMUpstreamError) as caught:
        make_llm(handler).complete("Hello")

    assert SECRET not in str(caught.value)
    assert "[REDACTED]" in str(caught.value)


def test_network_error_drops_request_cause_and_redacts_secret() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"failed with key {SECRET}", request=request)

    with pytest.raises(LLMUpstreamError) as caught:
        make_llm(handler).complete("Hello")

    assert SECRET not in str(caught.value)
    assert "[REDACTED]" in str(caught.value)
    assert caught.value.__cause__ is None
