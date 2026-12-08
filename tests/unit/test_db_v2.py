"""SPEC v2 tables (docs/SPEC.md §6.8): licence columns, Listening/Writing/Speaking tables."""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from ielts_coach.db.models import (
    Base,
    ListeningItemRow,
    PassageRow,
    SpeakingAttemptRow,
    SpeakingPromptRow,
    WritingPromptRow,
    WritingSubmissionRow,
)
from ielts_coach.db.repository import Repository
from ielts_coach.schemas import Passage
from tests.unit.test_schemas_v2 import listening, mc_question, passage


@pytest.fixture
def repo(tmp_path: Path) -> Iterator[Repository]:
    engine = create_engine(f"sqlite:///{(tmp_path / 'v2.db').as_posix()}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield Repository(session)
    engine.dispose()


def test_create_all_makes_every_v2_table(repo: Repository) -> None:
    tables = set(inspect(repo.session.get_bind()).get_table_names())

    assert {
        "listening_items",
        "writing_prompts",
        "writing_submissions",
        "speaking_prompts",
        "speaking_attempts",
    } <= tables


def test_passage_licence_fields_are_stored(repo: Repository) -> None:
    repo.upsert_passages([Passage.model_validate(passage())])

    row = repo.session.get(PassageRow, "p_100")
    assert row is not None
    assert (row.license, row.source_url, row.retrieved_at, row.attribution) == (
        "CC-BY-SA-4.0",
        "https://en.wikipedia.org/wiki/Bee",
        date(2026, 11, 20),
        "Wikipedia contributors",
    )


def test_find_question_searches_listening_items(repo: Repository) -> None:
    item = listening()
    repo.session.add(
        ListeningItemRow(
            **{k: v for k, v in item.items() if k != "questions"},
            questions=[mc_question()],
        )
    )
    repo.session.commit()

    question = repo.find_question("l_001_q01")

    assert question is not None
    assert question.type == "multiple_choice"
    assert repo.find_question("l_001_q99") is None


def test_writing_and_speaking_rows_round_trip(repo: Repository) -> None:
    learner = repo.create_learner("Linh", 7.0)
    repo.session.add_all(
        [
            WritingPromptRow(
                prompt_id="w_001",
                task="task_2",
                topic="education",
                prompt_text="Discuss.",
                min_words=250,
                time_limit_minutes=40,
                source="team",
                license="original",
            ),
            SpeakingPromptRow(
                prompt_id="s_001",
                part=1,
                topic="hometown",
                prompt_text="Where are you from?",
                cue_points=[],
                prep_seconds=0,
                max_speak_seconds=45,
                source="team",
                license="original",
            ),
        ]
    )
    repo.session.flush()
    repo.session.add_all(
        [
            WritingSubmissionRow(
                learner_id=learner.id,
                prompt_id="w_001",
                essay_text="An essay.",
                word_count=2,
                rubric_version="WRITING_RUBRIC_V1",
                model="fake",
                criteria={"task_response": {"band": 6.0}},
                overall_band=6.0,
                strengths=["a"],
                improvements=["b"],
            ),
            SpeakingAttemptRow(
                learner_id=learner.id,
                prompt_id="s_001",
                transcript="I am from Hanoi.",
                metrics={"word_count": 4},
                criteria={"fluency_coherence": {"band": 5.5}},
                overall_band=5.5,
                asr_model="small.en",
                rubric_version="SPEAKING_RUBRIC_V1",
            ),
        ]
    )
    repo.session.commit()

    submission = repo.session.query(WritingSubmissionRow).one()
    attempt = repo.session.query(SpeakingAttemptRow).one()
    assert submission.criteria["task_response"]["band"] == 6.0
    assert submission.created_at is not None
    assert attempt.metrics == {"word_count": 4}
