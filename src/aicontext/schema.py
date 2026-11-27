"""Validation rules for the v1.0 core section schemas."""

from __future__ import annotations

from datetime import datetime
from pathlib import PurePosixPath
from typing import Any


class SectionSchemaError(ValueError):
    """A decoded core section does not match its registered schema."""


def _fail(section_type: int, message: str) -> None:
    raise SectionSchemaError(f"section type {section_type}: {message}")


def _fields(
    section_type: int,
    value: Any,
    required: set[str],
    optional: set[str],
) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(section_type, "payload must be a map")
    if any(not isinstance(key, str) for key in value):
        _fail(section_type, "core payload map keys must be text")
    missing = required - value.keys()
    if missing:
        _fail(section_type, f"missing required field(s): {', '.join(sorted(missing))}")
    unknown = {key for key in value if key not in required | optional and not key.startswith("x-")}
    if unknown:
        _fail(section_type, f"unknown field(s): {', '.join(sorted(unknown))}")
    return value


def _text(section_type: int, value: Any, field: str) -> None:
    if not isinstance(value, str):
        _fail(section_type, f"{field} must be text")


def _uint(section_type: int, value: Any, field: str) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        _fail(section_type, f"{field} must be an unsigned integer")


def _text_array(section_type: int, value: Any, field: str) -> None:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        _fail(section_type, f"{field} must be an array of text")


def _record_array(
    section_type: int,
    value: Any,
    field: str,
    required: set[str],
    optional: set[str],
) -> None:
    if not isinstance(value, list):
        _fail(section_type, f"{field} must be an array")
    for item in value:
        _fields(section_type, item, required, optional)
        for key in required | optional:
            if key in item:
                _text(section_type, item[key], f"{field}.{key}")


def _timestamp(section_type: int, value: Any, field: str, *, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, str):
        _fail(section_type, f"{field} must be an ISO 8601 UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        _fail(section_type, f"{field} must be an ISO 8601 UTC timestamp")
    if parsed.tzinfo is None or parsed.utcoffset().total_seconds() != 0:
        _fail(section_type, f"{field} must use UTC")


def _code_map(section_type: int, value: dict[str, Any]) -> None:
    required = {
        "root_name", "generated_at", "entries", "file_count", "directory_count", "truncated", "max_entries"
    }
    _fields(section_type, value, required, set())
    _text(section_type, value["root_name"], "root_name")
    _timestamp(section_type, value["generated_at"], "generated_at")
    for key in ("file_count", "directory_count", "max_entries"):
        _uint(section_type, value[key], key)
    if not isinstance(value["truncated"], bool):
        _fail(section_type, "truncated must be boolean")
    entries = value["entries"]
    if not isinstance(entries, list):
        _fail(section_type, "entries must be an array")
    for entry in entries:
        _fields(section_type, entry, {"path", "kind"}, set())
        path = entry["path"]
        kind = entry["kind"]
        _text(section_type, path, "entries.path")
        if kind not in {"file", "directory"}:
            _fail(section_type, "entries.kind must be file or directory")
        if not path or "\\" in path or path.startswith("/"):
            _fail(section_type, "entries.path must be a normalized relative path")
        parsed = PurePosixPath(path.rstrip("/"))
        if any(part in {"", ".", ".."} for part in parsed.parts):
            _fail(section_type, "entries.path must not traverse outside the repository")
        if kind == "directory" and not path.endswith("/"):
            _fail(section_type, "directory paths must end with `/`")
        if kind == "file" and path.endswith("/"):
            _fail(section_type, "file paths must not end with `/`")


def validate_section_value(section_type: int, value: Any) -> None:
    """Validate known core sections; extension sections remain opaque CBOR values."""
    if section_type < 1 or section_type > 10:
        return
    if section_type == 1:
        data = _fields(
            section_type,
            value,
            {"name"},
            {"purpose", "stage", "repository_id", "repository_url", "primary_language", "frameworks", "constraints"},
        )
        for key in {"name", "purpose", "stage", "repository_id", "repository_url", "primary_language"}:
            if key in data:
                _text(section_type, data[key], key)
        for key in {"frameworks", "constraints"}:
            if key in data:
                _text_array(section_type, data[key], key)
    elif section_type == 2:
        allowed = {
            "components", "relationships", "databases", "apis", "implemented", "planned", "source_of_truth"
        }
        data = _fields(section_type, value, set(), allowed)
        if not data:
            _fail(section_type, "architecture map must contain at least one field")
        for key in ("implemented", "planned"):
            if key in data:
                _text_array(section_type, data[key], key)
        if "source_of_truth" in data:
            _text(section_type, data["source_of_truth"], "source_of_truth")
        for key, required, optional in (
            ("components", {"name"}, {"path", "purpose"}),
            ("relationships", {"source", "target", "kind"}, set()),
            ("databases", {"name", "technology"}, {"purpose"}),
            ("apis", {"name", "path"}, {"protocol"}),
        ):
            if key in data:
                _record_array(section_type, data[key], key, required, optional)
    elif section_type == 3:
        _code_map(section_type, value)
    elif section_type == 4:
        data = _fields(section_type, value, {"status"}, {"milestones", "next", "note", "generation"})
        _text(section_type, data["status"], "status")
        for key in ("next", "note"):
            if key in data:
                _text(section_type, data[key], key)
        if "milestones" in data:
            _text_array(section_type, data["milestones"], "milestones")
        if "generation" in data:
            _uint(section_type, data["generation"], "generation")
    elif section_type == 5:
        data = _fields(section_type, value, {"decisions"}, set())
        _record_array(section_type, data["decisions"], "decisions", {"id", "decision", "rationale", "status"}, {"updated_at", "supersedes", "evidence"})
    elif section_type == 6:
        data = _fields(section_type, value, {"tasks"}, set())
        _record_array(section_type, data["tasks"], "tasks", {"id", "title", "status"}, {"dependencies", "acceptance_criteria", "evidence"})
    elif section_type == 7:
        data = _fields(section_type, value, {"issues"}, set())
        _record_array(section_type, data["issues"], "issues", {"id", "title", "status"}, {"impact", "reproduction", "evidence"})
    elif section_type == 8:
        data = _fields(section_type, value, {"events"}, set())
        _record_array(section_type, data["events"], "events", {"kind", "reference", "recorded_at"}, set())
    elif section_type == 9:
        data = _fields(section_type, value, {"instructions"}, set())
        _text_array(section_type, data["instructions"], "instructions")
    elif section_type == 10:
        fields = {"prompt", "status", "progress_percent", "progress_note", "started_at", "updated_at", "completed_at"}
        data = _fields(section_type, value, fields, set())
        for key in ("prompt", "status", "progress_note"):
            _text(section_type, data[key], key)
        if not data["prompt"].strip():
            _fail(section_type, "prompt must not be empty")
        if data["status"] not in {"running", "paused", "failed", "completed"}:
            _fail(section_type, "status is not recognized")
        progress = data["progress_percent"]
        _uint(section_type, progress, "progress_percent")
        if progress > 100:
            _fail(section_type, "progress_percent must be at most 100")
        if data["status"] == "completed" and progress != 100:
            _fail(section_type, "completed task must have 100 percent progress")
        for key in ("started_at", "updated_at"):
            _timestamp(section_type, data[key], key)
        _timestamp(section_type, data["completed_at"], "completed_at", nullable=True)
