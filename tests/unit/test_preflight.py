"""Unit tests for the demo preflight script (all external checks faked)."""

from pathlib import Path

import pytest
from pydantic import SecretStr

from ielts_coach.config import Settings
from ielts_coach.scripts import preflight
from ielts_coach.scripts.preflight import (
    CheckResult,
    DataValidation,
    Probes,
    exit_code,
    format_report,
    run_preflight,
    whisper_repo_id,
)

SECRET_KEY = "sk-ant-super-secret-value-12345"


def _settings(tmp_path: Path, **overrides: object) -> Settings:
    base: dict[str, object] = {
        "_env_file": None,
        "anthropic_api_key": SecretStr(SECRET_KEY),
        "llm_model": "claude-sonnet-5",
        "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
        "chroma_dir": tmp_path / "chroma",
        "passages_dir": tmp_path / "passages",
        "asr_model": "base.en",
    }
    return Settings(**{**base, **overrides})  # type: ignore[arg-type]


def _ok_probes(
    *,
    passage_ids: tuple[str, ...] = ("p_001", "p_002"),
    vocab_ids: tuple[str, ...] = ("v_001", "v_002"),
    audio_files: tuple[str, ...] = ("l_001.wav",),
    data_ok: bool = True,
    data_summary: str = "all valid",
    chroma_ids: set[str] | None = None,
    missing_chroma: bool = False,
    vocab_chroma_ids: set[str] | None = None,
    missing_vocab_chroma: bool = False,
    missing_audio: list[str] | None = None,
    embedding_cached: bool = True,
    whisper_installed: bool = True,
    whisper_cached: bool = True,
    api_status: tuple[bool, str] = (True, "200 ok"),
) -> Probes:
    def fake_validate(_passages_dir: Path, _vocab_dir: Path) -> DataValidation:
        return DataValidation(
            ok=data_ok,
            passage_ids=passage_ids,
            vocab_ids=vocab_ids,
            listening_audio_files=audio_files,
            summary=data_summary,
        )

    def fake_chroma(_chroma_dir: Path) -> set[str] | None:
        if missing_chroma:
            return None
        return set(passage_ids) if chroma_ids is None else chroma_ids

    def fake_vocab_chroma(_chroma_dir: Path) -> set[str] | None:
        if missing_vocab_chroma:
            return None
        return set(vocab_ids) if vocab_chroma_ids is None else vocab_chroma_ids

    def fake_missing_audio(_audio_dir: Path, _files: object) -> list[str]:
        return [] if missing_audio is None else missing_audio

    def fake_hf_cached(repo_id: str, _filename: str) -> bool:
        if "faster-whisper" in repo_id or "faster-distil-whisper" in repo_id:
            return whisper_cached
        return embedding_cached

    return Probes(
        validate_data=fake_validate,
        chroma_passage_ids=fake_chroma,
        chroma_vocab_ids=fake_vocab_chroma,
        missing_audio_files=fake_missing_audio,
        is_hf_model_cached=fake_hf_cached,
        is_faster_whisper_installed=lambda: whisper_installed,
        check_api=lambda _url: api_status,
    )


def _by_name(results: list[CheckResult]) -> dict[str, CheckResult]:
    return {r.name: r for r in results}


def test_all_checks_pass_and_never_leak_api_key(tmp_path: Path) -> None:
    results = run_preflight(_settings(tmp_path), probes=_ok_probes())
    report = format_report(results)

    assert exit_code(results) == 0
    assert all(r.status == "PASS" for r in results)
    assert len(results) == 8
    assert "key set, not tested" in report
    assert SECRET_KEY not in report
    assert "sk-ant" not in report


def test_data_validation_failure(tmp_path: Path) -> None:
    probes = _ok_probes(data_ok=False, data_summary="passages: 1 error")
    results = run_preflight(_settings(tmp_path), probes=probes)
    checks = _by_name(results)

    assert exit_code(results) == 1
    assert checks["data"].status == "FAIL"
    assert checks["data"].fix is not None
    assert "validate_data" in checks["data"].fix


