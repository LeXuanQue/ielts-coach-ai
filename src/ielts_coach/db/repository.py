"""All SQLite reads and writes live here, so routes never build queries themselves."""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import datetime
from pathlib import Path
from threading import Lock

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
    SpeakingAttemptRow,
    SpeakingPromptRow,
    WritingPromptRow,
    WritingSubmissionRow,
)
from ielts_coach.generation.question_gen import FIRST_GENERATED_NUMBER
from ielts_coach.schemas import ListeningItem, Passage, Question, SpeakingPrompt, WritingPrompt
from ielts_coach.scoring.rules import ScoreResult
from ielts_coach.validation import (
    load_listening,
    load_passages,
    load_speaking_prompts,
    load_writing_prompts,
)


class AccuracyBucket(BaseModel):
    """Attempts and correct answers for one skill tag or question type."""

    attempts: int
    correct: int
    accuracy: float


class BandPoint(BaseModel):
    """One graded Writing essay or Speaking recording, for the band trend."""

    created_at: datetime
    overall_band: float


class Progress(BaseModel):
    """A learner's accuracy by skill_tag, question type and module, plus band trends."""

    learner_id: int
    total_attempts: int
    by_skill_tag: dict[str, AccuracyBucket]
    by_question_type: dict[str, AccuracyBucket]
    by_module: dict[str, AccuracyBucket] = {}
    writing_bands: list[BandPoint] = []
    speaking_bands: list[BandPoint] = []


def _bucketise(counts: dict[str, list[int]]) -> dict[str, AccuracyBucket]:
    return {
        key: AccuracyBucket(attempts=total, correct=correct, accuracy=correct / total)
        for key, (total, correct) in sorted(counts.items())
    }


VOCAB_QUIZ_TYPE = "vocab_quiz"  # progress bucket for module="vocab" attempts

