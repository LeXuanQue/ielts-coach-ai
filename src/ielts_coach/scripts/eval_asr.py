"""CLI: measure speech recognition word error rate (WER) on a folder of recordings.

Usage:
    uv run python -m ielts_coach.scripts.eval_asr --audio-dir data/eval/audio
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.config import get_settings
from ielts_coach.evaluation.asr import AUDIO_EXTENSIONS, discover_asr_pairs, evaluate_asr
from ielts_coach.speaking.asr import ASR, ASRError, get_whisper

DEFAULT_AUDIO_DIR = Path("data/eval/audio")
INPUT_ERROR = 2

DESCRIPTION = (
    "Measure speech recognition word error rate (WER) against reference transcripts.\n\n"
    "Input format:\n"
    "  A folder containing audio recordings (" + ", ".join(sorted(AUDIO_EXTENSIONS)) + ")\n"
    "  where each recording <name>.<ext> has a matching plain-text reference transcript\n"
    "  named <name>.txt in the same folder.\n"
    "  Reference transcripts should be written as plainly spoken text."
)


def load_asr(model_size: str) -> ASR:
    """Load the faster-whisper ASR wrapper exported by ``speaking/asr.py``."""
    return get_whisper(model_size)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--audio-dir",
        type=Path,
        default=DEFAULT_AUDIO_DIR,
        help=f"Folder of audio files with <name>.txt transcripts (default: {DEFAULT_AUDIO_DIR}).",
    )
    parser.add_argument(
        "--asr-model",
        type=str,
        default=None,
        help="faster-whisper model size (default: ASR_MODEL from settings).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        pairs = discover_asr_pairs(args.audio_dir)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    model_size = args.asr_model or get_settings().asr_model
    try:
        asr = load_asr(model_size)
        report = evaluate_asr(pairs, asr)
    except ASRError as exc:
        print(f"error: {exc}")
        return 1

    print(report.format_markdown())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
