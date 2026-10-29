"""POST /questions/generate: LLM-written questions with cached, validated answer keys."""

from typing import Annotated, get_args

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ielts_coach.config import Settings, get_settings
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.generation.prompts import CURRENT_PROMPT_VERSION
from ielts_coach.generation.question_gen import (
    AnthropicLLM,
    GenerationError,
    LLMClient,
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


def get_llm(settings: Annotated[Settings, Depends(get_settings)]) -> LLMClient:
    """The real Anthropic client. Tests override this dependency with a fake."""
    if settings.anthropic_api_key is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "ANTHROPIC_API_KEY is not configured"
        )
    return AnthropicLLM(settings.anthropic_api_key, settings.llm_model)


@router.post("/questions/generate", response_model=GenerateResponse)
def generate(
    body: GenerateRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    llm: Annotated[LLMClient, Depends(get_llm)],
) -> GenerateResponse:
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

    try:
        questions = generate_questions(body.passage_id, passage.text, body.n, body.types, llm)
    except GenerationError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"The model returned invalid questions: {exc}"
        ) from exc

    repo.save_generated_questions(body.passage_id, CURRENT_PROMPT_VERSION, questions)
    return GenerateResponse(
        passage_id=body.passage_id,
        prompt_version=CURRENT_PROMPT_VERSION,
        cached=False,
        questions=questions,
    )
