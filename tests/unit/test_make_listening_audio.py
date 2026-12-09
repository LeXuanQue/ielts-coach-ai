"""Tests for src/ielts_coach/scripts/make_listening_audio.ps1."""

import json
import subprocess
import sys
import wave
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "src" / "ielts_coach" / "scripts" / "make_listening_audio.ps1"


def _run_ps(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _usable_voice() -> str | None:
    proc = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "foreach ($v in $s.GetInstalledVoices()) { "
            "try { $s.SelectVoice($v.VoiceInfo.Name); "
            "Write-Output $v.VoiceInfo.Name; break } catch {} "
            "}; $s.Dispose()",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip() or None


def _write_listening_json(folder: Path, filename: str, payload: dict[str, object]) -> Path:
    path = folder / filename
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_script_exists_with_comment_help_and_licence_note() -> None:
    assert SCRIPT.is_file()
    text = SCRIPT.read_text(encoding="utf-8")
    for token in (".SYNOPSIS", ".DESCRIPTION", ".EXAMPLE", "-OutDir", "-Voice", "-Force"):
        assert token in text
    assert "unverified" in text.lower() or "not verified" in text.lower()
    assert "8%" in text
    assert "byte-for-byte" in text.lower()
    assert ".tmp" in text and "Move-Item" in text


@pytest.mark.skipif(sys.platform != "win32", reason="Windows System.Speech only")
def test_unknown_voice_exits_with_clear_message(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _write_listening_json(
        in_dir,
        "l_901.json",
        {"listening_id": "l_901", "audio_file": "l_901.wav", "transcript": "Hello world."},
    )

    result = _run_ps(
        ["-ListeningDir", str(in_dir), "-OutDir", str(out_dir), "-Voice", "No Such Voice"]
    )

    assert result.returncode != 0
    combined = (result.stdout + result.stderr).lower()
    assert "not installed" in combined


@pytest.mark.skipif(sys.platform != "win32", reason="Windows System.Speech only")
def test_missing_transcript_exits_with_clear_message(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _write_listening_json(
        in_dir,
        "l_901.json",
        {"listening_id": "l_901", "audio_file": "l_901.wav"},
    )

    result = _run_ps(["-ListeningDir", str(in_dir), "-OutDir", str(out_dir)])

    assert result.returncode != 0
    combined = (result.stdout + result.stderr).lower()
    assert "transcript" in combined


@pytest.mark.skipif(sys.platform != "win32", reason="Windows System.Speech only")
def test_missing_listening_dir_exits_with_clear_message(tmp_path: Path) -> None:
    result = _run_ps(["-ListeningDir", str(tmp_path / "missing"), "-OutDir", str(tmp_path / "out")])

    assert result.returncode != 0
    combined = (result.stdout + result.stderr).lower()
    assert "not found" in combined


@pytest.mark.skipif(sys.platform != "win32", reason="Windows System.Speech only")
def test_generates_wav_and_respects_force(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _write_listening_json(
        in_dir,
        "l_901.json",
        {"listening_id": "l_901", "audio_file": "l_901.wav", "transcript": "Library tour."},
    )
    voice = _usable_voice()
    if voice is None:
        pytest.skip("System.Speech voices cannot be activated under the current security setting")

    first = _run_ps(["-ListeningDir", str(in_dir), "-OutDir", str(out_dir), "-Voice", voice])
    assert first.returncode == 0, first.stdout + first.stderr

    wav_path = out_dir / "l_901.wav"
    assert wav_path.is_file()
    with wave.open(str(wav_path), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 22050
        assert wav.getnframes() > 0

    # Without -Force, an existing file must not be overwritten.
    wav_path.write_bytes(b"sentinel")
    second = _run_ps(["-ListeningDir", str(in_dir), "-OutDir", str(out_dir), "-Voice", voice])
    assert second.returncode == 0, second.stdout + second.stderr
    assert wav_path.read_bytes() == b"sentinel"

    # With -Force, the file is regenerated.
    third = _run_ps(
        ["-ListeningDir", str(in_dir), "-OutDir", str(out_dir), "-Voice", voice, "-Force"]
    )
    assert third.returncode == 0, third.stdout + third.stderr
    assert wav_path.read_bytes()[:4] == b"RIFF"
    assert not (out_dir / "l_901.wav.tmp").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PowerShell only")
def test_failing_synth_leaves_no_wav_or_temp_file_behind(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    _write_listening_json(
        in_dir,
        "l_901.json",
        {"listening_id": "l_901", "audio_file": "l_901.wav", "transcript": "Library tour."},
    )

    wrapper = tmp_path / "run_with_failing_synth.ps1"
    wrapper.write_text(
        f"""
function New-Object {{
    param([string]$TypeName)
    if ($TypeName -eq 'System.Speech.Synthesis.SpeechSynthesizer') {{
        $fake = [PSCustomObject]@{{ OutPath = $null }}
        $fake | Add-Member -MemberType ScriptMethod -Name GetInstalledVoices -Value {{
            $info = [PSCustomObject]@{{ Name = 'Microsoft David Desktop' }}
            $v = [PSCustomObject]@{{ VoiceInfo = $info }}
            return ,@($v)
        }}
        $fake | Add-Member -MemberType ScriptMethod -Name SelectVoice -Value {{ param($v) }}
        $fake | Add-Member -MemberType ScriptMethod -Name SetOutputToWaveFile -Value {{
            param($p)
            $this.OutPath = $p
            [System.IO.File]::WriteAllBytes($p, [byte[]]@(1, 2, 3))
        }}
        $fake | Add-Member -MemberType ScriptMethod -Name Speak -Value {{
            param($t)
            throw [System.InvalidOperationException]::new('simulated synth failure')
        }}
        $fake | Add-Member -MemberType ScriptMethod -Name SetOutputToNull -Value {{}}
        $fake | Add-Member -MemberType ScriptMethod -Name Dispose -Value {{}}
        return $fake
    }}
    Microsoft.PowerShell.Utility\\New-Object @args
}}
& '{SCRIPT}' -ListeningDir '{in_dir}' -OutDir '{out_dir}'
exit $LASTEXITCODE
""".strip(),
        encoding="utf-8",
    )

    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(wrapper)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "simulated synth failure" in (result.stdout + result.stderr)
    assert not (out_dir / "l_901.wav").exists()
    assert not list(out_dir.glob("*.tmp"))
