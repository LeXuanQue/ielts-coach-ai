"""CLI: evaluate Writing Task 2 grader accuracy against human-banded essays.

Usage:
    uv run python -m ielts_coach.scripts.eval_writing
    uv run python -m ielts_coach.scripts.eval_writing --essays data/eval/writing_essays.json
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.config import get_settings
from ielts_coach.evaluation.writing import evaluate_writing, load_writing_essays
from ielts_coach.generation.llm_factory import make_rubric_llm, not_configured_message
from ielts_coach.generation.rubric import RubricError, RubricLLM

DEFAULT_ESSAYS = Path("data/eval/writing_essays.json")
INPUT_ERROR = 2

DESCRIPTION = (
    "Evaluate Writing Task 2 grader accuracy (MAE and share within +/- 0.5 band).\n\n"
    'Input format (JSON array, or {"essays": [...]}):\n'
    "  Each entry requires:\n"
    "    - prompt_text (str): the Task 2 prompt\n"
    "    - min_words   (int): minimum word count (e.g. 250)\n"
    "    - essay       (str): learner essay text\n"
    "    - human_band  (float): human band score (0-9 in 0.5 steps)\n"
    "  Optional: essay_id (str)."
)


def build_llm(model: str | None = None) -> tuple[RubricLLM, str]:
    """Construct the configured rubric client from settings."""
    settings = get_settings()
    model_name = model or settings.llm_model
    effective = (
        settings.model_copy(update={"llm_model": model_name}) if model is not None else settings
    )
    llm = make_rubric_llm(effective)
    if llm is None:
        raise RuntimeError(not_configured_message(settings))
    return llm, model_name


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=DESCRIPTION,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--essays",
        type=Path,
        default=DEFAULT_ESSAYS,
        help=f"Path to human-banded essays JSON (default: {DEFAULT_ESSAYS}).",
    )
    parser.add_argument(
        "--samples", type=int, default=1, help="LLM samples per essay (default: 1)."
    )
    parser.add_argument("--model", type=str, default=None, help="Override LLM_MODEL from settings.")
    parser.add_argument(
        "--details",
        action="store_true",
        help="Include per-essay, per-criterion, band-group bias, and retry audit tables.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.samples < 1:
        print(f"error: --samples must be >= 1, got {args.samples}")
        return INPUT_ERROR

    try:
        essays = load_writing_essays(args.essays)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    try:
        llm, model_name = build_llm(args.model)
        report = evaluate_writing(essays, llm, model_name=model_name, samples=args.samples)
    except (RuntimeError, RubricError) as exc:
        print(f"error: {exc}")
        return 1

    output = report.format_audit_markdown() if args.details else report.format_markdown()
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
