"""All SQLite reads and writes live here, so routes never build queries themselves."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ielts_coach.db.models import (
    AttemptRow,
    ErrorLogRow,
    GeneratedQuestionRow,
    LearnerRow,
    ListeningItemRow,
    PassageRow,
    WritingPromptRow,
    WritingSubmissionRow,
)
from ielts_coach.schemas import Passage, Question, WritingPrompt
from ielts_coach.scoring.rules import ScoreResult
from ielts_coach.validation import load_passages


class AccuracyBucket(BaseModel):
    """Attempts and correct answers for one skill tag or question type."""

    attempts: int
    correct: int
    accuracy: float


class Progress(BaseModel):
    """A learner's accuracy broken down by skill_tag and question type."""

    learner_id: int
    total_attempts: int
    by_skill_tag: dict[str, AccuracyBucket]
    by_question_type: dict[str, AccuracyBucket]


def _bucketise(counts: dict[str, list[int]]) -> dict[str, AccuracyBucket]:
    return {
        key: AccuracyBucket(attempts=total, correct=correct, accuracy=correct / total)
        for key, (total, correct) in sorted(counts.items())
    }


VOCAB_QUIZ_TYPE = "vocab_quiz"  # progress bucket for module="vocab" attempts


def passage_id_of(question_id: str) -> str:
    """``p_001_q03`` -> ``p_001`` (question ids always start with ``<passage_id>_q``)."""
    return question_id.rsplit("_q", 1)[0]


