"""Experimental aiContext core.

The on-disk layout is provisional and may change before a stable specification release.
"""

from .format import (
    AICFile,
    AICFormatError,
    AICIndex,
    Section,
    SectionType,
    create_file,
    history,
    open_file,
    open_index,
    read_architecture,
    read_open_tasks,
    read_prompt,
    read_sections,
    restore_file,
    update_file,
)
from .tracking import build_file_map, get_task_status, refresh_file_map, start_task, update_task_progress
from .handoff import render_handoff, write_handoff

__all__ = [
    "AICFile",
    "AICFormatError",
    "AICIndex",
    "Section",
    "SectionType",
    "create_file",
    "build_file_map",
    "get_task_status",
    "history",
    "render_handoff",
    "open_file",
    "open_index",
    "read_architecture",
    "read_open_tasks",
    "read_prompt",
    "read_sections",
    "refresh_file_map",
    "restore_file",
    "update_file",
    "start_task",
    "update_task_progress",
    "write_handoff",
]

__version__ = "0.1.0"
