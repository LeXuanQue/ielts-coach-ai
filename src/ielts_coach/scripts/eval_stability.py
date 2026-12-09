"""CLI: measure Writing grader stability across N repeated runs on one essay.

Usage:
    uv run python -m ielts_coach.scripts.eval_stability --runs 5
    uv run python -m ielts_coach.scripts.eval_stability --essay-file essay.txt --prompt "..."
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.evaluation.writing import (
    DEFAULT_STABILITY_RUNS,
    evaluate_stability,
    load_writing_essays,
)
from ielts_coach.generation.rubric import RubricError, RubricLLM
from ielts_coach.scripts import eval_writing

DEFAULT_ESSAYS = eval_writing.DEFAULT_ESSAYS
INPUT_ERROR = 2

DESCRIPTION = (
    "Measure Writing grader stability by grading one essay N times.\n\n"
    "Input format (choose one):\n"
    "  1. --essays PATH [--index I]: picks item I (default 0) from a writing_essays.json\n"
    "     file with fields prompt_text, min_words, essay, human_band.\n"
    "  2. --essay-file PATH --prompt TEXT [--min-words 250]: grades a plain-text essay file."
)


def build_llm(model: str | None = None) -> tuple[RubricLLM, str]:
    """Construct the Anthropic rubric client from settings."""
    return eval_writing.build_llm(model)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--essays",
        type=Path,
        default=DEFAULT_ESSAYS,
        help=f"Path to writing_essays.json (default: {DEFAULT_ESSAYS}).",
    )
    parser.add_argument("--index", type=int, default=0, help="0-based essay index (default: 0).")
    parser.add_argument("--essay-file", type=Path, default=None, help="Plain-text essay file.")
    parser.add_argument("--prompt", type=str, default=None, help="Task prompt for --essay-file.")
    parser.add_argument("--min-words", type=int, default=250, help="Minimum words (default: 250).")
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_STABILITY_RUNS,
        help=f"Number of repeated grading runs (default: {DEFAULT_STABILITY_RUNS}).",
    )
    parser.add_argument("--model", type=str, default=None, help="Override LLM_MODEL from settings.")
    return parser


def _resolve_input(args: argparse.Namespace) -> tuple[str, int, str]:
    if args.runs < 1:
        raise ValueError(f"--runs must be >= 1, got {args.runs}")
    if args.min_words < 1:
        raise ValueError(f"--min-words must be >= 1, got {args.min_words}")

    if args.essay_file is not None:
        if not args.prompt or not args.prompt.strip():
            raise ValueError("--prompt is required when using --essay-file")
        if not args.essay_file.is_file():
            raise FileNotFoundError(f"essay file not found: {args.essay_file}")
        essay_text = args.essay_file.read_text(encoding="utf-8-sig").strip()
        if not essay_text:
            raise ValueError(f"essay file is empty: {args.essay_file}")
        return args.prompt.strip(), args.min_words, essay_text

    essays = load_writing_essays(args.essays)
    if not 0 <= args.index < len(essays):
        raise ValueError(f"--index {args.index} out of range (0..{len(essays) - 1})")
    chosen = essays[args.index]
    return chosen.prompt_text, chosen.min_words, chosen.essay


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        prompt_text, min_words, essay_text = _resolve_input(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    try:
        llm, model_name = build_llm(args.model)
        report = evaluate_stability(
            prompt_text, min_words, essay_text, llm, runs=args.runs, model_name=model_name
        )
    except (RuntimeError, RubricError) as exc:
        print(f"error: {exc}")
        return 1

    print(report.format_markdown())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
