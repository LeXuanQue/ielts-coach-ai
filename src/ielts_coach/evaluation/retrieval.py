"""Retrieval evaluation: hit@k and MRR on hand-written queries (docs/SPEC.md §14.5).

Each query names the one passage that answers it. A search counts as correct when a chunk
of that passage is among the results, so relevance is judged per passage, not per chunk.

- ``hit@k``: share of queries whose passage shows up in the first ``k`` chunks.
- ``MRR`` (mean reciprocal rank): the average of ``1 / rank``, where ``rank`` is the position
  of the first chunk of the right passage; a passage not found within ``depth`` counts as 0.
"""

import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from ielts_coach.schemas import NonEmptyStr, RetrievedChunk

DEFAULT_K = 3
DEFAULT_DEPTH = 10

# direct: uses the passage's own key terms; paraphrase: says the same thing in other words;
# detail: asks about one specific point inside the passage; confusable: shares its topic or
# vocabulary with a second passage, so only the details tell the two apart.
QueryKind = Literal["direct", "paraphrase", "detail", "confusable"]

# search(query, n) -> up to n chunks, best first.
Search = Callable[[str, int], Sequence[RetrievedChunk]]


class EvalQuery(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    query_id: NonEmptyStr
    query: NonEmptyStr
    expected_passage_id: NonEmptyStr
    kind: QueryKind


class QuerySet(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    note: str = ""
    queries: tuple[EvalQuery, ...]

    @model_validator(mode="after")
    def _check_queries(self) -> "QuerySet":
        if not self.queries:
            raise ValueError("a query set needs at least one query")
        ids = [query.query_id for query in self.queries]
        duplicates = sorted({query_id for query_id in ids if ids.count(query_id) > 1})
        if duplicates:
            raise ValueError(f"duplicate query_id: {duplicates}")
        return self


def load_query_set(path: Path) -> QuerySet:
    """Read and validate a query file; raises ``ValueError`` with the file name on bad content."""
    text = path.read_text(encoding="utf-8-sig")  # also accepts the BOM many Windows tools add
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path.name} is not valid JSON (line {exc.lineno}, column {exc.colno}): {exc.msg}"
        ) from exc
    try:
        return QuerySet.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(f"{path.name} is not a valid query set:\n{exc}") from exc


def first_relevant_rank(passage_ids: Sequence[str], expected: str) -> int | None:
    """1-based position of the first result that belongs to ``expected``, or ``None``."""
    for rank, passage_id in enumerate(passage_ids, start=1):
        if passage_id == expected:
            return rank
    return None


@dataclass(frozen=True)
class QueryOutcome:
    query: EvalQuery
    rank: int | None  # None: the passage was not among the first ``depth`` results
    top_passage_ids: tuple[str, ...]  # passages of the first ``k`` results


@dataclass(frozen=True)
class GroupStats:
    n: int
    hit_at_k: float
    mrr: float


def _stats(outcomes: Sequence[QueryOutcome], k: int) -> GroupStats:
    n = len(outcomes)
    hits = sum(1 for outcome in outcomes if outcome.rank is not None and outcome.rank <= k)
    reciprocal_ranks = sum(1 / outcome.rank for outcome in outcomes if outcome.rank is not None)
    return GroupStats(n=n, hit_at_k=hits / n, mrr=reciprocal_ranks / n)


@dataclass(frozen=True)
class EvalReport:
    k: int
    depth: int
    outcomes: tuple[QueryOutcome, ...]
    # Expected hit@k of a ranker that picks k chunks at random; a floor to compare against.
    random_hit_at_k: float | None = None

    @property
    def n(self) -> int:
        return len(self.outcomes)

    @property
    def hits(self) -> int:
        return sum(1 for o in self.outcomes if o.rank is not None and o.rank <= self.k)

    @property
    def hit_at_k(self) -> float:
        return _stats(self.outcomes, self.k).hit_at_k

    @property
    def mrr(self) -> float:
        return _stats(self.outcomes, self.k).mrr

    @property
    def by_kind(self) -> dict[str, GroupStats]:
        kinds = sorted({outcome.query.kind for outcome in self.outcomes})
        return {
            kind: _stats([o for o in self.outcomes if o.query.kind == kind], self.k)
            for kind in kinds
        }

    def format(self) -> str:
        """A short plain-text report: the numbers, then every query that was not ranked first."""
        k = self.k
        lines = [
            f"Retrieval evaluation: {self.n} queries, first {self.depth} chunks considered",
            f"hit@{k} = {self.hit_at_k:.2f} ({self.hits}/{self.n})   MRR = {self.mrr:.2f}",
        ]
        if self.random_hit_at_k is not None:
            lines.append(
                f"picking {k} chunks at random would give hit@{k} = {self.random_hit_at_k:.2f}"
            )
        lines.append("By kind:")
        for kind, stats in self.by_kind.items():
            lines.append(
                f"  {kind:<10} n={stats.n:<3} hit@{k} = {stats.hit_at_k:.2f}  MRR = {stats.mrr:.2f}"
            )
        not_first = [outcome for outcome in self.outcomes if outcome.rank != 1]
        if not not_first:
            lines.append("Every query ranked its passage first.")
            return "\n".join(lines)
        lines.append(f"Not ranked first (rank, expected passage, passages of the top {k}):")
        for outcome in not_first:
            rank = "-" if outcome.rank is None else str(outcome.rank)
            got = ", ".join(outcome.top_passage_ids) or "nothing"
            lines.append(
                f"  {outcome.query.query_id}  rank {rank:<3} "
                f"expected {outcome.query.expected_passage_id}  got {got}"
            )
        return "\n".join(lines)


