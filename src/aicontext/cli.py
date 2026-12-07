"""Command-line interface for experimental `.aic` files."""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
import uuid
from pathlib import Path

from . import (
    AICFormatError,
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
from .handoff import write_handoff


def _json_default(value: object) -> object:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    raise TypeError(f"cannot render {type(value).__name__}")


def _detect_project(root: Path) -> tuple[str, str | None, str | None]:
    """Read common manifests for a project name, short purpose, and language."""
    def description(value: object) -> str | None:
        return value if isinstance(value, str) and value.strip() else None

    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
            if project.get("name"):
                return str(project["name"]), description(project.get("description")), "Python"
        except (OSError, UnicodeError, tomllib.TOMLDecodeError, AttributeError):
            pass
    package_json = root / "package.json"
    if package_json.is_file():
        try:
            project = json.loads(package_json.read_text(encoding="utf-8"))
            if project.get("name"):
                return str(project["name"]), description(project.get("description")), "JavaScript/TypeScript"
        except (OSError, UnicodeError, json.JSONDecodeError, AttributeError):
            pass
    cargo = root / "Cargo.toml"
    if cargo.is_file():
        try:
            project = tomllib.loads(cargo.read_text(encoding="utf-8")).get("package", {})
            if project.get("name"):
                return str(project["name"]), description(project.get("description")), "Rust"
        except (OSError, UnicodeError, tomllib.TOMLDecodeError, AttributeError):
            pass
    go_mod = root / "go.mod"
    if go_mod.is_file():
        try:
            match = re.search(r"(?m)^\s*module\s+([^\s]+)", go_mod.read_text(encoding="utf-8"))
            if match:
                return match.group(1).rstrip("/").split("/")[-1], None, "Go"
        except (OSError, UnicodeError):
            pass
    return root.name or "project", None, None


def _project_stem(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip(".-_").lower() or "project"


def _markdown_snapshot(path: str, output: str | None) -> Path:
    result = open_file(path)
    target = Path(output) if output else Path(f"{path}.md")
    lines = [
        "![aiContext logo](assets/aicontext-logo.png)",
        "",
        f"# {Path(path).stem} memory reference",
        "",
        "> HUMAN REFERENCE ONLY. Do not use this Markdown file as AI context for understanding or",
        "> changing the codebase. For AI work, read the binary `.aic` through compatible tools and",
        "> inspect the repository source. Use this snapshot only for human review before updating `.aic`.",
        "",
        "## File details",
        "",
        f"- Source: `{result.path.name}`",
        f"- Project ID: `{result.project_id}`",
        f"- Generation: {result.generation}",
        f"- Sections: {len(result.sections)}",
        "",
    ]
    names = {int(item): item.name.replace("_", " ").title() for item in SectionType}
    for section in result.sections:
        name = names.get(int(section.section_type), f"Unknown section type {section.section_type}")
        body = json.dumps(section.value, indent=2, ensure_ascii=False, default=_json_default)
        fence_size = max(3, max((len(run) for run in re.findall(r"`+", body)), default=0) + 1)
        fence = "`" * fence_size
        lines.extend(
            [
                f"## {name}",
                "",
                f"- Section ID: `{section.section_id}`",
                f"- Revision: {section.revision}",
                "",
                f"{fence}json",
                body,
                fence,
                "",
            ]
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aic", description="Create and inspect experimental aiContext files")
    commands = parser.add_subparsers(dest="command", required=True)
    init_parser = commands.add_parser("init", help="create a project-named .aic memory file")
    init_parser.add_argument("path", nargs="?", help="optional output path; omit for automatic project naming")
    init_parser.add_argument("--root", default=".", help="project directory used when path is omitted")
    init_parser.add_argument("--project-id", type=uuid.UUID)
    init_parser.add_argument("--name", help="override the detected project name")
    init_parser.add_argument("--max-entries", type=int, default=10_000)
    show_parser = commands.add_parser("show", help="show metadata and section contents")
    show_parser.add_argument("path")
    show_parser.add_argument("--type", type=int, help="only show the selected section type")
    show_parser.add_argument("--id", type=uuid.UUID, help="read one section by ID")
    query_parser = commands.add_parser("query", help="read a focused memory view without decoding unrelated sections")
    query_parser.add_argument("path")
    query_parser.add_argument("view", choices=("prompt", "architecture", "open-tasks"))
    export_parser = commands.add_parser("export-md", help="write a readable Markdown snapshot")
    export_parser.add_argument("path", help="source .aic file")
    export_parser.add_argument("--output", help="output path; defaults to <source>.md")
    validate_parser = commands.add_parser("validate", help="validate the complete active generation")
    validate_parser.add_argument("path")
    validate_parser.add_argument("--recover", action="store_true", help="scan for the newest valid committed footer")
    put_parser = commands.add_parser("put", help="add or replace one section from JSON")
    put_parser.add_argument("path")
    put_parser.add_argument("type", type=int)
    put_parser.add_argument("json_value", help="section value as JSON")
    put_parser.add_argument("--id", type=uuid.UUID, help="section ID; generate one if omitted")
    put_parser.add_argument("--expected-generation", type=int, required=True)
    remove_parser = commands.add_parser("remove", help="remove a section by ID")
    remove_parser.add_argument("path")
    remove_parser.add_argument("id", type=uuid.UUID)
    remove_parser.add_argument("--expected-generation", type=int, required=True)
    history_parser = commands.add_parser("history", help="list committed generations")
    history_parser.add_argument("path")
    restore_parser = commands.add_parser("restore", help="restore an earlier generation as a new one")
    restore_parser.add_argument("path")
    restore_parser.add_argument("generation", type=int)
    restore_parser.add_argument("--expected-generation", type=int, required=True)
    map_parser = commands.add_parser("map", help="refresh the repository file map in `.aic`")
    map_parser.add_argument("path", help="project .aic file")
    map_parser.add_argument("--root", help="repository root; defaults to the .aic file's folder")
    map_parser.add_argument("--max-entries", type=int, default=10_000)
    handoff_parser = commands.add_parser("handoff", help="generate or refresh an AI project handoff")
    handoff_parser.add_argument("--root", default=".", help="repository root (default: current directory)")
    handoff_parser.add_argument("--output", default="AI_CONTEXT.md", help="output path relative to root")
    handoff_parser.add_argument("--aic", help="memory file; defaults to <root>/aiContext.aic")
    handoff_parser.add_argument("--exclude", action="append", default=[], metavar="PATTERN",
                                help="additional ignore glob; repeat to add patterns")
    task_parser = commands.add_parser("task", help="track the latest prompt and its progress")
    task_commands = task_parser.add_subparsers(dest="task_command", required=True)
    task_start_parser = task_commands.add_parser("start", help="store a prompt and refresh the project map")
    task_start_parser.add_argument("path")
    task_start_parser.add_argument("--prompt", required=True, help="exact user prompt for this project task")
    task_start_parser.add_argument("--root", help="repository root; defaults to the .aic file's folder")
    task_start_parser.add_argument("--max-entries", type=int, default=10_000)
    task_progress_parser = task_commands.add_parser("progress", help="update reported completion percent")
    task_progress_parser.add_argument("path")
    task_progress_parser.add_argument("percent", type=int)
    task_progress_parser.add_argument("--note", help="short progress note")
    task_progress_parser.add_argument(
        "--status", choices=("running", "paused", "failed", "completed")
    )
    task_show_parser = task_commands.add_parser("show", help="show the last prompt and its status")
    task_show_parser.add_argument("path")
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            if args.path is None:
                root = Path(args.root).resolve()
                if not root.is_dir():
                    raise AICFormatError(f"project root is not a directory: {root}")
                detected_name, purpose, language = _detect_project(root)
                project_name = args.name or detected_name
                existing = sorted((item for item in root.glob("*.aic") if item.is_file()),
                                  key=lambda item: item.name.casefold())
                if len(existing) == 1:
                    current = open_file(existing[0])
                    print(json.dumps({"path": str(current.path), "project_id": str(current.project_id),
                                      "generation": current.generation, "existing": True}))
                    return 0
                if len(existing) > 1:
                    raise AICFormatError("multiple .aic files already exist; specify an output path")
                target = root / f"{_project_stem(project_name)}.aic"
                profile = {"name": project_name}
                if purpose:
                    profile["purpose"] = purpose
                if language:
                    profile["primary_language"] = language
                sections = [
                    Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, profile),
                    Section(uuid.uuid4(), SectionType.CODE_MAP,
                            build_file_map(root, max_entries=args.max_entries)),
                ]
            else:
                target = Path(args.path)
                if target.exists():
                    raise AICFormatError(f"{target} already exists; refusing to overwrite")
                sections = (
                    (Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": args.name}),)
                    if args.name else ()
                )
            if target.exists():
                raise AICFormatError(f"{target} already exists; refusing to overwrite")
            result = create_file(target, sections, project_id=args.project_id)
            print(json.dumps({"path": str(result.path), "project_id": str(result.project_id),
                              "generation": result.generation, "existing": False}))
            return 0
        if args.command == "put":
            section = Section(args.id or uuid.uuid4(), args.type, json.loads(args.json_value))
            result = update_file(args.path, upsert=[section], expected_generation=args.expected_generation)
            print(f"updated: generation {result.generation}")
            return 0
        if args.command == "remove":
            result = update_file(args.path, remove=[args.id], expected_generation=args.expected_generation)
            print(f"updated: generation {result.generation}")
            return 0
        if args.command == "history":
            print(json.dumps([{"generation": item.generation, "sections": len(item.sections)} for item in history(args.path)], indent=2))
            return 0
        if args.command == "restore":
            result = restore_file(args.path, args.generation, expected_generation=args.expected_generation)
            print(f"restored as generation {result.generation}")
            return 0
        if args.command == "export-md":
            output = _markdown_snapshot(args.path, args.output)
            print(f"exported: {output}")
            return 0
        if args.command == "map":
            result = refresh_file_map(args.path, root=args.root, max_entries=args.max_entries)
            section = result.get_sections(SectionType.CODE_MAP)[0]
            print(
                json.dumps(
                    {
                        "generation": result.generation,
                        "files": section.value["file_count"],
                        "directories": section.value["directory_count"],
                        "truncated": section.value["truncated"],
                    }
                )
            )
            return 0
        if args.command == "handoff":
            target, changed = write_handoff(
                args.root, output=args.output, aic_path=args.aic, excludes=args.exclude
            )
            print(json.dumps({"path": str(target), "changed": changed}))
            return 0
        if args.command == "task":
            if args.task_command == "start":
                result = start_task(
                    args.path,
                    args.prompt,
                    root=args.root,
                    max_entries=args.max_entries,
                )
                task = get_task_status(args.path)
                tree = result.get_sections(SectionType.CODE_MAP)[0].value
                print(
                    json.dumps(
                        {
                            "generation": result.generation,
                            "status": task["status"],
                            "progress_percent": task["progress_percent"],
                            "files": tree["file_count"],
                            "directories": tree["directory_count"],
                        }
                    )
                )
                return 0
            if args.task_command == "progress":
                result = update_task_progress(
                    args.path,
                    args.percent,
                    note=args.note,
                    status=args.status,
                )
                task = get_task_status(args.path)
                print(
                    json.dumps(
                        {
                            "generation": result.generation,
                            "status": task["status"],
                            "progress_percent": task["progress_percent"],
                        }
                    )
                )
                return 0
            task = get_task_status(args.path)
            if task is None:
                print("no task is currently stored", file=sys.stderr)
                return 1
            print(json.dumps(task, indent=2, ensure_ascii=False))
            return 0
        if args.command == "query":
            if args.view == "prompt":
                section = read_prompt(args.path)
                values = [] if section is None else [section]
            elif args.view == "architecture":
                values = read_architecture(args.path)
            else:
                values = read_open_tasks(args.path)
            print(json.dumps({"view": args.view, "sections": [
                {"id": str(section.section_id), "type": section.section_type, "value": section.value}
                for section in values
            ]}, indent=2, default=_json_default))
            return 0
        if args.command == "show":
            index = open_index(args.path)
            selected = index.read_sections(section_type=args.type, section_id=args.id)
            print(json.dumps({
                "path": str(index.path), "project_id": str(index.project_id),
                "generation": index.generation,
                "sections": [{"id": str(section.section_id), "type": section.section_type,
                              "revision": section.revision, "codec": section.codec, "value": section.value}
                             for section in selected],
            }, indent=2, default=_json_default))
            return 0
        result = open_file(args.path, recover=getattr(args, "recover", False))
        if args.command == "validate":
            print(f"valid: generation {result.generation}, {len(result.sections)} section(s)")
            return 0
        selected = result.get_sections(args.type)
        print(
            json.dumps(
                {
                    "path": str(result.path),
                    "project_id": str(result.project_id),
                    "generation": result.generation,
                    "sections": [
                        {
                            "id": str(section.section_id),
                            "type": section.section_type,
                            "revision": section.revision,
                            "codec": section.codec,
                            "value": section.value,
                        }
                        for section in selected
                    ],
                },
                indent=2,
                default=_json_default,
            )
        )
        return 0
    except (AICFormatError, OSError, ValueError) as exc:
        print(f"aic: error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