# Makes "pick unused ids, then store them" one step. It covers one API process, which is how the
# app runs; several worker processes would need a database-level lock instead.
_GENERATED_LOCK = Lock()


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

    def _next_generated_number(self, passage_id: str) -> int:
        """Return the next unused generated question suffix number for ``passage_id``."""
        prefix = f"{passage_id}_q"
        highest = FIRST_GENERATED_NUMBER - 1
        rows = self.session.scalars(
            select(GeneratedQuestionRow).where(GeneratedQuestionRow.passage_id == passage_id)
        )
        for row in rows:
            for raw in row.questions:
                qid = raw["question_id"]
                if qid.startswith(prefix):
                    suffix = qid[len(prefix) :]
                    if suffix.isdigit():
                        highest = max(highest, int(suffix))
        return highest + 1

    def save_generated_questions(
        self, passage_id: str, prompt_version: str, questions: Sequence[Question]
    ) -> list[Question]:
        """Append questions to the ``(passage_id, prompt_version)`` cache and return them.

        Ids are assigned here, not by the caller: another request may have saved questions for
        this passage while the model was still writing these. The returned list is what was
        stored, so it is what the learner must be shown.
        """
        with _GENERATED_LOCK:
            self.session.expire_all()  # read what other requests have committed since
            start = self._next_generated_number(passage_id)
            saved = [
                question.model_copy(update={"question_id": f"{passage_id}_q{start + index:02d}"})
                for index, question in enumerate(questions)
            ]
            payload = [q.model_dump(mode="json") for q in saved]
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
                row.questions = [*row.questions, *payload]
            self.session.commit()
        return saved

    def find_question(self, question_id: str, module: str | None = None) -> Question | None:
        """Look up a question, scoped by ``module`` when given."""
        owner_id = passage_id_of(question_id)  # also works for listening ids (l_001_q03)

        if module == "listening":
            owners: tuple[PassageRow | ListeningItemRow | None, ...] = (
                self.session.get(ListeningItemRow, owner_id),
            )
        elif module == "reading":
            owners = (self.session.get(PassageRow, owner_id),)
        else:
            owners = (
                self.session.get(PassageRow, owner_id),
                self.session.get(ListeningItemRow, owner_id),
            )

        for owner in owners:
            if owner is not None:
                for raw in owner.questions:
                    if raw["question_id"] == question_id:
                        return Question.model_validate(raw)

        if module != "listening":
            cached = self.session.scalars(
                select(GeneratedQuestionRow).where(GeneratedQuestionRow.passage_id == owner_id)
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
        by_module: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        questions: dict[tuple[str, str], Question | None] = {}

        for attempt in attempts:
            by_module[attempt.module][0] += 1
            by_module[attempt.module][1] += int(attempt.is_correct)
            if attempt.module == "vocab":
                # Vocab keys live in Chroma, not SQLite; the module alone tells us the buckets.
                buckets = (("vocabulary", by_skill), (VOCAB_QUIZ_TYPE, by_type))
            else:
                cache_key = (attempt.module, attempt.question_id)
                if cache_key not in questions:
                    questions[cache_key] = self.find_question(
                        attempt.question_id, module=attempt.module
                    )
                question = questions[cache_key]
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
            by_module=_bucketise(by_module),
            writing_bands=[
                BandPoint(created_at=row.created_at, overall_band=row.overall_band)
                for row in reversed(self.writing_history(learner_id))
            ],
            speaking_bands=[
                BandPoint(created_at=row.created_at, overall_band=row.overall_band)
                for row in reversed(self.speaking_history(learner_id))
            ],
        )

    def has_attempt_on(self, learner_id: int, owner_id: str) -> bool:
        """True if the learner answered at least one question of ``owner_id`` (e.g. l_001)."""
        row = self.session.scalars(
            select(AttemptRow).where(
                AttemptRow.learner_id == learner_id,
                AttemptRow.question_id.startswith(f"{owner_id}_q"),
            )
        ).first()
        return row is not None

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

    def list_writing_prompts(
        self, task: str | None = None, topic: str | None = None
    ) -> list[WritingPromptRow]:
        query = select(WritingPromptRow).order_by(WritingPromptRow.prompt_id)
        if task is not None:
            query = query.where(WritingPromptRow.task == task)
        if topic is not None:
            query = query.where(WritingPromptRow.topic == topic)
        return list(self.session.scalars(query))

    def writing_history(self, learner_id: int) -> list[WritingSubmissionRow]:
        """The learner's graded essays, newest first."""
        return list(
            self.session.scalars(
                select(WritingSubmissionRow)
                .where(WritingSubmissionRow.learner_id == learner_id)
                .order_by(WritingSubmissionRow.created_at.desc(), WritingSubmissionRow.id.desc())
            )
        )

    # --- listening --------------------------------------------------------

    def upsert_listening_items(self, items: Iterable[ListeningItem]) -> int:
        count = 0
        for item in items:
            data = item.model_dump(mode="python")
            data["questions"] = [q.model_dump(mode="json") for q in item.questions]
            self.session.merge(ListeningItemRow(**data))
            count += 1
        self.session.commit()
        return count

    def list_listening_items(
        self, topic: str | None = None, difficulty: str | None = None
    ) -> list[ListeningItemRow]:
        query = select(ListeningItemRow).order_by(ListeningItemRow.listening_id)
        if topic is not None:
            query = query.where(ListeningItemRow.topic == topic)
        if difficulty is not None:
            query = query.where(ListeningItemRow.difficulty == difficulty)
        return list(self.session.scalars(query))

    def get_listening_item(self, listening_id: str) -> ListeningItemRow | None:
        return self.session.get(ListeningItemRow, listening_id)

    # --- speaking ---------------------------------------------------------

    def upsert_speaking_prompts(self, prompts: Iterable[SpeakingPrompt]) -> int:
        count = 0
        for prompt in prompts:
            data = prompt.model_dump(mode="python")
            data["cue_points"] = list(prompt.cue_points)
            self.session.merge(SpeakingPromptRow(**data))
            count += 1
        self.session.commit()
        return count

    def list_speaking_prompts(
        self, part: int | None = None, topic: str | None = None
    ) -> list[SpeakingPromptRow]:
        query = select(SpeakingPromptRow).order_by(SpeakingPromptRow.prompt_id)
        if part is not None:
            query = query.where(SpeakingPromptRow.part == part)
        if topic is not None:
            query = query.where(SpeakingPromptRow.topic == topic)
        return list(self.session.scalars(query))

    def get_speaking_prompt(self, prompt_id: str) -> SpeakingPromptRow | None:
        return self.session.get(SpeakingPromptRow, prompt_id)

    def save_speaking_attempt(self, attempt: SpeakingAttemptRow) -> SpeakingAttemptRow:
        self.session.add(attempt)
        self.session.commit()
        return attempt

    def speaking_history(self, learner_id: int) -> list[SpeakingAttemptRow]:
        """The learner's graded recordings, newest first."""
        return list(
            self.session.scalars(
                select(SpeakingAttemptRow)
                .where(SpeakingAttemptRow.learner_id == learner_id)
                .order_by(SpeakingAttemptRow.created_at.desc(), SpeakingAttemptRow.id.desc())
            )
        )

    # --- seeding ----------------------------------------------------------

    def seed_content(self, data_dir: Path) -> dict[str, int]:
        """Load listening items and Writing/Speaking prompts from ``data_dir``'s subfolders.

        Missing folders are skipped; invalid files are skipped (run validate_data to see why).
        """
        counts: dict[str, int] = {}
        if (data_dir / "listening").is_dir():
            counts["listening"] = self.upsert_listening_items(
                load_listening(data_dir / "listening").valid
            )
        if (data_dir / "writing").is_dir():
            counts["writing"] = self.upsert_writing_prompts(
                load_writing_prompts(data_dir / "writing").valid
            )
        if (data_dir / "speaking").is_dir():
            counts["speaking"] = self.upsert_speaking_prompts(
                load_speaking_prompts(data_dir / "speaking").valid
            )
        return counts
