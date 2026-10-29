"""POST /vocab/quiz: multiple-choice vocabulary items built from the vocab collection."""

import random
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ielts_coach.config import Settings, get_settings
from ielts_coach.rag.store import make_client
from ielts_coach.rag.vocab_store import VocabStore
from ielts_coach.schemas import Difficulty
from ielts_coach.vocab_quiz import QuizItem, build_quiz

router = APIRouter(tags=["vocab"])

VocabStoreFactory = Callable[[], VocabStore]


def get_vocab_store_factory(
    settings: Annotated[Settings, Depends(get_settings)],
) -> VocabStoreFactory:
    """Return a function that opens the vocab store on demand.

    Lazy on purpose: Reading requests to ``/score`` never touch Chroma.
    """
    return lambda: VocabStore(make_client(settings.chroma_dir))


def get_rng() -> random.Random:
    """Source of randomness for the quiz; tests override it with a seeded one."""
    return random.Random()


class QuizRequest(BaseModel):
    topic: str | None = None
    band_level: Difficulty | None = None
    n: int = Field(default=5, ge=1, le=20)


class QuizResponse(BaseModel):
    items: list[QuizItem]


@router.post("/vocab/quiz", response_model=QuizResponse)
def make_quiz(
    body: QuizRequest,
    open_store: Annotated[VocabStoreFactory, Depends(get_vocab_store_factory)],
    rng: Annotated[random.Random, Depends(get_rng)],
) -> QuizResponse:
    """Build up to ``n`` items for the topic / band; answers are scored via ``/score``
    with ``module="vocab"``."""
    store = open_store()
    candidates = store.list_entries(body.topic, body.band_level)
    if not candidates:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No vocabulary matches that topic and band_level "
            "(has `python -m ielts_coach.scripts.ingest_vocab` been run?)",
        )
    pool = store.list_entries()
    return QuizResponse(items=build_quiz(candidates, pool, body.n, rng))
