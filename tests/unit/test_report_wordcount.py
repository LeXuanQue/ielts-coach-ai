"""Unit tests for the report word-count script using synthetic markdown inputs."""

from pathlib import Path

import pytest

from ielts_coach.scripts import report_wordcount

SYNTHETIC_REPORT = """# Title Ignored

> Preamble ignored before section 1.

## 1. Introduction (P1, about 250 words)

One two three four five.
TODO(write): ignored line with many extra words here
- `TODO(owner)`: also ignored

<!--
Multi-line comment ignored completely.
Even multiple sentences inside comment.
-->

## 2. Related work (P2, about 500 words)

Alpha beta gamma. <!-- inline comment ignored --> Delta epsilon.

| App | Notes |
|---|---|
| SampleApp | table cell words |

## 3. Methodology (P3, about 750 words)

```mermaid
flowchart LR
    A[Ignored code block] --> B[Also ignored]
```

Method prose words here.

## 4. Implementation and results (P4, about 750 words)

Results text one two.

## 5. Evaluation and conclusion (P5, about 250 words)

Conclusion words only.

## References

Reference entries should never be counted even with prose words.
"""


def test_counts_sections_skipping_non_prose_and_tracks_table_total() -> None:
    report = report_wordcount.count_report_words(SYNTHETIC_REPORT)

    assert [s.section for s in report.sections] == [1, 2, 3, 4, 5]
    assert [s.budget for s in report.sections] == [250, 500, 750, 750, 250]
    assert [s.prose_words for s in report.sections] == [5, 5, 4, 4, 3]
    assert report.prose_total == 21
    # Table adds: App, Notes, SampleApp, table, cell, words -> 6 words (separator skipped)
    assert report.total_with_tables == 27
    assert report.total_budget == 2500


def test_cli_prints_budgets_and_both_totals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    md_path = tmp_path / "sample_report.md"
    md_path.write_text(SYNTHETIC_REPORT, encoding="utf-8")

    code = report_wordcount.main(["--file", str(md_path)])

    assert code == 0
    out = capsys.readouterr().out
    assert "250" in out
    assert "500" in out
    assert "750" in out
    assert "2500" in out
    assert "21" in out
    assert "27" in out


def test_missing_file_returns_non_zero(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = report_wordcount.main(["--file", str(tmp_path / "missing.md")])

    assert code == 2
    assert "error:" in capsys.readouterr().out
