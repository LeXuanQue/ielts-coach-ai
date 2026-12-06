"""CLI: measure retrieval quality (hit@k, MRR) on the hand-written query set.

Usage:
    uv run python -m ielts_coach.scripts.eval_retrieval
    uv run python -m ielts_coach.scripts.eval_retrieval --k 3 --depth 10

The passages are chunked and embedded into a throw-away in-memory Chroma store with the real
embedding model (the first run downloads it), so the real database is never touched.
Exit code 2 means the inputs were wrong (missing file, unknown passage id).
"""

import argparse
from collections import Counter
from collections.abc import Sequence
from functools import partial
from pathlib import Path

import chromadb
from chromadb.config import Settings as ChromaSettings

from ielts_coach.evaluation.retrieval import (
    DEFAULT_DEPTH,
    DEFAULT_K,
    EvalQuery,
    EvalReport,
    evaluate,
    load_query_set,
)
from ielts_coach.rag.chunking import chunk_passage
from ielts_coach.rag.embedding import get_embedder
from ielts_coach.rag.retriever import retrieve
from ielts_coach.rag.store import ChunkStore
from ielts_coach.schemas import Passage
from ielts_coach.scripts.ingest import Chunker, ingest_passages
from ielts_coach.validation import load_passages

DEFAULT_QUERIES = Path("data/eval/retrieval_queries.json")
DEFAULT_PASSAGES_DIR = Path("data/raw/passages")
INPUT_ERROR = 2


def check_passage_ids(queries: Sequence[EvalQuery], passages: Sequence[Passage]) -> None:
    """Raise ``ValueError`` naming every expected passage that is not in ``passages``."""
    known = {passage.passage_id for passage in passages}
    unknown = sorted({q.expected_passage_id for q in queries} - known)
    if unknown:
        raise ValueError(f"queries refer to passages that were not loaded: {unknown}")


def run_evaluation(
    queries: Sequence[EvalQuery],
    passages: Sequence[Passage],
    store: ChunkStore,
    chunker: Chunker,
    *,
    k: int = DEFAULT_K,
    depth: int = DEFAULT_DEPTH,
) -> EvalReport:
    """Ingest ``passages`` into ``store``, then score every query against it."""
    check_passage_ids(queries, passages)
    ingest_passages(passages, store, chunker)
    chunks_per_passage = Counter(
        {p.passage_id: len(chunker(p.text, p.passage_id)) for p in passages}
    )
    return evaluate(
        queries,
        lambda query, n: retrieve(query, k=n, store=store),
        k=k,
        depth=depth,
        chunks_per_passage=chunks_per_passage,
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Evaluate retrieval with hit@k and MRR.")
    parser.add_argument("--queries", type=Path, default=DEFAULT_QUERIES)
    parser.add_argument("--passages-dir", type=Path, default=DEFAULT_PASSAGES_DIR)
    parser.add_argument("--k", type=int, default=DEFAULT_K)
    parser.add_argument("--depth", type=int, default=DEFAULT_DEPTH)
    parser.add_argument("--min-words", type=int, default=50)
    parser.add_argument("--max-words", type=int, default=250)
    parser.add_argument("--overlap-words", type=int, default=20)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)

    # Validate every input before the (slow) model is loaded.
    try:
        query_set = load_query_set(args.queries)
        loaded = load_passages(args.passages_dir)
        check_passage_ids(query_set.queries, loaded.valid)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    chunker = partial(
        chunk_passage,
        min_words=args.min_words,
        max_words=args.max_words,
        overlap_words=args.overlap_words,
    )
    embedder = get_embedder()
    client = chromadb.EphemeralClient(settings=ChromaSettings(anonymized_telemetry=False))
    store = ChunkStore(client, embedder)

    try:
        report = run_evaluation(
            query_set.queries, loaded.valid, store, chunker, k=args.k, depth=args.depth
        )
    except ValueError as exc:
        print(f"error: {exc}")
        return INPUT_ERROR

    print(
        f"{len(loaded.valid)} passages, chunks of {args.min_words}-{args.max_words} words "
        f"(overlap {args.overlap_words}), model {embedder.model_name}"
    )
    if query_set.note:
        print(f"Note: {query_set.note}")
    print(report.format())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
