"""Load raw JSON data files and validate them against the schemas.

Invalid files are reported (file + field + message) and skipped; valid ones are
kept, so one broken file never blocks the whole ingest.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

from ielts_coach.schemas import (
    ListeningItem,
    Passage,
    SpeakingPrompt,
    VocabEntry,
    WritingPrompt,
)

ModelT = TypeVar("ModelT", bound=BaseModel)


@dataclass(frozen=True)
class FieldError:
    """One problem found in one file."""

    file: str
    field: str  # dotted path such as "questions.0.type", or "<json>" / "<root>"
    message: str


@dataclass(frozen=True)
class ValidationReport(Generic[ModelT]):
    """Result of validating a directory: the valid items and every error found."""

    valid: tuple[ModelT, ...]
    errors: tuple[FieldError, ...]
    files_checked: int

    @property
    def is_ok(self) -> bool:
        return not self.errors

    def format(self) -> str:
        """Human-readable summary, one line per error."""
        bad_files = len({error.file for error in self.errors})
        lines = [
            f"{self.files_checked} file(s) checked: {len(self.valid)} valid item(s), "
            f"{bad_files} file(s) with errors"
        ]
        for error in self.errors:
            lines.append(f"  {error.file} -> {error.field}: {error.message}")
        return "\n".join(lines)


def load_passages(directory: Path) -> ValidationReport[Passage]:
    """Validate every ``*.json`` passage file in ``directory``."""
    return _load_directory(directory, Passage, id_field="passage_id")


def load_vocab(directory: Path) -> ValidationReport[VocabEntry]:
    """Validate every ``*.json`` vocab file in ``directory`` (object or list of objects)."""
    return _load_directory(directory, VocabEntry, id_field="vocab_id")


def load_listening(directory: Path) -> ValidationReport[ListeningItem]:
    """Validate every ``*.json`` listening item in ``directory``."""
    return _load_directory(directory, ListeningItem, id_field="listening_id")


def load_writing_prompts(directory: Path) -> ValidationReport[WritingPrompt]:
    """Validate every ``*.json`` Writing prompt file (object or list) in ``directory``."""
    return _load_directory(directory, WritingPrompt, id_field="prompt_id")


def load_speaking_prompts(directory: Path) -> ValidationReport[SpeakingPrompt]:
    """Validate every ``*.json`` Speaking prompt file (object or list) in ``directory``."""
    return _load_directory(directory, SpeakingPrompt, id_field="prompt_id")


def _field_path(prefix: str, loc: Sequence[int | str]) -> str:
    path = ".".join(str(part) for part in loc)
    if prefix and path:
        return f"{prefix}.{path}"
    return prefix or path or "<root>"


def _load_directory(
    directory: Path, model: type[ModelT], id_field: str
) -> ValidationReport[ModelT]:
    if not directory.is_dir():
        raise FileNotFoundError(f"data directory not found: {directory}")

    valid: list[ModelT] = []
    errors: list[FieldError] = []
    first_seen_in: dict[str, str] = {}  # id -> file name, to report duplicates across files
    files = sorted(directory.glob("*.json"))

    for path in files:
        try:
            # utf-8-sig also accepts a leading BOM, which many Windows tools add.
            raw = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as exc:
            message = f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}"
            errors.append(FieldError(path.name, "<json>", message))
            continue
        except UnicodeDecodeError as exc:
            errors.append(FieldError(path.name, "<encoding>", f"file is not UTF-8: {exc}"))
            continue

        # A file may hold one object or a list of objects (handy for vocab).
        is_list = isinstance(raw, list)
        items = raw if is_list else [raw]

        for index, item in enumerate(items):
            prefix = f"[{index}]" if is_list else ""
            try:
                obj = model.model_validate(item)
            except ValidationError as exc:
                for err in exc.errors():
                    errors.append(
                        FieldError(path.name, _field_path(prefix, err["loc"]), err["msg"])
                    )
                continue

            item_id = str(getattr(obj, id_field))
            if item_id in first_seen_in:
                message = f"duplicate id {item_id!r} (first seen in {first_seen_in[item_id]})"
                errors.append(FieldError(path.name, _field_path(prefix, [id_field]), message))
                continue

            first_seen_in[item_id] = path.name
            valid.append(obj)

    return ValidationReport(valid=tuple(valid), errors=tuple(errors), files_checked=len(files))