def test_chroma_missing_and_incomplete_passages(tmp_path: Path) -> None:
    missing = _by_name(run_preflight(_settings(tmp_path), probes=_ok_probes(missing_chroma=True)))
    assert missing["chroma"].status == "FAIL"
    assert missing["chroma"].fix is not None
    assert "ingest" in missing["chroma"].fix

    partial = _by_name(
        run_preflight(
            _settings(tmp_path),
            probes=_ok_probes(passage_ids=("p_001", "p_002"), chroma_ids={"p_001"}),
        )
    )
    assert partial["chroma"].status == "FAIL"
    assert "p_002" in partial["chroma"].detail
    assert partial["chroma"].fix is not None
    assert "ingest" in partial["chroma"].fix


def test_missing_or_blank_api_key_and_empty_llm_model(tmp_path: Path) -> None:
    no_key = _by_name(
        run_preflight(_settings(tmp_path, anthropic_api_key=None), probes=_ok_probes())
    )
    assert no_key["llm"].status == "FAIL"
    assert "missing" in no_key["llm"].detail
    assert no_key["llm"].fix is not None
    assert ".env" in no_key["llm"].fix

    blank_key = _by_name(
        run_preflight(_settings(tmp_path, anthropic_api_key=SecretStr("   ")), probes=_ok_probes())
    )
    assert blank_key["llm"].status == "FAIL"
    assert "missing" in blank_key["llm"].detail

    bad_model = _by_name(run_preflight(_settings(tmp_path, llm_model="  "), probes=_ok_probes()))
    assert bad_model["llm"].status == "FAIL"
    assert "LLM_MODEL" in bad_model["llm"].detail
    assert SECRET_KEY not in format_report(list(bad_model.values()))


def test_embedding_model_not_cached(tmp_path: Path) -> None:
    results = run_preflight(_settings(tmp_path), probes=_ok_probes(embedding_cached=False))
    checks = _by_name(results)

    assert exit_code(results) == 1
    assert checks["embedding"].status == "FAIL"
    assert checks["embedding"].fix is not None
    assert "ingest" in checks["embedding"].fix


def test_asr_package_missing_and_model_not_cached(tmp_path: Path) -> None:
    no_pkg = _by_name(
        run_preflight(_settings(tmp_path), probes=_ok_probes(whisper_installed=False))
    )
    assert no_pkg["asr"].status == "FAIL"
    assert no_pkg["asr"].fix is not None
    assert "uv sync --extra speaking" in no_pkg["asr"].fix

    no_model = _by_name(run_preflight(_settings(tmp_path), probes=_ok_probes(whisper_cached=False)))
    assert no_model["asr"].status == "FAIL"
    assert no_model["asr"].fix is not None
    assert "get_whisper('base.en')._get_model()" in no_model["asr"].fix


def test_api_not_running_is_warn_not_fail(tmp_path: Path) -> None:
    results = run_preflight(
        _settings(tmp_path), probes=_ok_probes(api_status=(False, "connection refused"))
    )
    checks = _by_name(results)

    assert exit_code(results) == 0
    assert checks["api"].status == "WARN"
    assert checks["api"].fix is not None
    assert "uvicorn" in checks["api"].fix


def test_main_prints_one_line_per_check_and_exits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(preflight, "get_settings", lambda: _settings(tmp_path))

    ok_code = preflight.main([], probes=_ok_probes())
    ok_out = capsys.readouterr().out
    assert ok_code == 0
    assert len(ok_out.strip().splitlines()) == 8
    assert SECRET_KEY not in ok_out

    fail_code = preflight.main([], probes=_ok_probes(whisper_cached=False))
    fail_out = capsys.readouterr().out
    assert fail_code == 1
    assert "[FAIL] asr:" in fail_out

    with pytest.raises(SystemExit) as exc:
        preflight.main(["--help"])
    assert exc.value.code == 0
    assert "preflight" in capsys.readouterr().out.lower()


