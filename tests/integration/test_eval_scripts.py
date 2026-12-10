"""End-to-end CLI tests for the Section 4.4 evaluation scripts (all models faked)."""

import json
from pathlib import Path

import pytest
from pydantic import SecretStr

from ielts_coach.config import Settings
from ielts_coach.generation.openai_compat import OpenAICompatibleLLM
from ielts_coach.generation.rubric import AnthropicRubricLLM
from ielts_coach.scripts import eval_asr, eval_speaking, eval_stability, eval_writing
from tests.fakes import SPOKEN, speaking_reply
from tests.unit.test_asr_eval import ScriptedASR
from tests.unit.test_writing_eval import _band_reply, _make_essay_dict
from tests.unit.test_writing_grader import ESSAY


class QueuedLLM:
    """Fake RubricLLM returning queued replies in order."""

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.calls: int = 0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls += 1
        return self.replies.pop(0)


@pytest.mark.parametrize(
    ("module", "expected_text"),
    [
        (eval_asr, "<name>.txt"),
        (eval_asr, "plainly spoken"),
        (eval_writing, "human_band"),
        (eval_speaking, "human_band"),
        (eval_stability, "--runs"),
    ],
)
def test_cli_help_explains_input_format(
    module: object, expected_text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    main_fn = module.main  # type: ignore[attr-defined]
    with pytest.raises(SystemExit) as exc:
        main_fn(["--help"])

    assert exc.value.code == 0
    assert expected_text in capsys.readouterr().out


# --- eval_asr -----------------------------------------------------------------


def test_eval_asr_cli_runs_end_to_end_with_fake_asr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "sample1.wav").write_bytes(b"RIFF")
    (tmp_path / "sample1.txt").write_text("Welcome to the city library.", encoding="utf-8")
    fake_asr = ScriptedASR({"sample1.wav": "Welcome to city library"})
    monkeypatch.setattr(eval_asr, "load_asr", lambda model_size: fake_asr)

    code = eval_asr.main(["--audio-dir", str(tmp_path), "--asr-model", "tiny.en"])

    assert code == 0
    out = capsys.readouterr().out
    assert "| File | Ref words | Edits | WER |" in out
    assert "`sample1.wav`" in out
    assert "**Overall**" in out


def test_eval_asr_cli_validates_before_loading_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_if_called(model_size: str) -> object:
        raise AssertionError("load_asr should not be called on invalid input")

    monkeypatch.setattr(eval_asr, "load_asr", fail_if_called)

    assert eval_asr.main(["--audio-dir", str(tmp_path / "missing")]) == 2
    assert "error:" in capsys.readouterr().out

    (tmp_path / "orphan.wav").write_bytes(b"RIFF")
    assert eval_asr.main(["--audio-dir", str(tmp_path)]) == 2
    assert "missing reference transcript" in capsys.readouterr().out


# --- eval_writing -------------------------------------------------------------


def test_eval_writing_cli_warns_below_ten_essays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(
        json.dumps([_make_essay_dict(essay_id="e1"), _make_essay_dict(essay_id="e2")]),
        encoding="utf-8",
    )
    llm = QueuedLLM(_band_reply(6.5), _band_reply(6.0))
    monkeypatch.setattr(eval_writing, "build_llm", lambda model=None: (llm, "fake-claude"))

    code = eval_writing.main(["--essays", str(essays_path)])

    assert code == 0
    out = capsys.readouterr().out
    assert "Warning:" in out
    assert "not meaningful" in out
    assert "| Essays | Model | MAE | Mean signed error | Within ±0.5 band |" in out


def test_eval_writing_cli_no_warning_with_ten_essays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(
        json.dumps([_make_essay_dict(essay_id=f"e{i}") for i in range(10)]),
        encoding="utf-8",
    )
    llm = QueuedLLM(*[_band_reply(6.5) for _ in range(10)])
    monkeypatch.setattr(eval_writing, "build_llm", lambda model=None: (llm, "fake-claude"))

    code = eval_writing.main(["--essays", str(essays_path)])

    assert code == 0
    out = capsys.readouterr().out
    assert "Warning:" not in out
    assert "| 10 | `fake-claude` | 0.00 | +0.00 | 100.0% (10/10) |" in out


