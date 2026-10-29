"""POST /learners and GET /learners/{id}/progress."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ielts_coach.db.repository import Progress, Repository
from ielts_coach.db.session import get_repository
from ielts_coach.schemas import NonEmptyStr

router = APIRouter(tags=["learners"])

RepoDep = Annotated[Repository, Depends(get_repository)]


class LearnerCreate(BaseModel):
    name: NonEmptyStr = Field(max_length=100)
    target_band: float = Field(ge=1.0, le=9.0)


class LearnerOut(BaseModel):
    id: int
    name: str
    target_band: float
    created_at: datetime


@router.post("/learners", response_model=LearnerOut, status_code=status.HTTP_201_CREATED)
def create_learner(body: LearnerCreate, repo: RepoDep) -> LearnerOut:
    """Create a learner profile."""
    learner = repo.create_learner(body.name, body.target_band)
    return LearnerOut(
        id=learner.id,
        name=learner.name,
        target_band=learner.target_band,
        created_at=learner.created_at,
    )


@router.get("/learners/{learner_id}/progress", response_model=Progress)
def get_progress(learner_id: int, repo: RepoDep) -> Progress:
    """Accuracy by skill_tag and question type."""
    if repo.get_learner(learner_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Learner {learner_id} not found")
    return repo.progress(learner_id)
