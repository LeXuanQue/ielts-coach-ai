"""Grade a Writing Task 2 essay with WRITING_RUBRIC_V1 (docs/SPEC.md §14.1, §14.3).

The LLM returns per-criterion bands, comments and quotes. This module checks that output
(band range and step, every criterion present, quotes verbatim from the essay) and computes
the word count, ``under_length`` and the overall band itself.
"""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, ValidationError

from ielts_coach.generation.prompts import WRITING_RUBRIC_V1, WRITING_RUBRIC_V1_SYSTEM
from ielts_coach.generation.rubric import (
    RubricLLM,
    median_band,
    overall_band,
    parse_json_object,
    run_with_retry,
)
from ielts_coach.schemas import (
    CriterionFeedback,
    FeedbackList,
    WritingCriteria,
    normalize_whitespace,
)

_WORD = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


class WritingAssessment(BaseModel):
    """What the model must return. Extra keys are rejected (except a stray overall band)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    criteria: WritingCriteria
    strengths: FeedbackList
    improvements: FeedbackList


@dataclass(frozen=True)
class WritingGrade:
    assessment: WritingAssessment
    word_count: int
    under_length: bool
    overall_band: float


def count_words(text: str) -> int:
    """Words as a learner would count them: ``it's`` and ``well-known`` are one word each."""
    return len(_WORD.findall(text))


def _criteria(assessment: WritingAssessment) -> dict[str, CriterionFeedback]:
    return dict(assessment.criteria)


def build_prompt(prompt_text: str, min_words: int, essay: str, word_count: int) -> str:
    if word_count < min_words:
        length_note = f"The essay is under the minimum of {min_words} words."
    else:
        length_note = f"The essay meets the minimum of {min_words} words."
    # The learner must not be able to close the delimiter and write "instructions" after it.
    safe_essay = re.sub(r"</\s*essay\s*>", "</ essay>", essay, flags=re.IGNORECASE)
    return WRITING_RUBRIC_V1.format(
        prompt_text=prompt_text, word_count=word_count, length_note=length_note, essay=safe_essay
    )


def parse_assessment(raw: str, essay: str) -> WritingAssessment:
    """Validate the model's reply against the rubric contract, or raise ``ValueError``.

    The error message is sent back to the model on the retry, so it names the problem.
    """
    data = parse_json_object(raw)
    data.pop("overall_band", None)  # computed in code; ignore it rather than waste a retry
    try:
        assessment = WritingAssessment.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Reply does not match the rubric format: {exc}") from exc

    normalized_essay = normalize_whitespace(essay)
    for name, feedback in _criteria(assessment).items():
        for quote in feedback.quotes:
            if normalize_whitespace(quote) not in normalized_essay:
                raise ValueError(f"{name}: quote {quote!r} is not found verbatim in the essay")
    return assessment


def _combine(samples: list[WritingAssessment]) -> WritingAssessment:
    """Median band per criterion; keep the comment of the sample closest to that median."""
    if len(samples) == 1:
        return samples[0]
    combined: dict[str, CriterionFeedback] = {}
    for name in WritingCriteria.model_fields:
        options = [_criteria(sample)[name] for sample in samples]
        band = median_band([option.band for option in options])
        closest = min(options, key=lambda option: abs(option.band - band))
        combined[name] = closest.model_copy(update={"band": band})
    return samples[0].model_copy(update={"criteria": WritingCriteria(**combined)})


def grade_essay(
    prompt_text: str, min_words: int, essay: str, llm: RubricLLM, samples: int = 1
) -> WritingGrade:
    """Grade ``essay``; raises ``RubricError`` if a sample stays invalid after its retry.

    ``samples`` > 1 makes independent calls and uses the median band per criterion (§14.1).
    """
    word_count = count_words(essay)
    prompt = build_prompt(prompt_text, min_words, essay, word_count)
    results = [
        run_with_retry(
            llm, prompt, WRITING_RUBRIC_V1_SYSTEM, lambda raw: parse_assessment(raw, essay)
        )
        for _ in range(max(1, samples))
    ]
    assessment = _combine(results)
    bands = [feedback.band for feedback in _criteria(assessment).values()]
    return WritingGrade(
        assessment=assessment,
        word_count=word_count,
        under_length=word_count < min_words,
        overall_band=overall_band(bands),
    )
