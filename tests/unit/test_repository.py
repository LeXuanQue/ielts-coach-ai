"""Repository behaviour that the API tests do not reach: error_log rows and generated questions."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from ielts_coach.db.models import Base, ErrorLogRow, GeneratedQuestionRow, ListeningItemRow
from ielts_coach.db.repository import Repository, passage_id_of
from ielts_coach.schemas import Passage, Question
from ielts_coach.scoring.rules import score_answer


@pytest.fixture
def repo(tmp_path: Path, passages: dict[str, Passage]) -> Iterator[Repository]:
    engine = create_engine(f"sqlite:///{(tmp_path / 'r.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        repository = Repository(session)
        repository.upsert_passages(passages.values())
        yield repository
    engine.dispose()


def test_passage_id_of() -> None:
    assert passage_id_of("p_001_q03") == "p_001"


def test_wrong_answer_writes_error_log(repo: Repository) -> None:
    learner = repo.create_learner("Linh", 7.0)
    question = repo.find_question("p_001_q02")
    assert question is not None
    result = score_answer(question, "true")

    repo.record_attempt(learner.id, question, "reading", "true", result)

    rows = list(repo.session.scalars(select(ErrorLogRow)))
    assert [(r.error_type, r.skill_tag) for r in rows] == [("not_given_confusion", "inference")]


def test_correct_answer_writes_no_error_log(repo: Repository) -> None:
    learner = repo.create_learner("Linh", 7.0)
    question = repo.find_question("p_001_q01")
    assert question is not None

    repo.record_attempt(learner.id, question, "reading", "TRUE", score_answer(question, "TRUE"))

    assert list(repo.session.scalars(select(ErrorLogRow))) == []


def test_find_question_falls_back_to_generated_questions(repo: Repository) -> None:
    generated = {
        "question_id": "p_001_q50",
        "type": "true_false_notgiven",
        "question_text": "Generated.",
        "correct_answer": "FALSE",
        "explanation": "Because.",
        "skill_tag": "detail",
        "evidence": None,
    }
    repo.session.add(
        GeneratedQuestionRow(
            passage_id="p_001", prompt_version="QUESTION_GEN_V1", questions=[generated]
        )
    )
    repo.session.commit()

    found = repo.find_question("p_001_q50")

    assert found is not None
    assert found.correct_answer == "FALSE"
    assert repo.find_question("p_001_q51") is None


def test_progress_skips_unresolvable_questions(repo: Repository) -> None:
    learner = repo.create_learner("Linh", 7.0)
    question = repo.find_question("p_001_q01")
    assert question is not None
    result = score_answer(question, "TRUE")
    repo.record_attempt(learner.id, question, "reading", "TRUE", result)
    ghost = question.model_copy(update={"question_id": "p_404_q01"})
    repo.record_attempt(learner.id, ghost, "reading", "TRUE", result)

    progress = repo.progress(learner.id)

    assert progress.total_attempts == 2
    assert progress.by_question_type["true_false_notgiven"].attempts == 1


def test_seed_from_missing_directory_is_a_noop(repo: Repository, tmp_path: Path) -> None:
    assert repo.seed_from_directory(tmp_path / "nope") == 0


def generated(question_text: str) -> Question:
    """A question as the model returns it: every batch is numbered from q50."""
    return Question(
        question_id="p_001_q50",
        type="true_false_notgiven",
        question_text=question_text,
        correct_answer="TRUE",
        explanation="Because.",
        skill_tag="detail",
    )


def cached_texts(repo: Repository) -> list[str]:
    return [q.question_text for q in repo.get_cached_questions("p_001", "QUESTION_GEN_V2")]


def test_saved_questions_get_unused_ids_and_are_appended(repo: Repository) -> None:
    repo.save_generated_questions("p_001", "QUESTION_GEN_V1", [generated("old")])

    first = repo.save_generated_questions("p_001", "QUESTION_GEN_V2", [generated("a")])
    second = repo.save_generated_questions(
        "p_001", "QUESTION_GEN_V2", [generated("b"), generated("c")]
    )

    assert [q.question_id for q in first] == ["p_001_q51"]
    assert [q.question_id for q in second] == ["p_001_q52", "p_001_q53"]
    assert cached_texts(repo) == ["a", "b", "c"]


def test_save_keeps_questions_another_session_added_meanwhile(repo: Repository) -> None:
    repo.save_generated_questions("p_001", "QUESTION_GEN_V2", [generated("first")])
    held = repo.session.scalars(select(GeneratedQuestionRow)).one()  # stale after the next write
    assert len(held.questions) == 1
    with Session(repo.session.get_bind()) as other:
        Repository(other).save_generated_questions(
            "p_001", "QUESTION_GEN_V2", [generated("theirs")]
        )

    mine = repo.save_generated_questions("p_001", "QUESTION_GEN_V2", [generated("mine")])

    assert mine[0].question_id == "p_001_q52"
    assert cached_texts(repo) == ["first", "theirs", "mine"]


def test_simultaneous_saves_never_share_an_id(repo: Repository) -> None:
    engine = repo.session.get_bind()
    start = Barrier(8)

    def save(number: int) -> str:
        with Session(engine) as session:
            start.wait()
            [saved] = Repository(session).save_generated_questions(
                "p_001", "QUESTION_GEN_V2", [generated(str(number))]
            )
            return saved.question_id

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(save, range(8)))

    assert sorted(ids) == [f"p_001_q{n}" for n in range(50, 58)]
    assert len(cached_texts(repo)) == 8


def test_find_question_scopes_by_module(repo: Repository) -> None:
    repo.session.add(
        ListeningItemRow(
            listening_id="l_901",
            title="Library",
            topic="education",
            difficulty="band_5_6",
            source="test",
            license="original",
            audio_file="l_901.wav",
            audio_sha256="0" * 64,
            duration_seconds=10.0,
            transcript="Six books.",
            questions=[
                {
                    "question_id": "l_901_q01",
                    "type": "fill_blank",
                    "question_text": "How many?",
                    "correct_answer": "6",
                    "explanation": "Six.",
                    "skill_tag": "detail",
                    "evidence": "Six books.",
                }
            ],
        )
    )
    repo.session.commit()

    assert repo.find_question("p_001_q01", module="reading") is not None
    assert repo.find_question("p_001_q01", module="listening") is None
    assert repo.find_question("l_901_q01", module="listening") is not None
    assert repo.find_question("l_901_q01", module="reading") is None
