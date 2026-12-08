"""Grade a Speaking transcript with SPEAKING_RUBRIC_V1 (docs/SPEC.md §14.4).

Same contract as Writing: the LLM proposes per-criterion bands, the app validates them,
checks quotes are verbatim and computes the overall band (three criteria, no pronunciation).
"""

import json
import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, ValidationError

from ielts_coach.generation.prompts import SPEAKING_RUBRIC_V1, SPEAKING_RUBRIC_V1_SYSTEM
from ielts_coach.generation.rubric import (
    RubricLLM,
    overall_band,
    parse_json_object,
    run_with_retry,
)
from ielts_coach.schemas import (
    FeedbackList,
    SpeakingCriteria,
    SpeakingMetrics,
    normalize_whitespace,
)


class SpeakingAssessment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    criteria: SpeakingCriteria
    strengths: FeedbackList
    improvements: FeedbackList


@dataclass(frozen=True)
class SpeakingGrade:
    assessment: SpeakingAssessment
    overall_band: float


def build_prompt(part: int, prompt_text: str, transcript: str, metrics: SpeakingMetrics) -> str:
    safe = re.sub(r"</\s*transcript\s*>", "</ transcript>", transcript, flags=re.IGNORECASE)
    return SPEAKING_RUBRIC_V1.format(
        part=part,
        prompt_text=prompt_text,
        metrics=json.dumps(metrics.model_dump()),
        transcript=safe,
    )


def parse_assessment(raw: str, transcript: str) -> SpeakingAssessment:
    """Validate the model's reply, or raise ``ValueError`` (its message goes to the retry)."""
    data = parse_json_object(raw)
    data.pop("overall_band", None)
    data.pop("pronunciation", None)
    try:
        assessment = SpeakingAssessment.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Reply does not match the rubric format: {exc}") from exc
    normalized = normalize_whitespace(transcript).lower()
    for name, feedback in dict(assessment.criteria).items():
        for quote in feedback.quotes:
            if normalize_whitespace(quote).lower() not in normalized:
                raise ValueError(f"{name}: quote {quote!r} is not in the transcript")
    return assessment


def grade_transcript(
    part: int, prompt_text: str, transcript: str, metrics: SpeakingMetrics, llm: RubricLLM
) -> SpeakingGrade:
    """Grade the transcript; raises ``RubricError`` if the reply stays invalid after a retry."""
    prompt = build_prompt(part, prompt_text, transcript, metrics)
    assessment = run_with_retry(
        llm, prompt, SPEAKING_RUBRIC_V1_SYSTEM, lambda raw: parse_assessment(raw, transcript)
    )
    bands = [feedback.band for feedback in dict(assessment.criteria).values()]
    return SpeakingGrade(assessment=assessment, overall_band=overall_band(bands))
