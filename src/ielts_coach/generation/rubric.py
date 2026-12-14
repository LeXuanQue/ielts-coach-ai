"""Shared pieces of LLM rubric grading for Writing and Speaking (docs/SPEC.md §14).

The LLM only proposes per-criterion bands and comments. Everything arithmetic (overall band,
rounding, medians) happens here in code, and every reply is validated before it is used.
"""

import json
import math
import statistics
from collections.abc import Callable, Sequence
from fractions import Fraction
from typing import Any, Protocol, TypeVar

from pydantic import SecretStr

from ielts_coach.generation.prompts import RUBRIC_RETRY_SUFFIX
from ielts_coach.generation.question_gen import LLMUpstreamError, strip_code_fences

T = TypeVar("T")


class RubricLLM(Protocol):
    """Anything that answers a prompt with text. Tests pass a fake; production uses Anthropic."""

    def complete(self, prompt: str, *, system: str | None = None) -> str: ...


class AnthropicRubricLLM:
    """``RubricLLM`` backed by the Anthropic Messages API, with the rubric as system prompt.

    No ``temperature``: current Claude models (including the default ``claude-sonnet-5``)
    reject sampling parameters with HTTP 400, so SPEC §14.1's "temperature 0" cannot be
    sent. Stability comes from validation, the retry and optional median sampling instead.
    """

    def __init__(
        self, api_key: SecretStr, model: str, max_tokens: int = 4096, timeout: float = 60.0
    ) -> None:
        import anthropic  # imported here so tests and non-LLM routes need no SDK

        self.timeout_seconds = timeout
        self._client = anthropic.Anthropic(api_key=api_key.get_secret_value(), timeout=timeout)
        self._api_error: type[Exception] = anthropic.AnthropicError
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        try:
            if system is not None:
                message = self._client.messages.create(
                    model=self._model,
                    max_tokens=self._max_tokens,
                    system=system,
                    messages=[{"role": "user", "content": prompt}],
                )
            else:
                message = self._client.messages.create(
                    model=self._model,
                    max_tokens=self._max_tokens,
                    messages=[{"role": "user", "content": prompt}],
                )
        except self._api_error as exc:
            raise LLMUpstreamError(f"Anthropic API request failed: {exc}") from exc
        return "".join(block.text for block in message.content if block.type == "text")


class RubricError(Exception):
    """The model's rubric output was still invalid after the retry (maps to HTTP 502)."""


def round_to_half_band(value: float | Fraction) -> float:
    """Round to the nearest 0.5 with ties going up: 6.25 -> 6.5, 6.75 -> 7.0.

    ``floor(x * 2 + 0.5) / 2`` on exact fractions, never Python's ``round()``, which uses
    banker's rounding and would turn 6.25 into 6.0.
    """
    return math.floor(Fraction(value) * 2 + Fraction(1, 2)) / 2


def overall_band(bands: Sequence[float]) -> float:
    """Mean of the criterion bands, rounded half-up to the nearest 0.5 (§14.2)."""
    if not bands:
        raise ValueError("overall_band needs at least one criterion band")
    mean = sum((Fraction(band) for band in bands), Fraction(0)) / len(bands)
    return round_to_half_band(mean)


def median_band(bands: Sequence[float]) -> float:
    """Median across samples; an even count can land on a quarter, so round it like a band."""
    return round_to_half_band(Fraction(statistics.median(bands)))


def parse_json_object(raw: str) -> dict[str, Any]:
    """Parse the model's reply as one JSON object, or raise ``ValueError``."""
    try:
        data = json.loads(strip_code_fences(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Reply is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("Reply must be a single JSON object")
    return data


def run_with_retry(llm: RubricLLM, prompt: str, system: str, parse: Callable[[str], T]) -> T:
    """Call the model; if ``parse`` rejects the reply, retry once with the error appended."""
    last_error = ""
    for attempt in range(2):
        full_prompt = (
            prompt if attempt == 0 else prompt + RUBRIC_RETRY_SUFFIX.format(error=last_error)
        )
        raw = llm.complete(full_prompt, system=system)
        try:
            return parse(raw)
        except ValueError as exc:  # pydantic.ValidationError is a ValueError too
            last_error = str(exc)
    raise RubricError(last_error)
