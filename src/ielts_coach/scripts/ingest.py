"""CLI: validate passage JSON files, chunk them, embed the chunks and store them in Chroma.

Usage:
    uv run python -m ielts_coach.scripts.ingest
    uv run python -m ielts_coach.scripts.ingest --passages-dir some/dir

Invalid files are reported and skipped; valid ones are still ingested (exit code 1 if
any file was invalid). Re-running is safe: each passage's old chunks are replaced.
"""

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from ielts_coach.config import get_settings
from ielts_coach.rag.chunking import chunk_passage
from ielts_coach.rag.embedding import get_embedder
from ielts_coach.rag.store import ChunkStore, make_client
from ielts_coach.schemas import Chunk, Passage
from ielts_coach.validation import load_passages

Chunker = Callable[[str, str], list[Chunk]]


@dataclass(frozen=True)
class IngestSummary:
    passages: int
    chunks: int


def ingest_passages(
    passages: Sequence[Passage], store: ChunkStore, chunker: Chunker
) -> IngestSummary:
    """Chunk every passage and (re)write its chunks to ``store``."""
    total_chunks = 0
    for passage in passages:
        # Chunk first: if the chunker fails, the passage's existing chunks stay untouched.
        chunks = chunker(passage.text, passage.passage_id)
        # Delete before adding, otherwise chunks from an older, longer version would linger.
        store.delete_passage(passage.passage_id)
        total_chunks += store.add_chunks(chunks, passage)
    return IngestSummary(passages=len(passages), chunks=total_chunks)


def build_store() -> ChunkStore:
    """The real store: persistent Chroma at CHROMA_DIR + the MiniLM embedder."""
    settings = get_settings()
    return ChunkStore(make_client(settings.chroma_dir), get_embedder())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest passages into the vector store.")
    parser.add_argument("--passages-dir", type=Path, default=Path("data/raw/passages"))
    args = parser.parse_args(argv)

    try:
        report = load_passages(args.passages_dir)
    except FileNotFoundError as exc:
        print(f"error: {exc}")
        return 2

    print(report.format())
    if not report.valid:
        print("nothing to ingest")
        return 0 if report.is_ok else 1

    try:
        summary = ingest_passages(report.valid, build_store(), chunker=chunk_passage)
    except NotImplementedError:
        print(
            "chunk_passage is not implemented yet. "
            "See docs/LEARNING.md and run: "
            "uv run pytest tests/unit/test_chunking.py -m needs_rag_core"
        )
        return 1

    print(f"ingested {summary.passages} passage(s), {summary.chunks} chunk(s)")
    return 0 if report.is_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
