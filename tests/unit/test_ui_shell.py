"""The app shell: theme, navigation and the shared page helpers."""

import tomllib
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[2]


def test_theme_is_set_in_streamlit_config() -> None:
    config = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8"))

    theme = config["theme"]
    assert theme["base"] == "light"
    assert theme["primaryColor"].startswith("#")


def _header_page() -> None:
    from views import ui

    ui.page_header("Reading", "Read a passage and answer.", icon="menu_book")


def _score_page() -> None:
    from views import ui

    ui.score_summary(3, 4)


@pytest.fixture
def ui_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "ui"))


@pytest.mark.usefixtures("ui_path")
def test_page_header_shows_title_and_subtitle() -> None:
    at = AppTest.from_function(_header_page, default_timeout=30).run()

    assert not at.exception
    assert at.title[0].value.endswith("Reading")
    assert any("Read a passage" in c.value for c in at.caption)


@pytest.mark.usefixtures("ui_path")
def test_score_summary_shows_score_and_percentage() -> None:
    at = AppTest.from_function(_score_page, default_timeout=30).run()

    assert not at.exception
    assert at.subheader[0].value == "Score: 3 / 4"
    assert any("75%" in m.value for m in at.markdown)


@pytest.mark.usefixtures("ui_path")
def test_app_shell_renders_without_a_learner() -> None:
    at = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30)
    at.run()

    assert not at.exception
    assert any(t.label == "Name" for t in at.sidebar.text_input)


@pytest.mark.usefixtures("ui_path")
def test_sidebar_shows_learner_id_without_dangling_colon_when_name_unknown() -> None:
    at = AppTest.from_file(str(ROOT / "ui" / "app.py"), default_timeout=30)
    at.session_state["learner_id"] = 9
    at.session_state["learner_name"] = ""
    at.run()

    assert not at.exception
    assert [s.value for s in at.sidebar.success] == ["Learner #9"]