class Repository:
    """Thin wrapper around one SQLAlchemy session."""

    def __init__(self, session: Session) -> None:
        self.session = session

    # --- learners ---------------------------------------------------------

    def create_learner(self, name: str, target_band: float) -> LearnerRow:
        learner = LearnerRow(name=name, target_band=target_band)
        self.session.add(learner)
        self.session.commit()
        return learner

    def get_learner(self, learner_id: int) -> LearnerRow | None:
        return self.session.get(LearnerRow, learner_id)

    # --- passages & questions --------------------------------------------

    def upsert_passages(self, passages: Iterable[Passage]) -> int:
        """Insert or update passages (with their questions); returns how many were written."""
        count = 0
        for passage in passages:
            self.session.merge(
                PassageRow(
                    passage_id=passage.passage_id,
                    title=passage.title,
                    topic=passage.topic,
                    difficulty=passage.difficulty,
                    source=passage.source,
                    license=passage.license,
                    source_url=passage.source_url,
                    retrieved_at=passage.retrieved_at,
                    attribution=passage.attribution,
                    text=passage.text,
                    questions=[q.model_dump(mode="json") for q in passage.questions],
                )
            )
            count += 1
        self.session.commit()
        return count

    def seed_from_directory(self, passages_dir: Path) -> int:
        """Load every valid passage JSON in ``passages_dir``; invalid files are skipped."""
        if not passages_dir.is_dir():
            return 0
        return self.upsert_passages(load_passages(passages_dir).valid)

    def list_passages(
        self, topic: str | None = None, difficulty: str | None = None
    ) -> list[PassageRow]:
        query = select(PassageRow).order_by(PassageRow.passage_id)
        if topic is not None:
            query = query.where(PassageRow.topic == topic)
        if difficulty is not None:
            query = query.where(PassageRow.difficulty == difficulty)
        return list(self.session.scalars(query))

    def get_passage(self, passage_id: str) -> PassageRow | None:
        return self.session.get(PassageRow, passage_id)

    def get_cached_questions(self, passage_id: str, prompt_version: str) -> list[Question]:
        """Questions generated earlier for this passage with this prompt version (may be empty)."""
        row = self.session.scalars(
            select(GeneratedQuestionRow).where(
                GeneratedQuestionRow.passage_id == passage_id,
                GeneratedQuestionRow.prompt_version == prompt_version,
            )
        ).first()
        return [] if row is None else [Question.model_validate(raw) for raw in row.questions]

    def save_generated_questions(
        self, passage_id: str, prompt_version: str, questions: Sequence[Question]
    ) -> None:
        """Store (or replace) the cached questions for ``(passage_id, prompt_version)``."""
        payload = [q.model_dump(mode="json") for q in questions]
        row = self.session.scalars(
            select(GeneratedQuestionRow).where(
                GeneratedQuestionRow.passage_id == passage_id,
                GeneratedQuestionRow.prompt_version == prompt_version,
            )
        ).first()
        if row is None:
            self.session.add(
                GeneratedQuestionRow(
                    passage_id=passage_id, prompt_version=prompt_version, questions=payload
                )
            )
        else:
            row.questions = payload
        self.session.commit()

    def find_question(self, question_id: str) -> Question | None:
        """Look in passages, then listening items, then cached LLM-generated questions."""
        passage_id = passage_id_of(question_id)  # also works for listening ids (l_001_q03)

        for owner in (
            self.session.get(PassageRow, passage_id),
            self.session.get(ListeningItemRow, passage_id),
        ):
            if owner is not None:
                for raw in owner.questions:
                    if raw["question_id"] == question_id:
                        return Question.model_validate(raw)

        cached = self.session.scalars(
            select(GeneratedQuestionRow).where(GeneratedQuestionRow.passage_id == passage_id)
        )
        for row in cached:
            for raw in row.questions:
                if raw["question_id"] == question_id:
                    return Question.model_validate(raw)
        return None

    # --- attempts ---------------------------------------------------------

    def record_attempt(
        self,
        learner_id: int,
        question: Question,
        module: str,
        user_answer: str,
        result: ScoreResult,
    ) -> None:
        """Save the attempt and, if it was wrong, one error_log row."""
        self.session.add(
            AttemptRow(
                learner_id=learner_id,
                question_id=question.question_id,
                module=module,
                user_answer=user_answer,
                is_correct=result.is_correct,
            )
        )
        if result.error_type is not None:
            self.session.add(
                ErrorLogRow(
                    learner_id=learner_id,
                    question_id=question.question_id,
                    error_type=result.error_type,
                    skill_tag=question.skill_tag,
                )
            )
        self.session.commit()

    def progress(self, learner_id: int) -> Progress:
        """Accuracy by skill tag and question type, over every attempt we can still resolve."""
        attempts = list(
            self.session.scalars(select(AttemptRow).where(AttemptRow.learner_id == learner_id))
        )
        by_skill: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        by_type: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        questions: dict[str, Question | None] = {}

        for attempt in attempts:
            if attempt.module == "vocab":
                # Vocab keys live in Chroma, not SQLite; the module alone tells us the buckets.
                buckets = (("vocabulary", by_skill), (VOCAB_QUIZ_TYPE, by_type))
            else:
                if attempt.question_id not in questions:
                    questions[attempt.question_id] = self.find_question(attempt.question_id)
                question = questions[attempt.question_id]
                if question is None:
                    continue
                buckets = ((question.skill_tag, by_skill), (question.type, by_type))
            for key, counts in buckets:
                counts[key][0] += 1
                counts[key][1] += int(attempt.is_correct)

        return Progress(
            learner_id=learner_id,
            total_attempts=len(attempts),
            by_skill_tag=_bucketise(by_skill),
            by_question_type=_bucketise(by_type),
        )

    # --- writing ----------------------------------------------------------

    def upsert_writing_prompts(self, prompts: Iterable[WritingPrompt]) -> int:
        """Insert or update Writing prompts; returns how many were written."""
        count = 0
        for prompt in prompts:
            self.session.merge(WritingPromptRow(**prompt.model_dump()))
            count += 1
        self.session.commit()
        return count

    def get_writing_prompt(self, prompt_id: str) -> WritingPromptRow | None:
        return self.session.get(WritingPromptRow, prompt_id)

    def save_writing_submission(self, submission: WritingSubmissionRow) -> WritingSubmissionRow:
        """Store one graded essay and return it with its new ``id``."""
        self.session.add(submission)
        self.session.commit()
        return submission