def test_eval_writing_cli_validates_before_building_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_if_called(model: str | None = None) -> object:
        raise AssertionError("build_llm should not be called on invalid input")

    monkeypatch.setattr(eval_writing, "build_llm", fail_if_called)

    assert eval_writing.main(["--essays", str(tmp_path / "missing.json")]) == 2
    assert "error:" in capsys.readouterr().out


# --- eval_stability -----------------------------------------------------------


def test_eval_stability_cli_from_essays_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(json.dumps([_make_essay_dict(essay_id="e1")]), encoding="utf-8")
    llm = QueuedLLM(_band_reply(6.0), _band_reply(6.5), _band_reply(7.0))
    monkeypatch.setattr(eval_stability, "build_llm", lambda model=None: (llm, "fake-claude"))

    code = eval_stability.main(["--essays", str(essays_path), "--index", "0", "--runs", "3"])

    assert code == 0
    assert llm.calls == 3
    out = capsys.readouterr().out
    assert "| Runs | Model | Min | Max | Mean | Std dev |" in out
    assert "| 3 | `fake-claude` | 6.0 | 7.0 | 6.50 |" in out


def test_eval_stability_cli_from_plain_essay_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essay_file = tmp_path / "essay.txt"
    essay_file.write_text(ESSAY, encoding="utf-8")
    llm = QueuedLLM(_band_reply(6.5), _band_reply(6.5))
    monkeypatch.setattr(eval_stability, "build_llm", lambda model=None: (llm, "fake-claude"))

    code = eval_stability.main(
        [
            "--essay-file",
            str(essay_file),
            "--prompt",
            "Should university education be free?",
            "--runs",
            "2",
        ]
    )

    assert code == 0
    out = capsys.readouterr().out
    assert "| 2 | `fake-claude` | 6.5 | 6.5 | 6.50 | 0.00 |" in out


def test_eval_stability_cli_rejects_bad_arguments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def fail_if_called(model: str | None = None) -> object:
        raise AssertionError("build_llm should not be called on invalid input")

    monkeypatch.setattr(eval_stability, "build_llm", fail_if_called)
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(json.dumps([_make_essay_dict()]), encoding="utf-8")

    assert eval_stability.main(["--essays", str(essays_path), "--runs", "0"]) == 2
    assert eval_stability.main(["--essays", str(essays_path), "--index", "5"]) == 2
    assert eval_stability.main(["--essays", str(essays_path), "--indices", "0,5"]) == 2
    assert eval_stability.main(["--essay-file", str(essays_path), "--prompt", "P", "--all"]) == 2
    assert "error:" in capsys.readouterr().out


def test_eval_stability_cli_multi_essay_all_and_indices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(
        json.dumps(
            [
                _make_essay_dict(essay_id="e1"),
                _make_essay_dict(essay_id="e2"),
                _make_essay_dict(essay_id="e3"),
            ]
        ),
        encoding="utf-8",
    )
    llm_all = QueuedLLM(
        _band_reply(6.0),
        _band_reply(7.0),
        _band_reply(5.5),
        _band_reply(5.5),
        _band_reply(6.5),
        _band_reply(6.5),
    )
    monkeypatch.setattr(eval_stability, "build_llm", lambda model=None: (llm_all, "fake-claude"))

    code_all = eval_stability.main(["--essays", str(essays_path), "--all", "--runs", "2"])
    out_all = capsys.readouterr().out
    assert code_all == 0
    assert llm_all.calls == 6
    assert "| `e1` |" in out_all
    assert "| `e2` |" in out_all
    assert "| `e3` |" in out_all
    assert "| **Overall** |" in out_all

    llm_idx = QueuedLLM(
        _band_reply(6.0),
        _band_reply(6.0),
        _band_reply(7.0),
        _band_reply(7.0),
    )
    monkeypatch.setattr(eval_stability, "build_llm", lambda model=None: (llm_idx, "fake-claude"))

    code_idx = eval_stability.main(
        ["--essays", str(essays_path), "--indices", "0,2", "--runs", "2"]
    )
    out_idx = capsys.readouterr().out
    assert code_idx == 0
    assert llm_idx.calls == 4
    assert "| `e1` |" in out_idx
    assert "| `e2` |" not in out_idx
    assert "| `e3` |" in out_idx
    assert "| **Overall** |" in out_idx


