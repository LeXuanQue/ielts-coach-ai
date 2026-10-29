"""Repository behaviour that the API tests do not reach: error_log rows and generated questions."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from ielts_coach.db.models import Base, ErrorLogRow, GeneratedQuestionRow
from ielts_coach.db.repository import Repository, passage_id_of
from ielts_coach.schemas import Passage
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
