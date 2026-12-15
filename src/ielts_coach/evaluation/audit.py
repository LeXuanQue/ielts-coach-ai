"""Shared rubric evaluation audit helpers (retries, per-item table, band-group bias)."""

from collections.abc import Sequence
from typing import Protocol

from ielts_coach.generation.rubric import RubricLLM

CRITERION_SHORT: dict[str, str] = {
    "task_response": "TR",
    "coherence_cohesion": "CC",
    "lexical_resource": "LR",
    "grammatical_range_accuracy": "GRA",
    "fluency_coherence": "FC",
}

BAND_BUCKETS: tuple[str, ...] = ("Low (<= 5.5)", "Mid (6.0-6.5)", "High (>= 7.0)")


class CountingLLM:
    """Wrap a ``RubricLLM`` and count ``complete`` calls to detect rubric retries."""

    def __init__(self, inner: RubricLLM) -> None:
        self._inner = inner
        self.calls: int = 0

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        self.calls += 1
        return self._inner.complete(prompt, system=system)


class AuditOutcome(Protocol):
    """One graded evaluation item summarised in audit tables."""

    @property
    def item_id(self) -> str: ...
    @property
    def human_band(self) -> float: ...
    @property
    def predicted_band(self) -> float: ...
    @property
    def abs_error(self) -> float: ...
    @property
    def signed_error(self) -> float: ...
    @property
    def criteria_bands(self) -> tuple[tuple[str, float], ...]: ...
    @property
    def retries(self) -> int: ...


def band_bucket(band: float) -> str:
    """Group human bands into Low (<= 5.5), Mid (6.0-6.5), and High (>= 7.0)."""
    if band <= 5.5:
        return "Low (<= 5.5)"
    if band <= 6.5:
        return "Mid (6.0-6.5)"
    return "High (>= 7.0)"


def format_summary_markdown(
    *,
    count_label: str,
    model_name: str,
    outcomes: Sequence[AuditOutcome],
    min_meaningful: int,
) -> str:
    """Render the single-row MAE, signed error, and within-0.5-band summary table."""
    n = len(outcomes)
    mae = sum(o.abs_error for o in outcomes) / n
    signed = sum(o.signed_error for o in outcomes) / n
    within = sum(1 for o in outcomes if o.abs_error <= 0.5)
    lines: list[str] = []
    if n < min_meaningful:
        lines.append(
            f"Warning: fewer than {min_meaningful} {count_label.lower()} ({n}); "
            "this accuracy result is not meaningful and should not be reported as an accuracy."
        )
        lines.append("")
    lines.extend(
        [
            f"| {count_label} | Model | MAE | Mean signed error | Within ±0.5 band |",
            "|---|---|---|---|---|",
            f"| {n} | `{model_name}` | {mae:.2f} | {signed:+.2f} "
            f"| {within / n * 100:.1f}% ({within}/{n}) |",
        ]
    )
    return "\n".join(lines)


def _format_criteria(criteria_bands: tuple[tuple[str, float], ...]) -> str:
    if not criteria_bands:
        return "—"
    return ", ".join(
        f"{CRITERION_SHORT.get(name, name)} {band:.1f}" for name, band in criteria_bands
    )


def format_audit_markdown(
    summary_markdown: str,
    outcomes: Sequence[AuditOutcome],
    *,
    samples: int = 1,
) -> str:
    """Append retry totals, per-item errors, and band-group bias breakdown to a summary."""
    n = len(outcomes)
    total_retries = sum(o.retries for o in outcomes)
    retried_items = sum(1 for o in outcomes if o.retries > 0)
    total_calls = n * max(1, samples) + total_retries

    lines = [
        summary_markdown,
        "",
        f"Retries: {total_retries} across {retried_items}/{n} item(s) ({total_calls} LLM call(s))",
        "",
        "| Item | Human | Predicted | Error | Within ±0.5 | Criteria | Retries |",
        "|---|---|---|---|---|---|---|",
    ]
    for o in outcomes:
        within = "yes" if o.abs_error <= 0.5 else "no"
        lines.append(
            f"| `{o.item_id}` | {o.human_band:.1f} | {o.predicted_band:.1f} "
            f"| {o.signed_error:+.1f} | {within} | {_format_criteria(o.criteria_bands)} "
            f"| {o.retries} |"
        )

    lines.extend(
        [
            "",
            "| Band group | Count | MAE | Mean signed error | Within ±0.5 |",
            "|---|---|---|---|---|",
        ]
    )
    for bucket in BAND_BUCKETS:
        group = [o for o in outcomes if band_bucket(o.human_band) == bucket]
        if not group:
            continue
        cnt = len(group)
        mae = sum(o.abs_error for o in group) / cnt
        signed = sum(o.signed_error for o in group) / cnt
        within_cnt = sum(1 for o in group if o.abs_error <= 0.5)
        lines.append(
            f"| {bucket} | {cnt} | {mae:.2f} | {signed:+.2f} "
            f"| {within_cnt / cnt * 100:.1f}% ({within_cnt}/{cnt}) |"
        )

    return "\n".join(lines)
