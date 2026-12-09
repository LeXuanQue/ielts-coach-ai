"""POST /questions/generate: LLM-written questions with cached, validated answer keys."""

from typing import Annotated, get_args

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ielts_coach.api.routes.writing import llm_upstream_response
from ielts_coach.config import Settings, get_settings
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.generation.llm_factory import make_question_llm, not_configured_message
from ielts_coach.generation.prompts import CURRENT_PROMPT_VERSION
from ielts_coach.generation.question_gen import (
    GenerationError,
    LLMClient,
    LLMUpstreamError,
    generate_questions,
)
from ielts_coach.schemas import NonEmptyStr, Question, QuestionType

router = APIRouter(tags=["questions"])

ALL_TYPES: tuple[QuestionType, ...] = get_args(QuestionType)


class GenerateRequest(BaseModel):
    passage_id: NonEmptyStr
    n: int = Field(default=3, ge=1, le=10)
    types: list[QuestionType] = Field(default_factory=lambda: list(ALL_TYPES), min_length=1)


class GenerateResponse(BaseModel):
    passage_id: str
    prompt_version: str
    cached: bool
    questions: list[Question]


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLMClient | None:
    """The configured LLM client, or ``None`` if unconfigured. Tests override with a fake."""
    return make_question_llm(settings)


@router.post("/questions/generate", response_model=GenerateResponse)
def generate(
    body: GenerateRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    settings: Annotated[Settings, Depends(get_settings)],
    llm: Annotated[LLMClient | None, Depends(get_llm)],
) -> GenerateResponse | JSONResponse:
    """Return ``n`` questions for a passage, from the cache when possible (saves API cost)."""
    passage = repo.get_passage(body.passage_id)
    if passage is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Passage {body.passage_id!r} not found")

    cached = [
        q
        for q in repo.get_cached_questions(body.passage_id, CURRENT_PROMPT_VERSION)
        if q.type in body.types
    ]
    if len(cached) >= body.n:
        return GenerateResponse(
            passage_id=body.passage_id,
            prompt_version=CURRENT_PROMPT_VERSION,
            cached=True,
            questions=cached[: body.n],
        )

    if llm is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, not_configured_message(settings))

    try:
        drafts = generate_questions(body.passage_id, passage.text, body.n, body.types, llm)
    except GenerationError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"The model returned invalid questions: {exc}"
        ) from exc
    except LLMUpstreamError as exc:
        return llm_upstream_response(exc)

    questions = repo.save_generated_questions(body.passage_id, CURRENT_PROMPT_VERSION, drafts)
    return GenerateResponse(
        passage_id=body.passage_id,
        prompt_version=CURRENT_PROMPT_VERSION,
        cached=False,
        questions=questions,
    )
