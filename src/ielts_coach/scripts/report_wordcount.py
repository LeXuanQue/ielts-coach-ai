"""CLI: count prose words per section of docs/REPORT.md against its 2500-word budget.

Usage:
    uv run python -m ielts_coach.scripts.report_wordcount
    uv run python -m ielts_coach.scripts.report_wordcount --file docs/REPORT.md
"""

import argparse
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REPORT = Path("docs/REPORT.md")
TOTAL_BUDGET = 2500
INPUT_ERROR = 2

SECTION_SPECS: tuple[tuple[int, str, int], ...] = (
    (1, "Introduction", 250),
    (2, "Related work", 500),
    (3, "Methodology", 750),
    (4, "Implementation and results", 750),
    (5, "Evaluation and conclusion", 250),
)

_SECTION_HEADING_RE = re.compile(r"^##\s+([1-5])\b")
_TOP_HEADING_RE = re.compile(r"^##\s+")
_ANY_HEADING_RE = re.compile(r"^#{1,6}\s+")
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
_TODO_RE = re.compile(r"\bTODO\s*\([^)]*\)")
_TABLE_SEP_RE = re.compile(r"^\|?[\s:|-]+\|[\s:|-]*$")
_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


@dataclass(frozen=True)
class SectionWordCount:
    """Prose and table-cell word counts for a single report section."""

    section: int
    title: str
    budget: int
    prose_words: int
    table_words: int

    @property
    def with_tables(self) -> int:
        return self.prose_words + self.table_words


@dataclass(frozen=True)
class ReportWordCount:
    """Word counts across Sections 1 to 5 and the overall 2500-word budget."""

    sections: tuple[SectionWordCount, ...]
    total_budget: int = TOTAL_BUDGET

    @property
    def prose_total(self) -> int:
        return sum(s.prose_words for s in self.sections)

    @property
    def table_total(self) -> int:
        return sum(s.table_words for s in self.sections)

    @property
    def total_with_tables(self) -> int:
        return self.prose_total + self.table_total

    def format_summary(self) -> str:
        """Render a markdown table of section budgets plus prose and table totals."""
        lines = [
            "| Section | Prose words | Budget | Remaining | With tables |",
            "|---|---|---|---|---|",
        ]
        for s in self.sections:
            lines.append(
                f"| {s.section}. {s.title} | {s.prose_words} | {s.budget} "
                f"| {s.budget - s.prose_words:+d} | {s.with_tables} |"
            )
        lines.extend(
            [
                "",
                f"Prose total: {self.prose_total} / {self.total_budget} "
                f"({self.total_budget - self.prose_total:+d} remaining)",
                f"Total including table cells: {self.total_with_tables} / {self.total_budget} "
                f"(+{self.table_total} table words)",
            ]
        )
        return "\n".join(lines)


def _strip_html_comment(line: str, in_comment: bool) -> tuple[str, bool]:
    """Strip inline and multi-line HTML comments from one non-code line."""
    out: list[str] = []
    pos = 0
    while pos < len(line):
        if in_comment:
            end = line.find("-->", pos)
            if end == -1:
                return "".join(out), True
            pos = end + 3
            in_comment = False
        else:
            start = line.find("<!--", pos)
            if start == -1:
                out.append(line[pos:])
                break
            out.append(line[pos:start])
            pos = start + 4
            in_comment = True
    return "".join(out), in_comment


def _count_tokens(text: str) -> int:
    cleaned = _LINK_RE.sub(r"\1", text)
    return len(_WORD_RE.findall(cleaned))


def _is_table_row(stripped: str) -> bool:
    return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2


def count_report_words(markdown: str) -> ReportWordCount:
    """Count prose words per section (1..5), skipping code, comments, TODOs, and References."""
    prose_counts = {num: 0 for num, _, _ in SECTION_SPECS}
    table_counts = {num: 0 for num, _, _ in SECTION_SPECS}

    current_section: int | None = None
    in_fence_char = ""
    in_comment = False

    for raw_line in markdown.splitlines():
        stripped_indent = raw_line.lstrip()

        if in_fence_char:
            if stripped_indent.startswith(in_fence_char):
                in_fence_char = ""
            continue

        fence_match = _FENCE_RE.match(stripped_indent)
        if fence_match and not in_comment:
            in_fence_char = fence_match.group(1)[0] * 3
            continue

        visible, in_comment = _strip_html_comment(raw_line, in_comment)
        stripped = visible.strip()
        if not stripped:
            continue

        if _ANY_HEADING_RE.match(stripped):
            section_match = _SECTION_HEADING_RE.match(stripped)
            if section_match:
                current_section = int(section_match.group(1))
            elif _TOP_HEADING_RE.match(stripped):
                current_section = None
            continue

        if current_section is None or _TODO_RE.search(stripped):
            continue

        if _is_table_row(stripped):
            if not _TABLE_SEP_RE.match(stripped):
                table_counts[current_section] += _count_tokens(stripped.replace("|", " "))
            continue

        prose_counts[current_section] += _count_tokens(stripped)

    sections = tuple(
        SectionWordCount(
            section=num,
            title=title,
            budget=budget,
            prose_words=prose_counts[num],
            table_words=table_counts[num],
        )
        for num, title, budget in SECTION_SPECS
    )
    return ReportWordCount(sections=sections)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Count prose words in Sections 1-5 of the report against their budgets "
            "(250/500/750/750/250, total 2500), plus a second total including table cells."
        )
    )
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_REPORT,
        help=f"Path to report markdown file (default: {DEFAULT_REPORT}).",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if not args.file.is_file():
        print(f"error: file not found: {args.file}")
        return INPUT_ERROR

    text = args.file.read_text(encoding="utf-8-sig")
    print(count_report_words(text).format_summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
