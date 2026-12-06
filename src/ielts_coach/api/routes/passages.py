"""GET /passages (metadata), GET /passages/{id} (text + public questions), POST /passages/search."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from ielts_coach.config import Settings, get_settings
from ielts_coach.db.repository import Repository
from ielts_coach.db.session import get_repository
from ielts_coach.rag.retriever import retrieve
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Difficulty, NonEmptyStr, QuestionType, RetrievedChunk, Topic

router = APIRouter(tags=["passages"])


class PassageMeta(BaseModel):
    passage_id: str
    title: str
    topic: Topic
    difficulty: Difficulty
    question_count: int


class PublicQuestion(BaseModel):
    """A question without its answer key (no correct_answer, variants, explanation, evidence)."""

    question_id: str
    type: QuestionType
    question_text: str
    options: list[str] = []


def public_questions(raw_questions: list[dict[str, Any]]) -> list[PublicQuestion]:
    return [
        PublicQuestion(
            question_id=raw["question_id"],
            type=raw["type"],
            question_text=raw["question_text"],
            options=list(raw.get("options") or []),
        )
        for raw in raw_questions
    ]


class PassageDetail(BaseModel):
    passage_id: str
    title: str
    topic: Topic
    difficulty: Difficulty
    text: str
    source: str
    license: str
    attribution: str | None
    questions: list[PublicQuestion]


class SearchRequest(BaseModel):
    query: NonEmptyStr
    k: int = Field(default=3, ge=1, le=20)
    filters: dict[str, str] | None = None
    min_score: float | None = None


def get_chunk_store(settings: Annotated[Settings, Depends(get_settings)]) -> ChunkStore:
    """The real store (Chroma + MiniLM). Tests override this with a fake embedder."""
    from ielts_coach.rag.embedding import get_embedder  # loads torch: only when searching

    return ChunkStore(make_client(settings.chroma_dir), get_embedder())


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
            topic=row.topic,
            difficulty=row.difficulty,
            question_count=len(row.questions),
        )
        for row in repo.list_passages(topic, difficulty)
    ]


@router.get("/passages/{passage_id}", response_model=PassageDetail)
def get_passage(
    passage_id: str, repo: Annotated[Repository, Depends(get_repository)]
) -> PassageDetail:
    """The passage text plus its questions, without the answer key."""
    row = repo.get_passage(passage_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Passage {passage_id!r} not found")
    return PassageDetail(
        passage_id=row.passage_id,
        title=row.title,
        topic=row.topic,
        difficulty=row.difficulty,
        text=row.text,
        source=row.source,
        license=row.license,
        attribution=row.attribution,
        questions=public_questions(row.questions),
    )


@router.post("/passages/search", response_model=list[RetrievedChunk])
def search(
    body: SearchRequest, store: Annotated[ChunkStore, Depends(get_chunk_store)]
) -> list[RetrievedChunk]:
    """Dense retrieval over the ingested chunks, best first."""
    try:
        return retrieve(body.query, body.k, body.filters, body.min_score, store=store)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
