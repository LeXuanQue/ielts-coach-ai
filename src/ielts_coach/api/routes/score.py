"""POST /score: rule-based scoring plus attempt logging."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from ielts_coach.api.routes.vocab import VocabStoreFactory, get_vocab_store_factory
from ielts_coach.db.repository import Repository, passage_id_of
from ielts_coach.db.session import get_repository
from ielts_coach.scoring.rules import ErrorType, score_answer
from ielts_coach.vocab_quiz import vocab_question, vocab_question_id

router = APIRouter(tags=["score"])


class ScoreRequest(BaseModel):
    learner_id: int
    question_id: str
    user_answer: str
    module: Literal["reading", "vocab", "listening"]


class ScoreResponse(BaseModel):
    is_correct: bool
    correct_answer: str
    explanation: str
    error_type: ErrorType | None


@router.post("/score", response_model=ScoreResponse)
def score(
    body: ScoreRequest,
    repo: Annotated[Repository, Depends(get_repository)],
    open_vocab_store: Annotated[VocabStoreFactory, Depends(get_vocab_store_factory)],
) -> ScoreResponse:
    """Score one answer with deterministic rules and log the attempt (never uses an LLM)."""
    if repo.get_learner(body.learner_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Learner {body.learner_id} not found")
    if body.module == "vocab":
        vocab_id = passage_id_of(body.question_id)
        if body.question_id != vocab_question_id(vocab_id):
            question = None
        else:
            entry = open_vocab_store().get_entry(vocab_id)
            question = None if entry is None else vocab_question(entry)
    else:
        question = repo.find_question(body.question_id, module=body.module)
    if question is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Question {body.question_id!r} not found")

    result = score_answer(question, body.user_answer)
    repo.record_attempt(body.learner_id, question, body.module, body.user_answer, result)
    return ScoreResponse(**result.model_dump())
