"""Tests for directory-level validation of raw passage / vocab JSON files."""

import json
from pathlib import Path
from typing import Any

import pytest

from ielts_coach.scripts.validate_data import main as validate_data_main
from ielts_coach.validation import load_passages, load_vocab

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = REPO_ROOT / "tests" / "fixtures"
FIXTURE_PASSAGE = FIXTURES / "passages" / "p_001.json"


def write_json(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def fixture_passage() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(FIXTURE_PASSAGE.read_text(encoding="utf-8"))
    return data


# --- Shipped data ----------------------------------------------------------


def test_fixture_passages_are_all_valid() -> None:
    report = load_passages(FIXTURES / "passages")

    assert report.errors == ()
    assert len(report.valid) == 3
    assert {p.topic for p in report.valid} == {"environment", "technology", "health"}
    assert {p.difficulty for p in report.valid} == {"band_5_6", "band_6_7", "band_7_8"}


def test_fixture_passages_cover_every_question_type() -> None:
    report = load_passages(FIXTURES / "passages")

    types = {q.type for p in report.valid for q in p.questions}
    assert types == {"true_false_notgiven", "matching_heading", "fill_blank"}


def test_fixture_vocab_has_ten_valid_entries() -> None:
    report = load_vocab(FIXTURES / "vocab")

    assert report.errors == ()
    assert len(report.valid) == 10


@pytest.mark.parametrize("kind", ["passages", "vocab"])
def test_seed_data_in_data_raw_is_valid(kind: str) -> None:
    loader = load_passages if kind == "passages" else load_vocab

    report = loader(REPO_ROOT / "data" / "raw" / kind)

    assert report.errors == ()
    assert len(report.valid) > 0


# --- Error reporting -------------------------------------------------------


def test_broken_json_reports_file_and_position(tmp_path: Path) -> None:
    (tmp_path / "broken.json").write_text('{"passage_id": "p_1",', encoding="utf-8")

    report = load_passages(tmp_path)

    assert report.valid == ()
    [error] = report.errors
    assert error.file == "broken.json"
    assert error.field == "<json>"
    assert "line 1" in error.message


def test_accepts_utf8_file_with_bom(tmp_path: Path) -> None:
    # Windows PowerShell 5.1 and some editors save UTF-8 with a BOM; it must still load.
    (tmp_path / "bom.json").write_text(json.dumps(fixture_passage()), encoding="utf-8-sig")

    report = load_passages(tmp_path)

    assert report.errors == ()
    assert len(report.valid) == 1


def test_invalid_field_reports_file_and_dotted_field_path(tmp_path: Path) -> None:
    data = fixture_passage()
    data["questions"][0]["type"] = "essay"
    write_json(tmp_path / "bad.json", data)

    report = load_passages(tmp_path)

    assert [(e.file, e.field) for e in report.errors] == [("bad.json", "questions.0.type")]


def test_continues_with_valid_files_after_an_invalid_one(tmp_path: Path) -> None:
    good = fixture_passage()
    bad = {**fixture_passage(), "difficulty": "band_9"}
    write_json(tmp_path / "a_bad.json", bad)
    write_json(tmp_path / "b_good.json", good)

    report = load_passages(tmp_path)

    assert [p.passage_id for p in report.valid] == ["p_001"]
    assert [e.file for e in report.errors] == ["a_bad.json"]
    assert report.files_checked == 2


def test_duplicate_id_across_files_is_an_error(tmp_path: Path) -> None:
    write_json(tmp_path / "one.json", fixture_passage())
    write_json(tmp_path / "two.json", fixture_passage())

    report = load_passages(tmp_path)

    assert len(report.valid) == 1
    [error] = report.errors
    assert error.file == "two.json"
    assert "duplicate id 'p_001'" in error.message
    assert "one.json" in error.message


def test_list_file_errors_are_prefixed_with_item_index(tmp_path: Path) -> None:
    entries = json.loads((FIXTURES / "vocab" / "core_vocab.json").read_text(encoding="utf-8"))
    broken = [entries[0], {**entries[1], "band_level": "band_9"}]
    write_json(tmp_path / "vocab.json", broken)

    report = load_vocab(tmp_path)

    assert len(report.valid) == 1
    assert [e.field for e in report.errors] == ["[1].band_level"]


def test_non_object_top_level_is_reported(tmp_path: Path) -> None:
    write_json(tmp_path / "weird.json", "just a string")

    report = load_passages(tmp_path)

    [error] = report.errors
    assert error.field == "<root>"


def test_empty_directory_gives_empty_report(tmp_path: Path) -> None:
    report = load_passages(tmp_path)

    assert report.valid == ()
    assert report.errors == ()
    assert report.is_ok


def test_missing_directory_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_passages(tmp_path / "nope")


def test_format_lists_summary_and_each_error(tmp_path: Path) -> None:
    write_json(tmp_path / "good.json", fixture_passage())
    write_json(tmp_path / "bad.json", {**fixture_passage(), "topic": "x"})

    text = load_passages(tmp_path).format()

    assert "2 file(s) checked" in text
    assert "1 valid item(s)" in text
    assert "1 file(s) with errors" in text
    assert "bad.json -> topic:" in text


# --- CLI -------------------------------------------------------------------


def test_cli_exit_code_zero_for_valid_data(capsys: pytest.CaptureFixture[str]) -> None:
    code = validate_data_main(
        ["--passages-dir", str(FIXTURES / "passages"), "--vocab-dir", str(FIXTURES / "vocab")]
    )

    assert code == 0
    assert "[passages]" in capsys.readouterr().out


def test_cli_exit_code_one_when_any_file_invalid(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "broken.json").write_text("{", encoding="utf-8")

    code = validate_data_main(
        ["--passages-dir", str(tmp_path), "--vocab-dir", str(FIXTURES / "vocab")]
    )

    assert code == 1
    assert "broken.json" in capsys.readouterr().out


@pytest.mark.parametrize("folder", [REPO_ROOT / "data" / "raw" / "passages", FIXTURES / "passages"])
def test_original_passages_make_no_cc_by_claim(folder: Path) -> None:
    report = load_passages(folder)

    assert report.is_ok
    for passage in report.valid:
        if passage.license == "original":
            assert "cc by" not in passage.source.lower()
            assert "cc by" not in (passage.attribution or "").lower()
    reading_ui = (REPO_ROOT / "ui" / "views" / "reading.py").read_text(encoding="utf-8")
    assert "cc by" not in reading_ui.lower()
