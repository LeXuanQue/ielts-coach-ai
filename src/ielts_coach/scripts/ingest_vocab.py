"""CLI: validate vocab JSON files, embed the entries and store them in their own Chroma collection.

Usage:
    uv run python -m ielts_coach.scripts.ingest_vocab
    uv run python -m ielts_coach.scripts.ingest_vocab --vocab-dir some/dir

Invalid files are reported and skipped; valid ones are still ingested (exit code 1 if
any file was invalid). Re-running is safe: entries with the same id are overwritten.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.config import get_settings
from ielts_coach.rag.embedding import get_embedder
from ielts_coach.rag.store import make_client
from ielts_coach.rag.vocab_store import VocabStore
from ielts_coach.validation import load_vocab


def build_store() -> VocabStore:
    """The real store: persistent Chroma at CHROMA_DIR + the MiniLM embedder."""
    settings = get_settings()
    return VocabStore(make_client(settings.chroma_dir), get_embedder())


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest vocabulary into the vector store.")
    parser.add_argument("--vocab-dir", type=Path, default=Path("data/raw/vocab"))
    args = parser.parse_args(argv)

    try:
        report = load_vocab(args.vocab_dir)
    except FileNotFoundError as exc:
        print(f"error: {exc}")
        return 2

    print(report.format())
    if not report.valid:
        print("nothing to ingest")
        return 0 if report.is_ok else 1

    written = build_store().add_entries(report.valid)
    print(f"ingested {written} vocab entr{'y' if written == 1 else 'ies'}")
    return 0 if report.is_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
