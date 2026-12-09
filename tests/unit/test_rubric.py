"""Band arithmetic and the shared retry loop for LLM rubric grading (docs/SPEC.md §14)."""

import pytest

from ielts_coach.generation.question_gen import LLMUpstreamError
from ielts_coach.generation.rubric import (
    RubricError,
    median_band,
    overall_band,
    parse_json_object,
    run_with_retry,
)


@pytest.mark.parametrize(
    ("bands", "expected"),
    [
        ([6.0, 6.0, 6.0, 6.0], 6.0),
        ([6.5, 6.0, 6.0, 6.0], 6.0),  # mean 6.125 -> 6.0
        ([6.5, 6.0, 6.5, 6.0], 6.5),  # mean 6.25 -> 6.5 (half-up at the quarter point)
        ([6.5, 6.5, 6.5, 6.0], 6.5),  # mean 6.375 -> 6.5
        ([7.0, 6.5, 7.0, 6.5], 7.0),  # mean 6.75 -> 7.0 (half-up)
        ([6.5, 6.5, 6.0, 6.0], 6.5),  # mean 6.25; Python's round(12.5)/2 would give 6.0
        ([4.5, 4.5, 4.5, 4.0], 4.5),  # mean 4.375
        ([0.0, 0.0, 0.0, 0.5], 0.0),  # mean 0.125
        ([9.0, 9.0, 9.0, 8.5], 9.0),  # mean 8.875
        ([6.0, 6.0, 6.5], 6.0),  # speaking: mean 6.1667
        ([6.0, 6.5, 6.5], 6.5),  # speaking: mean 6.3333
    ],
)
def test_overall_band_rounds_half_up_to_nearest_half(bands: list[float], expected: float) -> None:
    assert overall_band(bands) == expected


def test_overall_band_needs_at_least_one_criterion() -> None:
    with pytest.raises(ValueError):
        overall_band([])


@pytest.mark.parametrize(
    ("bands", "expected"),
    [([6.0], 6.0), ([6.0, 7.0, 6.5], 6.5), ([6.0, 6.5], 6.5), ([5.0, 6.0], 5.5)],
)
def test_median_band_is_a_valid_half_step(bands: list[float], expected: float) -> None:
    assert median_band(bands) == expected


def test_parse_json_object_strips_fences_and_needs_an_object() -> None:
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_json_object("Band 7, well done!")
    with pytest.raises(ValueError, match="JSON object"):
        parse_json_object("[1, 2]")


class ScriptedLLM:
    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[str, str | None]] = []

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls.append((prompt, system))
        return self.replies.pop(0)


def parse_int(raw: str) -> int:
    if not raw.isdigit():
        raise ValueError(f"{raw!r} is not a number")
    return int(raw)


def test_run_with_retry_returns_first_valid_reply() -> None:
    llm = ScriptedLLM("7")

    assert run_with_retry(llm, "prompt", "system", parse_int) == 7
    assert llm.calls == [("prompt", "system")]


def test_run_with_retry_appends_the_error_and_retries_once() -> None:
    llm = ScriptedLLM("seven", "7")

    assert run_with_retry(llm, "prompt", "system", parse_int) == 7
    retry_prompt = llm.calls[1][0]
    assert retry_prompt.startswith("prompt")
    assert "'seven' is not a number" in retry_prompt


def test_run_with_retry_gives_up_after_the_second_invalid_reply() -> None:
    llm = ScriptedLLM("seven", "eight", "9")

    with pytest.raises(RubricError, match="'eight' is not a number"):
        run_with_retry(llm, "prompt", "system", parse_int)
    assert len(llm.calls) == 2


def test_run_with_retry_propagates_upstream_error_without_retrying() -> None:
    class FailingLLM:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str | None]] = []

        def complete(self, prompt: str, *, system: str | None = None) -> str:
            self.calls.append((prompt, system))
            raise LLMUpstreamError("timeout")

    llm = FailingLLM()
    with pytest.raises(LLMUpstreamError, match="timeout"):
        run_with_retry(llm, "prompt", "system", parse_int)
    assert len(llm.calls) == 1
