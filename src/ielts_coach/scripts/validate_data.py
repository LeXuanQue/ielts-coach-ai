"""CLI: check raw content JSON files (passages, vocab, listening, writing, speaking).

Usage:
    uv run python -m ielts_coach.scripts.validate_data
    uv run python -m ielts_coach.scripts.validate_data --passages-dir some/dir

Exit code is 1 if any file is invalid, so it can be used in CI or a pre-commit hook.
"""

import argparse
from collections.abc import Sequence
from pathlib import Path

from ielts_coach.validation import (
    load_listening,
    load_passages,
    load_speaking_prompts,
    load_vocab,
    load_writing_prompts,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate raw IELTS data files.")
    parser.add_argument("--passages-dir", type=Path, default=Path("data/raw/passages"))
    parser.add_argument("--vocab-dir", type=Path, default=Path("data/raw/vocab"))
    args = parser.parse_args(argv)

    passages = load_passages(args.passages_dir)
    vocab = load_vocab(args.vocab_dir)

    print(f"[passages] {passages.format()}")
    print(f"[vocab] {vocab.format()}")
    ok = passages.is_ok and vocab.is_ok

    # listening / writing / speaking live next to the passages folder; skipped if absent.
    data_dir = args.passages_dir.parent
    for name, loader in (
        ("listening", load_listening),
        ("writing", load_writing_prompts),
        ("speaking", load_speaking_prompts),
    ):
        if (data_dir / name).is_dir():
            report = loader(data_dir / name)
            print(f"[{name}] {report.format()}")
            ok = ok and report.is_ok

    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
