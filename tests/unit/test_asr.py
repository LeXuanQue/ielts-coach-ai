"""WhisperASR with a stand-in ``faster_whisper`` module: no model is downloaded."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from ielts_coach.speaking.asr import ASRUnavailableError, WhisperASR


def test_a_model_that_cannot_be_loaded_is_unavailable_not_a_crash(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def broken_model(*_: object, **__: object) -> None:
        raise RuntimeError("download failed: secret path detail")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=broken_model))

    with pytest.raises(ASRUnavailableError) as raised:
        WhisperASR("base.en").transcribe(Path("recording.webm"))

    assert "could not be loaded" in str(raised.value)
    assert "secret path detail" not in str(raised.value)
    assert "secret path detail" in caplog.text
