"""SQLAlchemy tables from docs/SPEC.md §6 (SQLite)."""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class LearnerRow(Base):
    __tablename__ = "learners"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    target_band: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class PassageRow(Base):
    """Passage metadata + text + hand-written questions, so scoring never reads raw JSON."""

    __tablename__ = "passages"

    passage_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    topic: Mapped[str] = mapped_column(String(30), index=True)
    difficulty: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(30))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class AttemptRow(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id"), index=True)
    question_id: Mapped[str] = mapped_column(String(80))
    module: Mapped[str] = mapped_column(String(20))
    user_answer: Mapped[str] = mapped_column(Text)
    is_correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ErrorLogRow(Base):
    __tablename__ = "error_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id"), index=True)
    question_id: Mapped[str] = mapped_column(String(80))
    error_type: Mapped[str] = mapped_column(String(30))
    skill_tag: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class GeneratedQuestionRow(Base):
    """LLM output cache, keyed by ``(passage_id, prompt_version)`` (filled in Phase 4)."""

    __tablename__ = "generated_questions"
    __table_args__ = (UniqueConstraint("passage_id", "prompt_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    passage_id: Mapped[str] = mapped_column(ForeignKey("passages.passage_id"), index=True)
    prompt_version: Mapped[str] = mapped_column(String(30))
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ListeningItemRow(Base):
    """A listening item (docs/SPEC.md §6.3). ``transcript`` holds the answers: never send it
    to a learner before they have submitted."""

    __tablename__ = "listening_items"

    listening_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    topic: Mapped[str] = mapped_column(String(30), index=True)
    difficulty: Mapped[str] = mapped_column(String(20), index=True)
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(30))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    retrieved_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    audio_file: Mapped[str] = mapped_column(String(100))
    audio_sha256: Mapped[str] = mapped_column(String(64))
    duration_seconds: Mapped[float] = mapped_column(Float)
    transcript: Mapped[str] = mapped_column(Text)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class WritingPromptRow(Base):
    __tablename__ = "writing_prompts"

    prompt_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    task: Mapped[str] = mapped_column(String(10))
    topic: Mapped[str] = mapped_column(String(30), index=True)
    prompt_text: Mapped[str] = mapped_column(Text)
    min_words: Mapped[int] = mapped_column(Integer)
    time_limit_minutes: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(30))


class WritingSubmissionRow(Base):
    """One graded essay. ``criteria`` is the validated rubric output (§6.6)."""

    __tablename__ = "writing_submissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id"), index=True)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("writing_prompts.prompt_id"))
    essay_text: Mapped[str] = mapped_column(Text)
    word_count: Mapped[int] = mapped_column(Integer)
    rubric_version: Mapped[str] = mapped_column(String(30))
    model: Mapped[str] = mapped_column(String(100))
    criteria: Mapped[dict[str, Any]] = mapped_column(JSON)
    overall_band: Mapped[float] = mapped_column(Float)
    strengths: Mapped[list[str]] = mapped_column(JSON)
    improvements: Mapped[list[str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SpeakingPromptRow(Base):
    __tablename__ = "speaking_prompts"

    prompt_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    part: Mapped[int] = mapped_column(Integer, index=True)
    topic: Mapped[str] = mapped_column(String(50), index=True)
    prompt_text: Mapped[str] = mapped_column(Text)
    cue_points: Mapped[list[str]] = mapped_column(JSON, default=list)
    prep_seconds: Mapped[int] = mapped_column(Integer)
    max_speak_seconds: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(Text)
    license: Mapped[str] = mapped_column(String(30))


class SpeakingAttemptRow(Base):
    """One graded recording. The audio itself is not stored (privacy, §6.8)."""

    __tablename__ = "speaking_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("learners.id"), index=True)
    prompt_id: Mapped[str] = mapped_column(ForeignKey("speaking_prompts.prompt_id"))
    transcript: Mapped[str] = mapped_column(Text)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON)
    criteria: Mapped[dict[str, Any]] = mapped_column(JSON)
    overall_band: Mapped[float] = mapped_column(Float)
    asr_model: Mapped[str] = mapped_column(String(100))
    rubric_version: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
