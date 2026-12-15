"""A client for any OpenAI-compatible ``/chat/completions`` API (Gemini, Groq, DeepSeek, Ollama).

It satisfies both ``LLMClient`` (question generation) and ``RubricLLM`` (Writing and Speaking
grading), so the rest of the code does not know which provider answers. It uses ``httpx``, which
is already a dependency, so no new SDK is needed.
"""

from typing import Any

import httpx
from pydantic import SecretStr

from ielts_coach.generation.question_gen import LLMUpstreamError

ERROR_BODY_LIMIT = 200


class OpenAICompatibleLLM:
    """``complete`` over the chat-completions wire format with temperature 0 for steady grading."""

    def __init__(
        self,
        base_url: str,
        api_key: SecretStr | None,
        model: str,
        *,
        max_tokens: int = 4096,
        timeout: float = 60.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._secret = api_key.get_secret_value() if api_key else ""
        self._headers = {"Authorization": f"Bearer {self._secret}"} if self._secret else {}
        self._model = model
        self._max_tokens = max_tokens
        self._client = client or httpx.Client(timeout=timeout)

    def _redact(self, text: str) -> str:
        return text.replace(self._secret, "[REDACTED]") if self._secret else text

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        messages: list[dict[str, str]] = []
        if system is not None:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self._model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": self._max_tokens,
        }
        try:
            response = self._client.post(self._url, json=payload, headers=self._headers)
        except httpx.HTTPError as exc:
            raise LLMUpstreamError(f"LLM request failed: {self._redact(str(exc))}") from None
        if response.status_code >= 400:
            snippet = self._redact(response.text[:ERROR_BODY_LIMIT])
            raise LLMUpstreamError(f"LLM API returned HTTP {response.status_code}: {snippet}")
        return _content_of(response)


def _content_of(response: httpx.Response) -> str:
    try:
        data: Any = response.json()
        message = data["choices"][0]["message"]
        content = message["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMUpstreamError(f"LLM API returned an unexpected response: {exc!r}") from exc
    return content if isinstance(content, str) else ""
