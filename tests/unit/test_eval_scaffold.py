"""Checks that eval data scaffolding protects real data and provides valid examples."""

import subprocess
from pathlib import Path

from ielts_coach.evaluation.speaking import load_speaking_samples
from ielts_coach.evaluation.writing import load_writing_essays

REPO_ROOT = Path(__file__).resolve().parents[2]


def _run_git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_real_eval_data_is_gitignored_and_retrieval_queries_stays_tracked() -> None:
    assert _run_git("check-ignore", "data/eval/writing_essays.json").returncode == 0
    assert _run_git("check-ignore", "data/eval/speaking_samples.json").returncode == 0
    assert _run_git("check-ignore", "data/eval/audio/sample.wav").returncode == 0
    assert _run_git("check-ignore", "data/eval/retrieval_queries.json").returncode != 0
    assert (
        _run_git("ls-files", "--error-unmatch", "data/eval/retrieval_queries.json").returncode == 0
    )


def test_writing_essays_example_validates_with_clear_fake_markers() -> None:
    example_path = REPO_ROOT / "data" / "eval" / "writing_essays.example.json"
    essays = load_writing_essays(example_path)

    assert len(essays) == 2
    assert all(essay.essay_id == "EXAMPLE-DO-NOT-USE" for essay in essays)


def test_speaking_samples_example_validates_with_clear_fake_markers() -> None:
    example_path = REPO_ROOT / "data" / "eval" / "speaking_samples.example.json"
    samples = load_speaking_samples(example_path)

    assert len(samples) == 2
    assert all(sample.sample_id == "EXAMPLE-DO-NOT-USE" for sample in samples)


def test_eval_readme_documents_commands_and_collection_rules() -> None:
    readme = (REPO_ROOT / "data" / "eval" / "README.md").read_text(encoding="utf-8")

    for expected in (
        "eval_writing",
        "eval_stability --all",
        "eval_asr",
        "eval_retrieval --compare",
    ):
        assert expected in readme
