"""Repository map and current-prompt tracking for `.aic` projects."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
import uuid
from typing import Any

from .format import AICFile, AICFormatError, Section, SectionType, open_file, update_file

_SKIP_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "env",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "target",
    "coverage",
}
_SKIP_SUFFIXES = {".pyc", ".pyo", ".aic", ".tmp", ".bak"}
_MAX_PROMPT_CHARS = 200_000


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def build_file_map(root: str | os.PathLike[str], *, max_entries: int = 10_000) -> dict[str, Any]:
    """Build a compact path-only tree; source contents are never read."""
    base = Path(root).resolve()
    if not base.is_dir():
        raise AICFormatError(f"repository root is not a directory: {base}")
    if max_entries < 1:
        raise AICFormatError("max_entries must be positive")

    entries: list[dict[str, str]] = []
    file_count = 0
    directory_count = 0
    truncated = False
    for current, directories, files in os.walk(base, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(
            [name for name in directories if name.casefold() not in _SKIP_DIRS],
            key=str.casefold,
        )
        for name in directories:
            full = current_path / name
            relative = full.relative_to(base).as_posix() + "/"
            if len(entries) >= max_entries:
                truncated = True
                break
            entries.append({"path": relative, "kind": "directory"})
            directory_count += 1
        if truncated:
            break

        for name in sorted(files, key=str.casefold):
            full = current_path / name
            if full.suffix.casefold() in _SKIP_SUFFIXES or name.endswith(".aic.md"):
                continue
            if len(entries) >= max_entries:
                truncated = True
                break
            entries.append({"path": full.relative_to(base).as_posix(), "kind": "file"})
            file_count += 1
        if truncated:
            break

    return {
        "root_name": base.name,
        "generated_at": _now(),
        "entries": entries,
        "file_count": file_count,
        "directory_count": directory_count,
        "truncated": truncated,
        "max_entries": max_entries,
    }


def _existing_section(file: AICFile, section_type: SectionType) -> Section | None:
    return next((item for item in file.sections if item.section_type == section_type), None)


def refresh_file_map(
    aic_path: str | os.PathLike[str],
    *,
    root: str | os.PathLike[str] | None = None,
    max_entries: int = 10_000,
) -> AICFile:
    """Refresh the stored project tree without recording source contents."""
    current = open_file(aic_path)
    base = Path(root) if root is not None else current.path.parent
    old = _existing_section(current, SectionType.CODE_MAP)
    section = Section(
        old.section_id if old else uuid.uuid4(),
        SectionType.CODE_MAP,
        build_file_map(base, max_entries=max_entries),
        revision=(old.revision + 1) if old else 1,
    )
    return update_file(
        aic_path,
        upsert=[section],
        expected_generation=current.generation,
    )


def start_task(
    aic_path: str | os.PathLike[str],
    prompt: str,
    *,
    root: str | os.PathLike[str] | None = None,
    max_entries: int = 10_000,
) -> AICFile:
    """Store the exact latest user prompt, mark it running, and refresh the file map."""
    if not prompt.strip():
        raise AICFormatError("prompt must not be empty")
    if len(prompt) > _MAX_PROMPT_CHARS:
        raise AICFormatError(f"prompt exceeds {_MAX_PROMPT_CHARS} characters")
    current = open_file(aic_path)
    base = Path(root) if root is not None else current.path.parent
    now = _now()

    map_old = _existing_section(current, SectionType.CODE_MAP)
    map_section = Section(
        map_old.section_id if map_old else uuid.uuid4(),
        SectionType.CODE_MAP,
        build_file_map(base, max_entries=max_entries),
        revision=(map_old.revision + 1) if map_old else 1,
    )
    task_old = _existing_section(current, SectionType.PROMPT_TRACKING)
    task_value = {
        "prompt": prompt,
        "status": "running",
        "progress_percent": 0,
        "progress_note": "Task started",
        "started_at": now,
        "updated_at": now,
        "completed_at": None,
    }
    task_section = Section(
        task_old.section_id if task_old else uuid.uuid4(),
        SectionType.PROMPT_TRACKING,
        task_value,
        revision=(task_old.revision + 1) if task_old else 1,
    )
    return update_file(
        aic_path,
        upsert=[map_section, task_section],
        expected_generation=current.generation,
    )


def update_task_progress(
    aic_path: str | os.PathLike[str],
    progress_percent: int,
    *,
    note: str | None = None,
    status: str | None = None,
) -> AICFile:
    """Update the reported progress for the latest stored prompt."""
    if not isinstance(progress_percent, int) or not 0 <= progress_percent <= 100:
        raise AICFormatError("progress percent must be an integer from 0 to 100")
    current = open_file(aic_path)
    old = _existing_section(current, SectionType.PROMPT_TRACKING)
    if old is None or not isinstance(old.value, dict):
        raise AICFormatError("no tracked prompt; start a task first")
    value = dict(old.value)
    new_status = status or value.get("status", "running")
    if new_status not in {"running", "paused", "failed", "completed"}:
        raise AICFormatError("status must be running, paused, failed, or completed")
    if new_status == "completed" and progress_percent != 100:
        raise AICFormatError("a completed task must have 100 percent progress")
    if progress_percent == 100:
        new_status = "completed"
    value.update(
        {
            "status": new_status,
            "progress_percent": progress_percent,
            "progress_note": note if note is not None else value.get("progress_note", ""),
            "updated_at": _now(),
            "completed_at": _now() if new_status == "completed" else None,
        }
    )
    section = Section(old.section_id, old.section_type, value, old.revision + 1, old.codec)
    return update_file(
        aic_path,
        upsert=[section],
        expected_generation=current.generation,
    )


def get_task_status(aic_path: str | os.PathLike[str]) -> dict[str, Any] | None:
    """Return the latest tracked prompt and progress, if present."""
    current = open_file(aic_path)
    section = _existing_section(current, SectionType.PROMPT_TRACKING)
    return dict(section.value) if section and isinstance(section.value, dict) else None
