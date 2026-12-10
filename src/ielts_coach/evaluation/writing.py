"""Writing grader accuracy and stability evaluation (docs/SPEC.md §14.5, REPORT.md §4.4).

Expected input schema for ``data/eval/writing_essays.json``:
A JSON array of objects (or ``{"essays": [...]}``), each with:
  - ``prompt_text`` (string, non-empty): the Task 2 prompt shown to the writer.
  - ``min_words`` (int >= 1): target minimum word count for the prompt.
  - ``essay`` (string, non-empty): the learner essay text to grade.
  - ``human_band`` (float): human-assigned band from 0 to 9 in steps of 0.5.
  - ``essay_id`` (string, optional): label printed in per-essay diagnostics.
"""

import json
import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ielts_coach.evaluation.audit import (
    CountingLLM,
    format_audit_markdown,
    format_summary_markdown,
)
from ielts_coach.generation.rubric import RubricLLM
from ielts_coach.schemas import Band, NonEmptyStr
from ielts_coach.writing.grader import grade_essay

MIN_MEANINGFUL_ESSAYS = 10
DEFAULT_STABILITY_RUNS = 5


class WritingEvalEssay(BaseModel):
    """One human-banded Task 2 essay used to evaluate the Writing grader."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_text: NonEmptyStr
    min_words: int = Field(ge=1)
    essay: NonEmptyStr
    human_band: Band
    essay_id: NonEmptyStr | None = None


def load_writing_essays(path: Path) -> tuple[WritingEvalEssay, ...]:
    """Read and validate a human-banded essay dataset; raises ``ValueError`` on bad content."""
    text = path.read_text(encoding="utf-8-sig")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path.name} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    items = raw.get("essays") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError(f"{path.name} must be a JSON array or an object with an 'essays' list")
    if not items:
        raise ValueError(f"{path.name} must contain at least one essay")

    essays: list[WritingEvalEssay] = []
    for index, item in enumerate(items):
        try:
            essays.append(WritingEvalEssay.model_validate(item))
        except ValidationError as exc:
            raise ValueError(f"{path.name}[{index}] is not valid:\n{exc}") from exc
    return tuple(essays)


@dataclass(frozen=True)
class WritingEvalOutcome:
    essay_id: str
    human_band: float
    predicted_band: float
    abs_error: float
    signed_error: float
    criteria_bands: tuple[tuple[str, float], ...] = ()
    retries: int = 0

    @property
    def item_id(self) -> str:
        return self.essay_id


@dataclass(frozen=True)
class WritingEvalReport:
    """Accuracy summary across human-banded essays."""

    model_name: str
    samples: int
    outcomes: tuple[WritingEvalOutcome, ...]

    @property
    def n(self) -> int:
        return len(self.outcomes)

    @property
    def mae(self) -> float:
        return sum(o.abs_error for o in self.outcomes) / self.n

    @property
    def mean_signed_error(self) -> float:
        return sum(o.signed_error for o in self.outcomes) / self.n

    @property
    def within_half_count(self) -> int:
        return sum(1 for o in self.outcomes if o.abs_error <= 0.5)

    @property
    def within_half_share(self) -> float:
        return self.within_half_count / self.n

    @property
    def is_meaningful(self) -> bool:
        return self.n >= MIN_MEANINGFUL_ESSAYS

    def format_markdown(self) -> str:
        """Render a markdown table ready to paste into docs/REPORT.md §4.4."""
        return format_summary_markdown(
            count_label="Essays",
            model_name=self.model_name,
            outcomes=self.outcomes,
            min_meaningful=MIN_MEANINGFUL_ESSAYS,
        )

    def format_audit_markdown(self) -> str:
        """Render the summary plus per-essay, band-group, and retry audit tables."""
        return format_audit_markdown(self.format_markdown(), self.outcomes, samples=self.samples)


def evaluate_writing(
    essays: Sequence[WritingEvalEssay],
    llm: RubricLLM,
    *,
    model_name: str,
    samples: int = 1,
) -> WritingEvalReport:
    """Grade every essay via ``writing.grader.grade_essay`` and compare against ``human_band``."""
    if not essays:
        raise ValueError("evaluate_writing needs at least one essay")

    sample_count = max(1, samples)
    outcomes: list[WritingEvalOutcome] = []
    for index, entry in enumerate(essays, start=1):
        counted = CountingLLM(llm)
        grade = grade_essay(
            entry.prompt_text, entry.min_words, entry.essay, counted, samples=sample_count
        )
        label = entry.essay_id or f"essay_{index}"
        signed = grade.overall_band - entry.human_band
        criteria_bands = tuple(
            (name, feedback.band) for name, feedback in dict(grade.assessment.criteria).items()
        )
        outcomes.append(
            WritingEvalOutcome(
                essay_id=label,
                human_band=entry.human_band,
                predicted_band=grade.overall_band,
                abs_error=abs(signed),
                signed_error=signed,
                criteria_bands=criteria_bands,
                retries=max(0, counted.calls - sample_count),
            )
        )
    return WritingEvalReport(model_name=model_name, samples=sample_count, outcomes=tuple(outcomes))


@dataclass(frozen=True)
class StabilityReport:
    """Spread of overall bands across repeated grading of one essay."""

    model_name: str
    runs: int
    bands: tuple[float, ...]
    essay_id: str = "essay"

    @property
    def min_band(self) -> float:
        return min(self.bands)

    @property
    def max_band(self) -> float:
        return max(self.bands)

    @property
    def mean_band(self) -> float:
        return statistics.mean(self.bands)

    @property
    def stdev_band(self) -> float:
        return statistics.stdev(self.bands) if len(self.bands) > 1 else 0.0

    def format_markdown(self) -> str:
        """Render a markdown table ready to paste into docs/REPORT.md §4.4."""
        bands_list = ", ".join(f"{b:.1f}" for b in self.bands)
        return "\n".join(
            [
                "| Runs | Model | Min | Max | Mean | Std dev |",
                "|---|---|---|---|---|---|",
                f"| {self.runs} | `{self.model_name}` | {self.min_band:.1f} | "
                f"{self.max_band:.1f} | {self.mean_band:.2f} | {self.stdev_band:.2f} |",
                "",
                f"Individual runs: {bands_list}",
            ]
        )


@dataclass(frozen=True)
class MultiStabilityReport:
    """Spread of overall bands across repeated grading of multiple essays."""

    model_name: str
    runs: int
    reports: tuple[StabilityReport, ...]

    @property
    def overall_stdev(self) -> float:
        """Pooled within-essay standard deviation across all graded essays."""
        df = sum(r.runs - 1 for r in self.reports)
        if df <= 0:
            return 0.0
        ss = sum((band - r.mean_band) ** 2 for r in self.reports for band in r.bands)
        return math.sqrt(ss / df)

    def format_markdown(self) -> str:
        """Render one row per essay plus an overall pooled std dev row."""
        lines = [
            "| Essay | Runs | Model | Min | Max | Mean | Std dev |",
            "|---|---|---|---|---|---|---|",
        ]
        for r in self.reports:
            lines.append(
                f"| `{r.essay_id}` | {r.runs} | `{self.model_name}` | {r.min_band:.1f} "
                f"| {r.max_band:.1f} | {r.mean_band:.2f} | {r.stdev_band:.2f} |"
            )
        lines.append(
            f"| **Overall** | {self.runs} | `{self.model_name}` | — | — | — "
            f"| **{self.overall_stdev:.2f}** |"
        )
        return "\n".join(lines)


def evaluate_stability(
    prompt_text: str,
    min_words: int,
    essay: str,
    llm: RubricLLM,
    *,
    runs: int = DEFAULT_STABILITY_RUNS,
    model_name: str,
    essay_id: str = "essay",
) -> StabilityReport:
    """Grade one essay ``runs`` times and summarise the spread of the overall band."""
    if runs < 1:
        raise ValueError(f"runs must be >= 1, got {runs}")

    bands = tuple(grade_essay(prompt_text, min_words, essay, llm).overall_band for _ in range(runs))
    return StabilityReport(model_name=model_name, runs=runs, bands=bands, essay_id=essay_id)
