"""POST /writing/submit: LLM rubric feedback for a Task 2 essay (docs/SPEC.md §6.6, §7, §14).

The result is always an estimate, never an official IELTS score.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ielts_coach.config import Settings, get_settings
from ielts_coach.db.models import WritingSubmissionRow
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.generation.prompts import WRITING_RUBRIC_VERSION
from ielts_coach.generation.rubric import AnthropicRubricLLM, RubricError, RubricLLM
from ielts_coach.schemas import NonEmptyStr, WritingFeedback
from ielts_coach.writing.grader import count_words, grade_essay

router = APIRouter(tags=["writing"])

MIN_ESSAY_WORDS = 30
MAX_ESSAY_WORDS = 1000


class WritingSubmitRequest(BaseModel):
    learner_id: int
    prompt_id: NonEmptyStr
    essay_text: str


def error_response(status_code: int, code: str, detail: str) -> JSONResponse:
    """The ``{detail, code}`` envelope with a SPEC §7 error code instead of ``http_<status>``."""
    return JSONResponse(status_code=status_code, content={"detail": detail, "code": code})


def get_rubric_llm(settings: Annotated[Settings, Depends(get_settings)]) -> RubricLLM:
    """The real Anthropic client. Tests override this dependency with a fake."""
    if settings.anthropic_api_key is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "ANTHROPIC_API_KEY is not configured"
        )
    return AnthropicRubricLLM(settings.anthropic_api_key, settings.llm_model)


@router.post(
    "/writing/submit",
    response_model=WritingFeedback,
    responses={422: {"description": "essay_too_short / essay_too_long"}, 502: {}},
)
def submit(
    body: WritingSubmitRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm: Annotated[RubricLLM, Depends(get_rubric_llm)],
) -> WritingFeedback | JSONResponse:
    """Grade the essay with WRITING_RUBRIC_V1, store it and return the feedback."""
    if repo.get_learner(body.learner_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Learner {body.learner_id} not found")
    prompt = repo.get_writing_prompt(body.prompt_id)
    if prompt is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"Writing prompt {body.prompt_id!r} not found"
        )

    words = count_words(body.essay_text)
    if words < MIN_ESSAY_WORDS:
        return error_response(
            422,
            "essay_too_short",
            f"The essay has {words} words; at least {MIN_ESSAY_WORDS} needed.",
        )
    if words > MAX_ESSAY_WORDS:
        return error_response(
            422,
            "essay_too_long",
            f"The essay has {words} words; at most {MAX_ESSAY_WORDS} allowed.",
        )

    try:
        grade = grade_essay(prompt.prompt_text, prompt.min_words, body.essay_text, llm)
    except RubricError as exc:
        return error_response(
            502, "llm_invalid_output", f"The model returned invalid feedback twice: {exc}"
        )

    assessment = grade.assessment
    row = repo.save_writing_submission(
        WritingSubmissionRow(
            learner_id=body.learner_id,
            prompt_id=prompt.prompt_id,
            essay_text=body.essay_text,
            word_count=grade.word_count,
            rubric_version=WRITING_RUBRIC_VERSION,
            model=settings.llm_model,
            criteria=assessment.criteria.model_dump(mode="json"),
            overall_band=grade.overall_band,
            strengths=list(assessment.strengths),
            improvements=list(assessment.improvements),
        )
    )
    return WritingFeedback(
        submission_id=row.id,
        word_count=grade.word_count,
        under_length=grade.under_length,
        criteria=assessment.criteria,
        overall_band=grade.overall_band,
        strengths=assessment.strengths,
        improvements=assessment.improvements,
        rubric_version=WRITING_RUBRIC_VERSION,
        model=settings.llm_model,
    )