def test_vocab_collection_missing_and_partial(tmp_path: Path) -> None:
    missing = _by_name(
        run_preflight(_settings(tmp_path), probes=_ok_probes(missing_vocab_chroma=True))
    )
    assert missing["vocab"].status == "FAIL"
    assert missing["vocab"].fix is not None
    assert "ingest_vocab" in missing["vocab"].fix

    partial = _by_name(
        run_preflight(
            _settings(tmp_path),
            probes=_ok_probes(vocab_ids=("v_001", "v_002"), vocab_chroma_ids={"v_001"}),
        )
    )
    assert partial["vocab"].status == "FAIL"
    assert "v_002" in partial["vocab"].detail
    assert partial["vocab"].fix is not None
    assert "ingest_vocab" in partial["vocab"].fix


def test_listening_audio_missing_fails_with_filename_and_fix(tmp_path: Path) -> None:
    missing = _by_name(
        run_preflight(_settings(tmp_path), probes=_ok_probes(missing_audio=["l_002.wav"]))
    )
    assert missing["listening_audio"].status == "FAIL"
    assert "l_002.wav" in missing["listening_audio"].detail
    assert missing["listening_audio"].fix is not None
    assert "make_listening_audio.ps1" in missing["listening_audio"].fix


@pytest.mark.parametrize(
    ("model_size", "expected_repo"),
    [
        ("base.en", "Systran/faster-whisper-base.en"),
        ("distil-large-v3", "Systran/faster-distil-whisper-large-v3"),
        ("org/custom-whisper", "org/custom-whisper"),
    ],
)
def test_whisper_repo_id_handles_distil_models(model_size: str, expected_repo: str) -> None:
    assert whisper_repo_id(model_size) == expected_repo


def test_openai_provider_configured_prints_host_only_and_hides_secrets(tmp_path: Path) -> None:
    full_url = "https://user:urlpass@api.example.test:8443/v1/private-path?token=leaked"
    secret = "sk-openai-super-secret-98765"
    settings = _settings(
        tmp_path,
        anthropic_api_key=None,
        llm_provider="openai",
        llm_base_url=full_url,
        llm_api_key=SecretStr(secret),
        llm_model="deepseek-chat",
    )

    results = run_preflight(settings, probes=_ok_probes())
    checks = _by_name(results)
    report = format_report(results)

    assert exit_code(results) == 0
    assert checks["llm"].status == "PASS"
    assert "provider openai" in checks["llm"].detail
    assert "model deepseek-chat" in checks["llm"].detail
    assert "base url set" in checks["llm"].detail
    assert "api.example.test" in checks["llm"].detail
    assert "key set" in checks["llm"].detail
    assert "not tested" in checks["llm"].detail
    assert secret not in report
    assert "urlpass" not in report
    assert "/v1/private-path" not in report
    assert "token=leaked" not in report
    assert full_url not in report


def test_openai_provider_without_key_passes_for_local_server(tmp_path: Path) -> None:
    settings = _settings(
        tmp_path,
        anthropic_api_key=None,
        llm_provider="openai",
        llm_base_url="http://localhost:11434/v1",
        llm_api_key=None,
        llm_model="llama3.1",
    )

    checks = _by_name(run_preflight(settings, probes=_ok_probes()))
    assert checks["llm"].status == "PASS"
    assert "provider openai" in checks["llm"].detail
    assert "model llama3.1" in checks["llm"].detail
    assert "localhost" in checks["llm"].detail
    assert "key not set" in checks["llm"].detail
    assert "not tested" in checks["llm"].detail


def test_openai_provider_missing_base_url_and_empty_model(tmp_path: Path) -> None:
    no_url = _by_name(
        run_preflight(
            _settings(
                tmp_path,
                anthropic_api_key=None,
                llm_provider="openai",
                llm_base_url="   ",
                llm_model="gpt-4o-mini",
            ),
            probes=_ok_probes(),
        )
    )
    assert no_url["llm"].status == "FAIL"
    assert "LLM_BASE_URL is missing" in no_url["llm"].detail
    assert no_url["llm"].fix is not None
    assert "LLM_BASE_URL" in no_url["llm"].fix

    empty_model = _by_name(
        run_preflight(
            _settings(
                tmp_path,
                anthropic_api_key=None,
                llm_provider="openai",
                llm_base_url="https://api.example.test/v1",
                llm_model="  ",
            ),
            probes=_ok_probes(),
        )
    )
    assert empty_model["llm"].status == "FAIL"
    assert "LLM_MODEL" in empty_model["llm"].detail
