"""CLI: check raw passage and vocab JSON files before ingesting them.

Usage:
    uv run python -m ielts_coach.scripts.validate_data
    uv run python -m ielts_coach.scripts.validate_data --passages-dir some/dir

Exit code is 1 if any file is invalid, so it can be used in CI or a pre-commit hook.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.validation import load_passages, load_vocab


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate raw IELTS data files.")
    parser.add_argument("--passages-dir", type=Path, default=Path("data/raw/passages"))
    parser.add_argument("--vocab-dir", type=Path, default=Path("data/raw/vocab"))
    args = parser.parse_args(argv)

    passages = load_passages(args.passages_dir)
    vocab = load_vocab(args.vocab_dir)

    print(f"[passages] {passages.format()}")
    print(f"[vocab] {vocab.format()}")

    return 0 if passages.is_ok and vocab.is_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