# --- build_llm factory wiring -------------------------------------------------


def test_build_llm_uses_llm_factory_for_openai_and_anthropic(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    openai_settings = Settings(
        _env_file=None,
        llm_provider="openai",
        llm_base_url="https://llm.example.test/v1",
        llm_api_key=SecretStr("k-test"),
        llm_model="gpt-test",
    )
    monkeypatch.setattr(eval_writing, "get_settings", lambda: openai_settings)

    llm, model_name = eval_writing.build_llm()
    assert isinstance(llm, OpenAICompatibleLLM)
    assert model_name == "gpt-test"

    llm_override, override_name = eval_stability.build_llm("custom-model")
    assert isinstance(llm_override, OpenAICompatibleLLM)
    assert override_name == "custom-model"

    anthropic_settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        anthropic_api_key=SecretStr("sk-ant-test"),
        llm_model="claude-sonnet-5",
    )
    monkeypatch.setattr(eval_writing, "get_settings", lambda: anthropic_settings)

    ant_llm, ant_model = eval_writing.build_llm()
    assert isinstance(ant_llm, AnthropicRubricLLM)
    assert ant_model == "claude-sonnet-5"


def test_build_llm_raises_provider_specific_message_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        eval_writing,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="openai", llm_base_url=None),
    )
    with pytest.raises(RuntimeError, match="LLM_BASE_URL"):
        eval_writing.build_llm()

    with pytest.raises(RuntimeError, match="LLM_BASE_URL"):
        eval_stability.build_llm()

    monkeypatch.setattr(
        eval_writing,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="anthropic", anthropic_api_key=None),
    )
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        eval_writing.build_llm()


# --- --details audit & eval_speaking CLI -------------------------------------


def test_eval_writing_cli_details_prints_audit_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    essays_path = tmp_path / "essays.json"
    essays_path.write_text(json.dumps([_make_essay_dict(essay_id="e1")]), encoding="utf-8")
    llm = QueuedLLM(_band_reply(6.5))
    monkeypatch.setattr(eval_writing, "build_llm", lambda model=None: (llm, "fake-claude"))

    code = eval_writing.main(["--essays", str(essays_path), "--details"])

    assert code == 0
    out = capsys.readouterr().out
    assert "| Essays | Model | MAE | Mean signed error | Within ±0.5 band |" in out
    assert "| Item | Human | Predicted | Error | Within ±0.5 | Criteria | Retries |" in out
    assert "| Band group | Count | MAE | Mean signed error | Within ±0.5 |" in out


def test_eval_speaking_cli_accuracy_audit_and_stability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    samples_path = tmp_path / "speaking.json"
    samples_path.write_text(
        json.dumps(
            [
                {
                    "sample_id": "s1",
                    "part": 1,
                    "prompt_text": "Tell me about food.",
                    "transcript": SPOKEN,
                    "human_band": 6.0,
                },
                {
                    "sample_id": "s2",
                    "part": 2,
                    "prompt_text": "Describe a city.",
                    "transcript": SPOKEN,
                    "human_band": 6.5,
                },
            ]
        ),
        encoding="utf-8",
    )

    llm_acc = QueuedLLM(speaking_reply(), speaking_reply())
    monkeypatch.setattr(eval_speaking, "build_llm", lambda model=None: (llm_acc, "fake-claude"))

    code_acc = eval_speaking.main(["--samples", str(samples_path), "--details"])
    out_acc = capsys.readouterr().out
    assert code_acc == 0
    assert "| Samples | Model | MAE | Mean signed error | Within ±0.5 band |" in out_acc
    assert "| `s1` |" in out_acc
    assert "| `s2` |" in out_acc
    assert "| Band group |" in out_acc

    llm_stab = QueuedLLM(speaking_reply(), speaking_reply(), speaking_reply(), speaking_reply())
    monkeypatch.setattr(eval_speaking, "build_llm", lambda model=None: (llm_stab, "fake-claude"))

    code_stab = eval_speaking.main(
        ["--samples", str(samples_path), "--stability", "--all", "--runs", "2"]
    )
    out_stab = capsys.readouterr().out
    assert code_stab == 0
    assert llm_stab.calls == 4
    assert "| `s1` |" in out_stab
    assert "| `s2` |" in out_stab
    assert "| **Overall** |" in out_stab
