"""The Writing page, driven headlessly with a fake backend."""

from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]

PROMPT = {
    "prompt_id": "w_901",
    "task": "task_2",
    "topic": "technology",
    "prompt_text": "Some people think technology makes life more complicated.",
    "min_words": 250,
    "time_limit_minutes": 40,
}

FEEDBACK = {
    "submission_id": 1,
    "word_count": 40,
    "under_length": True,
    "criteria": {
        "task_response": {"band": 6.5, "comment": "Clear.", "quotes": []},
        "coherence_cohesion": {"band": 6.0, "comment": "Clear.", "quotes": []},
        "lexical_resource": {"band": 6.5, "comment": "Clear.", "quotes": []},
        "grammatical_range_accuracy": {"band": 6.0, "comment": "Clear.", "quotes": []},
    },
    "overall_band": 6.5,
    "strengths": ["Clear position"],
    "improvements": ["Write at least 250 words"],
    "is_estimate": True,
    "rubric_version": "WRITING_RUBRIC_V1",
    "model": "fake-claude",
}


def _writing_page() -> None:
    import streamlit as st
    from views import writing

    st.session_state.setdefault("learner_id", 1)
    writing.render()


@pytest.fixture
def writing_page(monkeypatch: pytest.MonkeyPatch) -> tuple[AppTest, list[dict[str, Any]]]:
    monkeypatch.syspath_prepend(str(ROOT / "ui"))
    import api

    posted: list[dict[str, Any]] = []

    def fake_get(path: str, **_params: Any) -> Any:
        if path == "/writing/prompts":
            return [PROMPT]
        return []

    def fake_post(path: str, json: dict[str, Any] | None = None, **_kwargs: Any) -> Any:
        assert path == "/writing/submit" and json is not None
        posted.append(json)
        return FEEDBACK

    monkeypatch.setattr(api, "get", fake_get)
    monkeypatch.setattr(api, "post", fake_post)
    at = AppTest.from_function(_writing_page, default_timeout=30).run()
    return at, posted


def test_paste_and_submit_without_intermediate_rerun_succeeds(
    writing_page: tuple[AppTest, list[dict[str, Any]]],
) -> None:
    at, posted = writing_page

    # Simulate pasting into the text area and clicking Submit straight away (no blur/Ctrl+Enter).
    at.text_area(key="essay_w_901").input("word " * 40)
    next(b for b in at.button if b.label == "Submit for feedback").click()
    at.run()

    assert not at.exception
    assert len(posted) == 1
    assert posted[0]["prompt_id"] == "w_901"
    assert next(m for m in at.metric if m.label == "Estimated Writing band").value == "6.5"


def test_short_essay_shows_warning_without_calling_api(
    writing_page: tuple[AppTest, list[dict[str, Any]]],
) -> None:
    at, posted = writing_page

    at.text_area(key="essay_w_901").input("Too short.")
    next(b for b in at.button if b.label == "Submit for feedback").click()
    at.run()

    assert not at.exception
    assert posted == []
    assert any("30" in w.value for w in at.warning)


def test_overlong_essay_shows_warning_without_calling_api(
    writing_page: tuple[AppTest, list[dict[str, Any]]],
) -> None:
    at, posted = writing_page

    at.text_area(key="essay_w_901").input("word " * 1001)
    next(b for b in at.button if b.label == "Submit for feedback").click()
    at.run()

    assert not at.exception
    assert posted == []
    assert any("1000" in w.value for w in at.warning)
