"""LLM question generation with validation, an anti-hallucination check and one retry.

The LLM only *writes* questions here. Every answer key is checked against the passage
before it is accepted, and learners' answers are never graded by the model.
"""

import json
import re
from collections.abc import Sequence
from typing import Any, Protocol

from pydantic import SecretStr, ValidationError

from ielts_coach.generation.prompts import QUESTION_GEN_V2, RETRY_SUFFIX
from ielts_coach.schemas import Question, QuestionType, normalize_whitespace

# Generated ids start here so they can never collide with hand-written ones (q01..q49).
FIRST_GENERATED_NUMBER = 50

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class LLMClient(Protocol):
    """Anything that turns a prompt into text. Tests pass a fake; production uses Anthropic."""

    def complete(self, prompt: str) -> str: ...


class GenerationError(Exception):
    """The model failed to produce valid questions after the retry (maps to HTTP 502)."""


class LLMUpstreamError(Exception):
    """An upstream LLM API request failed (network, auth, rate limit, timeout)."""


class AnthropicLLM:
    """``LLMClient`` backed by the Anthropic Messages API."""

    def __init__(
        self, api_key: SecretStr, model: str, max_tokens: int = 4096, timeout: float = 60.0
    ) -> None:
        import anthropic  # imported here so tests and non-LLM routes need no SDK

        self.timeout_seconds = timeout
        self._client = anthropic.Anthropic(api_key=api_key.get_secret_value(), timeout=timeout)
        self._api_error: type[Exception] = anthropic.AnthropicError
        self._model = model
        self._max_tokens = max_tokens

    def complete(self, prompt: str) -> str:
        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                messages=[{"role": "user", "content": prompt}],
            )
        except self._api_error as exc:
            raise LLMUpstreamError(f"Anthropic API request failed: {exc}") from exc
        return "".join(block.text for block in message.content if block.type == "text")


def strip_code_fences(raw: str) -> str:
    """Remove a surrounding ```json ... ``` fence if the model added one."""
    return _FENCE.sub("", raw.strip()).strip()


def parse_questions(
    raw: str, passage_id: str, passage_text: str, n: int, types: Sequence[QuestionType]
) -> list[Question]:
    """Turn the model's raw reply into validated questions, or raise ``ValueError``.

    The message of the error is fed back to the model on the retry, so keep it specific.
    """
    try:
        data = json.loads(strip_code_fences(raw))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Reply is not valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("Reply must be a JSON list of question objects")
    if len(data) < n:
        raise ValueError(f"Expected {n} questions but got {len(data)}")

    normalized_passage = normalize_whitespace(passage_text)
    questions: list[Question] = []
    for index, item in enumerate(data[:n]):
        if not isinstance(item, dict):
            raise ValueError(f"Question {index + 1} is not a JSON object")
        raw_question: dict[str, Any] = {
            **item,
            "question_id": f"{passage_id}_q{FIRST_GENERATED_NUMBER + index:02d}",
        }
        try:
            question = Question.model_validate(raw_question)
        except ValidationError as exc:
            raise ValueError(f"Question {index + 1} is invalid: {exc}") from exc

        if question.type not in types:
            raise ValueError(
                f"Question {index + 1} has type {question.type!r}, not in {list(types)}"
            )
        _check_evidence(question, normalized_passage, index + 1)
        questions.append(question)
    return questions


def _check_evidence(question: Question, normalized_passage: str, number: int) -> None:
    """Anti-hallucination: evidence must be quoted verbatim, except for NOT GIVEN answers."""
    if question.correct_answer.lower() == "not given":
        return  # the schema already guarantees evidence is None here
    if question.evidence is None:
        raise ValueError(f"Question {number} needs an evidence sentence from the passage")
    if normalize_whitespace(question.evidence) not in normalized_passage:
        raise ValueError(
            f"Question {number}: evidence {question.evidence!r} "
            "is not found verbatim in the passage"
        )


def generate_questions(
    passage_id: str,
    passage_text: str,
    n: int,
    types: Sequence[QuestionType],
    llm: LLMClient,
) -> list[Question]:
    """Ask the model for ``n`` questions; retry once with the error appended, then give up."""
    prompt = QUESTION_GEN_V2.format(
        passage_id=passage_id, passage_text=passage_text, n=n, types=", ".join(types)
    )
    last_error = ""
    for attempt in range(2):
        full_prompt = prompt if attempt == 0 else prompt + RETRY_SUFFIX.format(error=last_error)
        raw = llm.complete(full_prompt)
        try:
            return parse_questions(raw, passage_id, passage_text, n, types)
        except ValueError as exc:
            last_error = str(exc)
    raise GenerationError(last_error)
