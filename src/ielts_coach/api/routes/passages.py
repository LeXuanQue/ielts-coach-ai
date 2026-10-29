"""GET /passages: metadata only (the text is served through search / question endpoints)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.schemas import Difficulty, Topic

router = APIRouter(tags=["passages"])


class PassageMeta(BaseModel):
    passage_id: str
    title: str
    topic: Topic
    difficulty: Difficulty
    question_count: int


@router.get("/passages", response_model=list[PassageMeta])
def list_passages(
    repo: Annotated[Repository, Depends(get_repository)],
    topic: Topic | None = None,
    difficulty: Difficulty | None = None,
) -> list[PassageMeta]:
    """List passages, optionally filtered by topic and/or difficulty."""
    return [
        PassageMeta(
            passage_id=row.passage_id,
            title=row.title,
            topic=row.topic,  # type: ignore[arg-type]
            difficulty=row.difficulty,  # type: ignore[arg-type]
            question_count=len(row.questions),
        )
        for row in repo.list_passages(topic, difficulty)
    ]
