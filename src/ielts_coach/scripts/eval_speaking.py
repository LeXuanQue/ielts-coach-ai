"""CLI: evaluate Speaking grader accuracy, audit breakdown, and stability.

Usage:
    uv run python -m ielts_coach.scripts.eval_speaking --details
    uv run python -m ielts_coach.scripts.eval_speaking --stability --all --runs 5
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.evaluation.speaking import (
    evaluate_speaking,
    evaluate_speaking_stability,
    load_speaking_samples,
)
from ielts_coach.evaluation.writing import DEFAULT_STABILITY_RUNS, MultiStabilityReport
from ielts_coach.generation.rubric import RubricError, RubricLLM
from ielts_coach.scripts import eval_stability, eval_writing

DEFAULT_SAMPLES = Path("data/eval/speaking_samples.json")
INPUT_ERROR = 2

DESCRIPTION = (
    "Evaluate Speaking grader accuracy, per-item audit tables, and stability.\n\n"
    'Input format (JSON array, or {"samples": [...]}):\n'
    "  Each entry requires:\n"
    "    - part        (int): 1 or 2\n"
    "    - prompt_text (str): the Speaking prompt\n"
    "    - transcript  (str): spoken transcript text\n"
    "    - human_band  (float): human band score (0-9 in 0.5 steps)\n"
    "  Optional: duration_seconds (float, default 30.0), sample_id (str)."
)


def build_llm(model: str | None = None) -> tuple[RubricLLM, str]:
    """Construct the configured rubric client from settings."""
    return eval_writing.build_llm(model)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--samples",
        type=Path,
        default=DEFAULT_SAMPLES,
        help=f"Path to human-banded speaking samples JSON (default: {DEFAULT_SAMPLES}).",
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Include per-sample, per-criterion, band-group bias, and retry audit tables.",
    )
    parser.add_argument(
        "--stability",
        action="store_true",
        help="Measure repeated-run band variance instead of accuracy.",
    )
    parser.add_argument("--index", type=int, default=0, help="0-based sample index (default: 0).")
    parser.add_argument(
        "--indices",
        type=str,
        default=None,
        help="Comma-separated 0-based sample indices for --stability (e.g. 0,1,2).",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Evaluate every sample in --stability mode and report overall std dev.",
    )
    parser.add_argument(
        "--runs",
        type=int,
        default=DEFAULT_STABILITY_RUNS,
        help=f"Repeated grading runs for --stability (default: {DEFAULT_STABILITY_RUNS}).",
    )
    parser.add_argument("--model", type=str, default=None, help="Override LLM_MODEL from settings.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.runs < 1:
        print(f"error: --runs must be >= 1, got {args.runs}")
        return INPUT_ERROR
    if args.all and args.indices is not None:
        print("error: choose either --all or --indices, not both")
        return INPUT_ERROR

    try:
        samples = load_speaking_samples(args.samples)
        if args.stability:
            if args.all:
                selected = list(range(len(samples)))
            elif args.indices is not None:
                selected = eval_stability._parse_indices(args.indices, len(samples))
            else:
                if not 0 <= args.index < len(samples):
                    raise ValueError(f"--index {args.index} out of range (0..{len(samples) - 1})")
                selected = [args.index]
        else:
            selected = []
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    try:
        llm, model_name = build_llm(args.model)
        if args.stability:
            reports = tuple(
                evaluate_speaking_stability(samples[i], llm, runs=args.runs, model_name=model_name)
                for i in selected
            )
            if len(reports) == 1:
                print(reports[0].format_markdown())
            else:
                print(
                    MultiStabilityReport(
                        model_name=model_name, runs=args.runs, reports=reports
                    ).format_markdown()
                )
        else:
            report = evaluate_speaking(samples, llm, model_name=model_name)
            print(report.format_audit_markdown() if args.details else report.format_markdown())
    except (RuntimeError, RubricError) as exc:
        print(f"error: {exc}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
