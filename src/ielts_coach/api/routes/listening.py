"""Listening items (docs/SPEC.md §6.3, §7). The transcript holds the answers, so it is only
served after the learner has answered at least one question of the item."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ielts_coach.api.routes.passages import PublicQuestion, public_questions
from ielts_coach.config import Settings, get_settings
from ielts_coach.db.models import ListeningItemRow
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.schemas import Difficulty, Topic

router = APIRouter(tags=["listening"])

RepoDep = Annotated[Repository, Depends(get_repository)]

AUDIO_MEDIA_TYPES = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
    ".webm": "audio/webm",
}


class ListeningMeta(BaseModel):
    listening_id: str
    title: str
    topic: Topic
    difficulty: Difficulty
    duration_seconds: float
    question_count: int


class ListeningDetail(ListeningMeta):
    source: str
    license: str
    attribution: str | None
    questions: list[PublicQuestion]


class Transcript(BaseModel):
    listening_id: str
    transcript: str


def _meta(row: ListeningItemRow) -> dict[str, object]:
    return {
        "listening_id": row.listening_id,
        "title": row.title,
        "topic": row.topic,
        "difficulty": row.difficulty,
        "duration_seconds": row.duration_seconds,
        "question_count": len(row.questions),
    }


def _get_or_404(repo: Repository, listening_id: str) -> ListeningItemRow:
    row = repo.get_listening_item(listening_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Listening item {listening_id!r} not found")
    return row


def audio_dir(settings: Settings) -> Path:
    return settings.passages_dir.parent / "audio"


@router.get("/listening/items", response_model=list[ListeningMeta])
def list_items(
    repo: RepoDep, topic: Topic | None = None, difficulty: Difficulty | None = None
) -> list[ListeningMeta]:
    """Metadata only: no transcript, no answers."""
    return [ListeningMeta(**_meta(row)) for row in repo.list_listening_items(topic, difficulty)]


@router.get("/listening/items/{listening_id}", response_model=ListeningDetail)
def get_item(listening_id: str, repo: RepoDep) -> ListeningDetail:
    """Item metadata plus public questions (no answer key)."""
    row = _get_or_404(repo, listening_id)
    return ListeningDetail(
        **_meta(row),
        source=row.source,
        license=row.license,
        attribution=row.attribution,
        questions=public_questions(row.questions),
    )


@router.get("/listening/items/{listening_id}/audio")
def get_audio(
    listening_id: str, repo: RepoDep, settings: Annotated[Settings, Depends(get_settings)]
) -> FileResponse:
    """Stream the audio file; the path comes only from the DB and must stay in data/raw/audio."""
    row = _get_or_404(repo, listening_id)
    base = audio_dir(settings).resolve()
    path = (base / row.audio_file).resolve()
    if not path.is_relative_to(base) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Audio for {listening_id!r} not found")
    media_type = AUDIO_MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type)


@router.get("/listening/items/{listening_id}/transcript", response_model=Transcript)
def get_transcript(listening_id: str, learner_id: int, repo: RepoDep) -> Transcript:
    """The transcript, only once the learner has answered a question of this item."""
    row = _get_or_404(repo, listening_id)
    if not repo.has_attempt_on(learner_id, listening_id):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "Answer at least one question before reading the transcript"
        )
    return Transcript(listening_id=row.listening_id, transcript=row.transcript)
