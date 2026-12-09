"""CLI: check that data, vector store, keys, cached models and API are ready for the demo.

Usage:
    uv run python -m ielts_coach.scripts.preflight
"""

import argparse
import importlib.util
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import chromadb
import httpx
from chromadb.config import Settings as ChromaSettings
from huggingface_hub import try_to_load_from_cache

from ielts_coach.config import Settings, get_settings
from ielts_coach.rag.store import PASSAGE_COLLECTION
from ielts_coach.validation import (
    load_listening,
    load_passages,
    load_speaking_prompts,
    load_vocab,
    load_writing_prompts,
)

DEFAULT_VOCAB_DIR = Path("data/raw/vocab")
DEFAULT_API_URL = "http://127.0.0.1:8000"

Status = Literal["PASS", "FAIL", "WARN"]


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single preflight check."""

    name: str
    status: Status
    detail: str
    fix: str | None = None

    def format_line(self) -> str:
        line = f"[{self.status}] {self.name}: {self.detail}"
        return f"{line} — Fix: {self.fix}" if self.fix else line


def _default_validate_data(
    passages_dir: Path, vocab_dir: Path
) -> tuple[bool, tuple[str, ...], str]:
    reports: list[tuple[str, int, bool]] = []
    passage_ids: tuple[str, ...] = ()
    try:
        passages = load_passages(passages_dir)
        passage_ids = tuple(p.passage_id for p in passages.valid)
        reports.append(("passages", len(passages.valid), passages.is_ok))

        vocab = load_vocab(vocab_dir)
        reports.append(("vocab", len(vocab.valid), vocab.is_ok))

        data_dir = passages_dir.parent
        for name, loader in (
            ("listening", load_listening),
            ("writing", load_writing_prompts),
            ("speaking", load_speaking_prompts),
        ):
            folder = data_dir / name
            if folder.is_dir():
                report = loader(folder)
                reports.append((name, len(report.valid), report.is_ok))
    except FileNotFoundError as exc:
        return False, passage_ids, str(exc)

    all_ok = all(ok for _, _, ok in reports)
    if all_ok:
        summary = ", ".join(f"{count} {name}" for name, count, _ in reports)
        return True, passage_ids, summary

    bad = [name for name, _, ok in reports if not ok]
    return False, passage_ids, f"errors in {', '.join(bad)}"


def _default_chroma_passage_ids(chroma_dir: Path) -> set[str] | None:
    if not chroma_dir.is_dir():
        return None
    try:
        client = chromadb.PersistentClient(
            path=str(chroma_dir), settings=ChromaSettings(anonymized_telemetry=False)
        )
        collection = client.get_collection(PASSAGE_COLLECTION)
        result = collection.get(include=["metadatas"])
    except Exception:  # noqa: BLE001 - missing or unreadable collection counts as missing
        return None
    metadatas = result["metadatas"] or []
    return {str(meta["passage_id"]) for meta in metadatas if meta and "passage_id" in meta}


def _default_is_hf_model_cached(repo_id: str, filename: str) -> bool:
    local_dir = Path(repo_id)
    if local_dir.is_dir():
        return (local_dir / filename).is_file()
    try:
        cached = try_to_load_from_cache(repo_id=repo_id, filename=filename)
    except Exception:  # noqa: BLE001 - missing cache directory counts as not cached
        return False
    return isinstance(cached, str)


def _default_is_faster_whisper_installed() -> bool:
    return importlib.util.find_spec("faster_whisper") is not None


def _default_check_api(api_url: str) -> tuple[bool, str]:
    url = f"{api_url.rstrip('/')}/health"
    try:
        with httpx.Client(timeout=2.0, trust_env=False) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        return False, str(exc)
    if response.status_code == 200:
        return True, "200 ok"
    return False, f"HTTP {response.status_code}"


@dataclass(frozen=True)
class Probes:
    """External environment probes, injected by tests so preflight runs without models or API."""

    validate_data: Callable[[Path, Path], tuple[bool, tuple[str, ...], str]] = (
        _default_validate_data
    )
    chroma_passage_ids: Callable[[Path], set[str] | None] = _default_chroma_passage_ids
    is_hf_model_cached: Callable[[str, str], bool] = _default_is_hf_model_cached
    is_faster_whisper_installed: Callable[[], bool] = _default_is_faster_whisper_installed
    check_api: Callable[[str], tuple[bool, str]] = _default_check_api


def whisper_repo_id(model_size: str) -> str:
    """Map a faster-whisper size such as ``base.en`` to its Hugging Face repo id."""
    if "/" in model_size or Path(model_size).is_dir():
        return model_size
    return f"Systran/faster-whisper-{model_size}"


def _check_chroma(
    chroma_dir: Path, expected_ids: tuple[str, ...], probe: Callable[[Path], set[str] | None]
) -> CheckResult:
    stored_ids = probe(chroma_dir)
    fix = "uv run python -m ielts_coach.scripts.ingest"
    if stored_ids is None:
        return CheckResult("chroma", "FAIL", f"collection '{PASSAGE_COLLECTION}' not found", fix)
    missing = sorted(set(expected_ids) - stored_ids)
    if missing:
        return CheckResult(
            "chroma", "FAIL", f"missing chunks for passage(s): {', '.join(missing)}", fix
        )
    if not expected_ids and not stored_ids:
        return CheckResult("chroma", "FAIL", "no passages ingested", fix)
    return CheckResult("chroma", "PASS", f"{len(stored_ids)} passage(s) indexed")


def _check_llm(settings: Settings) -> CheckResult:
    has_key = settings.anthropic_api_key is not None and bool(
        settings.anthropic_api_key.get_secret_value().strip()
    )
    key_state = "set" if has_key else "missing"
    model = settings.llm_model.strip()
    if not has_key:
        return CheckResult(
            "llm",
            "FAIL",
            f"ANTHROPIC_API_KEY is {key_state}",
            "Set ANTHROPIC_API_KEY in .env or the environment",
        )
    if not model:
        return CheckResult(
            "llm",
            "FAIL",
            f"ANTHROPIC_API_KEY is {key_state}, LLM_MODEL is empty",
            "Set LLM_MODEL in .env (for example claude-sonnet-5)",
        )
    return CheckResult("llm", "PASS", f"ANTHROPIC_API_KEY is {key_state}, LLM_MODEL={model}")


def _check_asr(settings: Settings, probes: Probes) -> CheckResult:
    if not probes.is_faster_whisper_installed():
        return CheckResult(
            "asr",
            "FAIL",
            "faster-whisper is not installed",
            "uv sync --extra speaking",
        )
    repo_id = whisper_repo_id(settings.asr_model)
    if not probes.is_hf_model_cached(repo_id, "model.bin"):
        fix = (
            'uv run python -c "from ielts_coach.speaking.asr import get_whisper; '
            f"get_whisper('{settings.asr_model}')\""
        )
        return CheckResult(
            "asr",
            "FAIL",
            f"ASR model '{settings.asr_model}' is not in the local cache",
            fix,
        )
    return CheckResult("asr", "PASS", f"faster-whisper installed, '{settings.asr_model}' cached")


def run_preflight(
    settings: Settings,
    *,
    vocab_dir: Path = DEFAULT_VOCAB_DIR,
    api_url: str = DEFAULT_API_URL,
    probes: Probes | None = None,
) -> list[CheckResult]:
    """Run all readiness checks without downloading models or exposing secret values."""
    p = probes or Probes()
    results: list[CheckResult] = []

    data_ok, passage_ids, data_summary = p.validate_data(settings.passages_dir, vocab_dir)
    if data_ok:
        results.append(CheckResult("data", "PASS", data_summary))
    else:
        results.append(
            CheckResult(
                "data", "FAIL", data_summary, "uv run python -m ielts_coach.scripts.validate_data"
            )
        )

    results.append(_check_chroma(settings.chroma_dir, passage_ids, p.chroma_passage_ids))
    results.append(_check_llm(settings))

    if p.is_hf_model_cached(settings.embedding_model, "config.json"):
        results.append(CheckResult("embedding", "PASS", f"'{settings.embedding_model}' cached"))
    else:
        results.append(
            CheckResult(
                "embedding",
                "FAIL",
                f"'{settings.embedding_model}' is not in the local cache",
                "uv run python -m ielts_coach.scripts.ingest",
            )
        )

    results.append(_check_asr(settings, p))

    api_ok, api_detail = p.check_api(api_url)
    if api_ok:
        results.append(CheckResult("api", "PASS", f"{api_url} ({api_detail})"))
    else:
        results.append(
            CheckResult(
                "api",
                "WARN",
                f"{api_url} not reachable ({api_detail})",
                "uv run uvicorn ielts_coach.api.main:app",
            )
        )

    return results


def format_report(results: Sequence[CheckResult]) -> str:
    """Format one check per line."""
    return "\n".join(result.format_line() for result in results)


def exit_code(results: Sequence[CheckResult]) -> int:
    """Return 1 if any check failed, 0 otherwise (WARN does not fail)."""
    return 1 if any(result.status == "FAIL" for result in results) else 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="preflight",
        description="Check that data, ChromaDB, API keys, cached models and API are demo-ready.",
    )
    parser.add_argument("--vocab-dir", type=Path, default=DEFAULT_VOCAB_DIR)
    parser.add_argument("--api-url", type=str, default=DEFAULT_API_URL)
    return parser


def main(argv: Sequence[str] | None = None, *, probes: Probes | None = None) -> int:
    args = _build_parser().parse_args(argv)
    results = run_preflight(
        get_settings(), vocab_dir=args.vocab_dir, api_url=args.api_url, probes=probes
    )
    print(format_report(results))
    return exit_code(results)


if __name__ == "__main__":
    raise SystemExit(main())