def format_comparison(reports: Mapping[str, EvalReport]) -> str:
    """Two retrieval methods on the same queries, side by side.

    ``reports`` maps a method name to its report. Shows the overall numbers, the numbers per
    query kind, and which queries only one of the two methods ranks first.
    """
    if len(reports) != 2:
        raise ValueError(f"a comparison needs exactly two reports, got {len(reports)}")
    (name_a, a), (name_b, b) = reports.items()
    ids_a = {outcome.query.query_id for outcome in a.outcomes}
    ids_b = {outcome.query.query_id for outcome in b.outcomes}
    if a.k != b.k or ids_a != ids_b:
        raise ValueError("the reports must cover the same queries and use the same k")

    k = a.k
    width = max(len(name_a), len(name_b), len("method"))
    lines = [
        f"Comparison on {a.n} queries, first {a.depth} chunks considered",
        f"{'method':<{width}}  hit@{k}  MRR",
    ]
    for name, report in reports.items():
        lines.append(f"{name:<{width}}  {report.hit_at_k:.2f}   {report.mrr:.2f}")

    lines.append(f"By kind (hit@{k} / MRR):")
    for kind, stats_a in a.by_kind.items():
        stats_b = b.by_kind[kind]
        lines.append(
            f"  {kind:<10} n={stats_a.n:<3} "
            f"{name_a} {stats_a.hit_at_k:.2f} / {stats_a.mrr:.2f}   "
            f"{name_b} {stats_b.hit_at_k:.2f} / {stats_b.mrr:.2f}"
        )

    first_a = {o.query.query_id for o in a.outcomes if o.rank == 1}
    first_b = {o.query.query_id for o in b.outcomes if o.rank == 1}
    only_a = ", ".join(sorted(first_a - first_b)) or "none"
    only_b = ", ".join(sorted(first_b - first_a)) or "none"
    lines.append(f"Ranked first by {name_a} but not by {name_b}: {only_a}")
    lines.append(f"Ranked first by {name_b} but not by {name_a}: {only_b}")
    return "\n".join(lines)


def _random_hit_at_k(
    queries: Sequence[EvalQuery], chunks_per_passage: Mapping[str, int], k: int
) -> float:
    """Average chance that ``k`` chunks drawn without replacement include the right passage."""
    total = sum(chunks_per_passage.values())
    chances: list[float] = []
    for query in queries:
        relevant = chunks_per_passage.get(query.expected_passage_id, 0)
        if relevant == 0:
            chances.append(0.0)
        elif total <= k:
            chances.append(1.0)
        else:
            chances.append(1 - math.comb(total - relevant, k) / math.comb(total, k))
    return sum(chances) / len(chances)


def evaluate(
    queries: Sequence[EvalQuery],
    search: Search,
    *,
    k: int = DEFAULT_K,
    depth: int = DEFAULT_DEPTH,
    chunks_per_passage: Mapping[str, int] | None = None,
) -> EvalReport:
    """Run every query through ``search`` and score it.

    ``depth`` is how many chunks are fetched per query: ``hit@k`` only looks at the first
    ``k``, MRR looks at all ``depth``. Pass ``chunks_per_passage`` to also get the chance
    baseline for ``hit@k``.
    """
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    if depth < k:
        raise ValueError(f"depth ({depth}) must be >= k ({k})")
    if not queries:
        raise ValueError("evaluate needs at least one query")

    outcomes: list[QueryOutcome] = []
    for query in queries:
        # Cut at ``depth`` ourselves, so a search that returns more cannot inflate MRR.
        passage_ids = tuple(chunk.passage_id for chunk in search(query.query, depth)[:depth])
        outcomes.append(
            QueryOutcome(
                query=query,
                rank=first_relevant_rank(passage_ids, query.expected_passage_id),
                top_passage_ids=passage_ids[:k],
            )
        )

    baseline = _random_hit_at_k(queries, chunks_per_passage, k) if chunks_per_passage else None
    return EvalReport(k=k, depth=depth, outcomes=tuple(outcomes), random_hit_at_k=baseline)
