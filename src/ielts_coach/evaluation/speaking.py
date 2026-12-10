"""Speaking grader accuracy and stability evaluation against human-banded transcripts.

Expected input schema for ``data/eval/speaking_samples.json``:
A JSON array of objects (or ``{"samples": [...]}``), each with:
  - ``part`` (int, 1 or 2): IELTS Speaking Part 1 or Part 2.
  - ``prompt_text`` (string, non-empty): the Speaking prompt shown to the candidate.
  - ``transcript`` (string, non-empty): spoken transcript text to grade.
  - ``human_band`` (float): human-assigned band from 0 to 9 in steps of 0.5.
  - ``duration_seconds`` (float > 0, optional, default 30.0): recording duration in seconds.
  - ``sample_id`` (string, optional): label printed in per-sample diagnostics.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ielts_coach.evaluation.audit import (
    CountingLLM,
    format_audit_markdown,
    format_summary_markdown,
)
from ielts_coach.evaluation.writing import (
    DEFAULT_STABILITY_RUNS,
    MIN_MEANINGFUL_ESSAYS,
    StabilityReport,
)
from ielts_coach.generation.rubric import RubricLLM
from ielts_coach.schemas import Band, NonEmptyStr, SpeakingMetrics
from ielts_coach.speaking.grader import grade_transcript
from ielts_coach.speaking.metrics import TimedWord, compute_metrics

DEFAULT_DURATION_SECONDS = 30.0


class SpeakingEvalSample(BaseModel):
    """One human-banded Speaking transcript used to evaluate the Speaking grader."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    part: Literal[1, 2]
    prompt_text: NonEmptyStr
    transcript: NonEmptyStr
    human_band: Band
    duration_seconds: float = Field(default=DEFAULT_DURATION_SECONDS, gt=0)
    sample_id: NonEmptyStr | None = None


def load_speaking_samples(path: Path) -> tuple[SpeakingEvalSample, ...]:
    """Read and validate a human-banded Speaking dataset; raises ``ValueError`` on bad content."""
    text = path.read_text(encoding="utf-8-sig")
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path.name} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc

    items = raw.get("samples") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError(f"{path.name} must be a JSON array or an object with a 'samples' list")
    if not items:
        raise ValueError(f"{path.name} must contain at least one sample")

    samples: list[SpeakingEvalSample] = []
    for index, item in enumerate(items):
        try:
            samples.append(SpeakingEvalSample.model_validate(item))
        except ValidationError as exc:
            raise ValueError(f"{path.name}[{index}] is not valid:\n{exc}") from exc
    return tuple(samples)


def metrics_for_sample(transcript: str, duration_seconds: float) -> SpeakingMetrics:
    """Compute fluency metrics from plain transcript text when word timestamps are absent."""
    words = [TimedWord(token, 0.0, 0.0) for token in transcript.split()]
    return compute_metrics(words, duration_seconds)


@dataclass(frozen=True)
class SpeakingEvalOutcome:
    sample_id: str
    human_band: float
    predicted_band: float
    abs_error: float
    signed_error: float
    criteria_bands: tuple[tuple[str, float], ...] = ()
    retries: int = 0

    @property
    def item_id(self) -> str:
        return self.sample_id


@dataclass(frozen=True)
class SpeakingEvalReport:
    """Accuracy summary across human-banded Speaking samples."""

    model_name: str
    outcomes: tuple[SpeakingEvalOutcome, ...]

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
        """Render the Speaking accuracy summary table."""
        return format_summary_markdown(
            count_label="Samples",
            model_name=self.model_name,
            outcomes=self.outcomes,
            min_meaningful=MIN_MEANINGFUL_ESSAYS,
        )

    def format_audit_markdown(self) -> str:
        """Render the summary plus per-sample, band-group, and retry audit tables."""
        return format_audit_markdown(self.format_markdown(), self.outcomes, samples=1)


def evaluate_speaking(
    samples: Sequence[SpeakingEvalSample],
    llm: RubricLLM,
    *,
    model_name: str,
) -> SpeakingEvalReport:
    """Grade every Speaking transcript via ``speaking.grader.grade_transcript``."""
    if not samples:
        raise ValueError("evaluate_speaking needs at least one sample")

    outcomes: list[SpeakingEvalOutcome] = []
    for index, entry in enumerate(samples, start=1):
        counted = CountingLLM(llm)
        metrics = metrics_for_sample(entry.transcript, entry.duration_seconds)
        grade = grade_transcript(entry.part, entry.prompt_text, entry.transcript, metrics, counted)
        label = entry.sample_id or f"sample_{index}"
        signed = grade.overall_band - entry.human_band
        criteria_bands = tuple(
            (name, feedback.band) for name, feedback in dict(grade.assessment.criteria).items()
        )
        outcomes.append(
            SpeakingEvalOutcome(
                sample_id=label,
                human_band=entry.human_band,
                predicted_band=grade.overall_band,
                abs_error=abs(signed),
                signed_error=signed,
                criteria_bands=criteria_bands,
                retries=max(0, counted.calls - 1),
            )
        )
    return SpeakingEvalReport(model_name=model_name, outcomes=tuple(outcomes))


def evaluate_speaking_stability(
    sample: SpeakingEvalSample,
    llm: RubricLLM,
    *,
    runs: int = DEFAULT_STABILITY_RUNS,
    model_name: str,
) -> StabilityReport:
    """Grade one Speaking sample ``runs`` times and summarise the overall band spread."""
    if runs < 1:
        raise ValueError(f"runs must be >= 1, got {runs}")

    metrics = metrics_for_sample(sample.transcript, sample.duration_seconds)
    bands = tuple(
        grade_transcript(
            sample.part, sample.prompt_text, sample.transcript, metrics, llm
        ).overall_band
        for _ in range(runs)
    )
    return StabilityReport(
        model_name=model_name,
        runs=runs,
        bands=bands,
        essay_id=sample.sample_id or "sample",
    )
