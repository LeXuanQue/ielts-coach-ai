"""The Reading page, driven headlessly with a fake backend, and the UI server settings."""

import tomllib
from pathlib import Path
from typing import Any

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]


def _passage(passage_id: str, title: str, topic: str) -> dict[str, Any]:
    return {
        "passage_id": passage_id,
        "title": title,
        "topic": topic,
        "difficulty": "band_6_7",
        "question_count": 0,
        "text": "First paragraph.\n\nSecond paragraph.\n\nThird paragraph.",
        "questions": [],
        "source": "test",
        "license": "original",
    }


PASSAGES = {
    p["passage_id"]: p
    for p in [
        _passage("p_001", "Green Roofs", "environment"),
        _passage("p_007", "The Silk Road", "history"),
    ]
}


def _hit(passage_id: str, chunk_index: int, score: float) -> dict[str, Any]:
    passage = PASSAGES[passage_id]
    return {
        "passage_id": passage_id,
        "chunk_index": chunk_index,
        "title": passage["title"],
        "topic": passage["topic"],
        "difficulty": passage["difficulty"],
        "score": score,
        "text": f"chunk {chunk_index} of {passage_id}",
    }


# Best first, as the API returns them: one passage fills the first five places.
HITS = [_hit("p_007", i, 0.9 - i / 100) for i in range(5)] + [_hit("p_001", 0, 0.4)]


def _reading_page() -> None:
    from views import reading

    reading.render()


@pytest.fixture
def page(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.syspath_prepend(str(ROOT / "ui"))
    import api

    def fake_get(path: str, **params: Any) -> Any:
        if path == "/passages":
            topic = params.get("topic")
            return [p for p in PASSAGES.values() if topic in (None, "Any", p["topic"])]
        return PASSAGES[path.rsplit("/", 1)[1]]

    def fake_post(path: str, json: dict[str, Any] | None = None, **_: Any) -> Any:
        assert path == "/passages/search" and json is not None
        return HITS[: json["k"]]

    monkeypatch.setattr(api, "get", fake_get)
    monkeypatch.setattr(api, "post", fake_post)
    return AppTest.from_function(_reading_page, default_timeout=30).run()


def _search(page: AppTest, query: str = "silk") -> None:
    page.text_input(key="r_query").input(query)
    next(b for b in page.button if b.label == "Search").click()
    page.run()


def _open_buttons(page: AppTest) -> list[str]:
    return [b.label for b in page.button if b.label.startswith("Open ")]


def test_open_button_shows_the_passage_that_was_found(page: AppTest) -> None:
    _search(page)

    next(b for b in page.button if b.label == "Open p_007").click()
    page.run()

    assert not page.exception
    assert page.header[0].value == "The Silk Road"


def test_open_button_works_when_a_filter_hides_the_passage(page: AppTest) -> None:
    next(s for s in page.selectbox if s.label == "Topic").select("environment")
    page.run()
    _search(page)

    next(b for b in page.button if b.label == "Open p_007").click()
    page.run()

    assert page.header[0].value == "The Silk Road"


def test_search_lists_each_passage_once(page: AppTest) -> None:
    _search(page)

    assert _open_buttons(page) == ["Open p_007", "Open p_001"]


def test_paragraphs_are_lettered_so_heading_questions_can_name_them(page: AppTest) -> None:
    shown = [m.value for m in page.markdown]

    assert "**A**  First paragraph." in shown
    assert "**C**  Third paragraph." in shown


def test_ui_server_listens_on_this_machine_only() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))

    assert config["server"]["address"] == "127.0.0.1"
