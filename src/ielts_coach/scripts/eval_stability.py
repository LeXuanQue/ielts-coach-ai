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
    MultiStabilityReport,
    evaluate_stability,
    load_writing_essays,
)
from ielts_coach.generation.rubric import RubricError, RubricLLM
from ielts_coach.scripts import eval_writing

DEFAULT_ESSAYS = eval_writing.DEFAULT_ESSAYS
INPUT_ERROR = 2

DESCRIPTION = (
    "Measure Writing grader stability by grading one or more essays N times.\n\n"
    "Input format (choose one):\n"
    "  1. --essays PATH [--index I | --indices 0,1,2 | --all]: picks item(s) from a\n"
    "     writing_essays.json file with fields prompt_text, min_words, essay, human_band.\n"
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
    parser.add_argument(
        "--indices",
        type=str,
        default=None,
        help="Comma-separated 0-based essay indices to grade (e.g. 0,1,2).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Grade every essay in --essays and report overall std dev.",
    )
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


def _parse_indices(raw: str, count: int) -> list[int]:
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if not parts:
        raise ValueError("--indices requires at least one 0-based integer index")
    indices: list[int] = []
    for part in parts:
        try:
            idx = int(part)
        except ValueError as exc:
            raise ValueError(f"invalid index in --indices: {part!r}") from exc
        if not 0 <= idx < count:
            raise ValueError(f"index {idx} in --indices out of range (0..{count - 1})")
        indices.append(idx)
    return indices


def _resolve_inputs(args: argparse.Namespace) -> list[tuple[str, str, int, str]]:
    if args.runs < 1:
        raise ValueError(f"--runs must be >= 1, got {args.runs}")
    if args.min_words < 1:
        raise ValueError(f"--min-words must be >= 1, got {args.min_words}")
    if args.all and args.indices is not None:
        raise ValueError("choose either --all or --indices, not both")

    if args.essay_file is not None:
        if args.all or args.indices is not None:
            raise ValueError("--all and --indices cannot be used with --essay-file")
        if not args.prompt or not args.prompt.strip():
            raise ValueError("--prompt is required when using --essay-file")
        if not args.essay_file.is_file():
            raise FileNotFoundError(f"essay file not found: {args.essay_file}")
        essay_text = args.essay_file.read_text(encoding="utf-8-sig").strip()
        if not essay_text:
            raise ValueError(f"essay file is empty: {args.essay_file}")
        return [(args.essay_file.name, args.prompt.strip(), args.min_words, essay_text)]

    essays = load_writing_essays(args.essays)
    if args.all:
        selected = list(range(len(essays)))
    elif args.indices is not None:
        selected = _parse_indices(args.indices, len(essays))
    else:
        if not 0 <= args.index < len(essays):
            raise ValueError(f"--index {args.index} out of range (0..{len(essays) - 1})")
        selected = [args.index]

    return [
        (
            essays[i].essay_id or f"essay_{i + 1}",
            essays[i].prompt_text,
            essays[i].min_words,
            essays[i].essay,
        )
        for i in selected
    ]


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    try:
        targets = _resolve_inputs(args)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    try:
        llm, model_name = build_llm(args.model)
        reports = tuple(
            evaluate_stability(
                prompt_text,
                min_words,
                essay_text,
                llm,
                runs=args.runs,
                model_name=model_name,
                essay_id=essay_id,
            )
            for essay_id, prompt_text, min_words, essay_text in targets
        )
    except (RuntimeError, RubricError) as exc:
        print(f"error: {exc}")
        return 1

    if len(reports) == 1 and not args.all and args.indices is None:
        print(reports[0].format_markdown())
    else:
        print(
            MultiStabilityReport(
                model_name=model_name, runs=args.runs, reports=reports
            ).format_markdown()
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
