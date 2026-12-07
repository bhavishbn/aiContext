"""Build a compact, evidence-linked AI handoff for a repository."""

from __future__ import annotations

import fnmatch
import os
import re
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any

from .format import SectionType, open_file
from .tracking import _SKIP_DIRS, _SKIP_SUFFIXES

_START = "<!-- aicontext:generated:start -->"
_END = "<!-- aicontext:generated:end -->"
_SECRET_NAME = re.compile(r"(^|[._-])(secret|credential|token|password|passwd|private.?key)([._-]|$)", re.I)
_SECRET_VALUE = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|client[_-]?secret|token|password|passwd|secret)"
    r"(\s*[=:]\s*)([^\s,;]+)"
)
_SENSITIVE_FILES = {".env", ".env.local", "id_rsa", "id_ed25519", "credentials"}
_SOURCE_SUFFIXES = {".py", ".pyi", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java", ".cs"}
_SKIP_NAMES = _SKIP_DIRS | {".aws", ".ssh", ".gnupg", "secrets", "credentials"}


def _patterns(path: Path) -> list[str]:
    if not path.is_file():
        return []
    return [line.strip() for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


def _nested_patterns(path: Path, prefix: str) -> list[str]:
    result = []
    for raw in _patterns(path):
        negate = raw.startswith("!")
        pattern = raw[1:] if negate else raw
        pattern = pattern.lstrip("/")
        result.append(("!" if negate else "") + f"{prefix}/{pattern}")
    return result


def _ignored(relative: str, is_dir: bool, patterns: list[str]) -> bool:
    ignored = False
    candidate = relative.rstrip("/")
    for raw in patterns:
        negate = raw.startswith("!")
        pattern = raw[1:] if negate else raw
        if not pattern:
            continue
        directory_only = pattern.endswith("/")
        pattern = pattern.strip("/")
        if directory_only and not is_dir:
            continue
        if "/" in pattern:
            matched = PurePosixPath(candidate).match(pattern) or fnmatch.fnmatchcase(candidate, pattern)
        else:
            matched = any(fnmatch.fnmatchcase(part, pattern) for part in candidate.split("/"))
        if matched:
            ignored = not negate
    return ignored


def _inventory(root: Path, extra_patterns: list[str]) -> list[str]:
    patterns = _patterns(root / ".gitignore") + _patterns(root / ".aicontextignore") + extra_patterns
    paths: list[str] = []
    for current, directories, files in os.walk(root, followlinks=False):
        base = Path(current)
        rel_base = base.relative_to(root).as_posix()
        active_patterns = list(patterns)
        if rel_base != ".":
            for depth in range(1, len(PurePosixPath(rel_base).parts) + 1):
                ancestor = PurePosixPath(*PurePosixPath(rel_base).parts[:depth]).as_posix()
                active_patterns.extend(_nested_patterns(root / ancestor / ".gitignore", ancestor))
        directories[:] = sorted(
            [name for name in directories
             if name.casefold() not in _SKIP_NAMES
             and not _ignored(f"{rel_base}/{name}".lstrip("./"), True, active_patterns)],
            key=str.casefold,
        )
        for name in sorted(files, key=str.casefold):
            rel = (base / name).relative_to(root).as_posix()
            lower = name.casefold()
            if (lower in _SENSITIVE_FILES or lower.startswith(".env")
                    or lower.endswith((".pem", ".key", ".p12", ".pfx"))
                    or "credentials" in lower or _SECRET_NAME.search(name)
                    or lower.endswith(".aic.md") or lower == "ai_context.md"
                    or (base / name).suffix.casefold() in _SKIP_SUFFIXES
                    or _ignored(rel, False, active_patterns)):
                continue
            paths.append(rel)
    return paths


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return _SECRET_VALUE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", value)
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items()
                if not _SECRET_NAME.search(str(key))}
    return value


def _line_ref(root: Path, path: str, needle: str) -> str:
    try:
        for number, line in enumerate((root / path).read_text(encoding="utf-8").splitlines(), 1):
            if needle in line:
                return f"{path}:{number}"
    except (OSError, UnicodeError):
        pass
    return path


def _memory_sections(aic_path: Path | None) -> tuple[dict[int, Any], int | None]:
    if aic_path is None or not aic_path.is_file():
        return {}, None
    current = open_file(aic_path)
    return {int(item.section_type): item.value for item in current.sections}, current.generation


def render_handoff(root: str | os.PathLike[str], *, aic_path: str | os.PathLike[str] | None = None,
                   excludes: list[str] | None = None) -> str:
    """Return a deterministic generated section; source text is never copied into it."""
    base = Path(root).resolve()
    if not base.is_dir():
        raise ValueError(f"repository root is not a directory: {base}")
    paths = _inventory(base, excludes or [])
    path_set = set(paths)
    aic = Path(aic_path).resolve() if aic_path else (base / "aiContext.aic")
    if aic.name.casefold().endswith(".aic.md"):
        raise ValueError("generated .aic.md snapshots cannot be used as memory input")
    memories, generation = _memory_sections(aic)
    profile = memories.get(int(SectionType.PROJECT_PROFILE), {})
    arch = memories.get(int(SectionType.ARCHITECTURE), {})
    state = memories.get(int(SectionType.DEVELOPMENT_STATE), {})
    decisions = memories.get(int(SectionType.DECISIONS), {}).get("decisions", [])
    guidance = memories.get(int(SectionType.AGENT_GUIDANCE), {}).get("instructions", [])
    previous_map = memories.get(int(SectionType.CODE_MAP), {})
    old_paths = {entry.get("path", "").rstrip("/") for entry in previous_map.get("entries", [])
                 if isinstance(entry, dict)}
    if isinstance(arch, dict):
        old_paths.update(
            component["path"] for component in arch.get("components", [])
            if isinstance(component, dict) and isinstance(component.get("path"), str)
        )
    stale = sorted(path for path in old_paths if path and not (base / path).exists())

    lines = [
        _START,
        "# AI Project Handoff",
        "",
        "<!-- Generated by `aic handoff`; regenerate after repository changes. -->",
        "",
        "## Mission",
        "",
        f"- **Project:** {_scrub(profile.get('name', base.name))}" +
        (f" — {_scrub(profile.get('purpose'))}" if profile.get("purpose") else ""),
        "- **Evidence:** project profile from `.aic` is remembered context; verify it against current source before relying on it.",
        "- **Repository root:** `.`",
        "",
        "## Start here",
        "",
    ]
    important = [p for p in ("AGENTS.md", "pyproject.toml", "package.json", "Cargo.toml", "go.mod",
                              "README.md", "docs/FORMAT.md", "src/aicontext/cli.py", "src/aicontext/format.py")
                 if p in path_set]
    important.extend(p for p in paths if PurePosixPath(p).name == "AGENTS.md" and p not in important)
    if not important:
        important = [p for p in paths if Path(p).suffix.casefold() in _SOURCE_SUFFIXES][:12]
    for path in important:
        lines.append(f"- `{path}` — current repository file; inspect before making related changes.")
    lines += ["", "## Build, run, and verify", ""]
    pyproject = base / "pyproject.toml"
    manifest_name = None
    if "pyproject.toml" in path_set:
        try:
            config = tomllib.loads(pyproject.read_text(encoding="utf-8"))
            manifest_name = config.get("project", {}).get("name")
            script = config.get("project", {}).get("scripts", {})
            optional = config.get("project", {}).get("optional-dependencies", {})
            test_deps = optional.get("test", [])
            test_extra = any(str(dep).casefold().startswith("pytest") for dep in test_deps)
            if script:
                command, entry = sorted(script.items())[0]
                lines.append(f"- CLI: `{command}` (entry point `{entry}`; evidence `{_line_ref(base, 'pyproject.toml', entry)}`).")
            if test_extra:
                lines.append(f"- Tests: run `python -m pip install -e \".[test]\"`, then `python -m pytest` (test configuration: `{_line_ref(base, 'pyproject.toml', 'testpaths')}`).")
            elif "pytest" in config.get("tool", {}):
                lines.append(f"- Tests: run `python -m pytest` (configuration: `{_line_ref(base, 'pyproject.toml', 'testpaths')}`).")
            if config.get("build-system"):
                lines.append(f"- Install this checkout: `python -m pip install -e .` (build backend declared in `{_line_ref(base, 'pyproject.toml', '[build-system]')}`).")
        except (OSError, UnicodeError, tomllib.TOMLDecodeError):
            lines.append("- `pyproject.toml` exists but could not be parsed; verify commands from the live project configuration.")
    lines += ["", "## Code map", ""]
    if paths:
        for path in paths[:80]:
            lines.append(f"- `{path}`")
        if len(paths) > 80:
            lines.append(f"- … {len(paths) - 80} additional files omitted; use repository search for a focused view.")
    else:
        lines.append("- No visible files found under the active ignore rules.")
    lines += ["", "## Remembered project context", "",
              f"- Source: `.aic` generation {generation}" if generation else "- No `.aic` memory file was found.",
              "- Treat these notes as remembered context; verify relevant claims in current source."]
    if manifest_name and profile.get("name") and str(profile["name"]).casefold() != str(manifest_name).casefold():
        lines.append(
            f"- **Conflict to resolve:** `.aic` profile names `{_scrub(profile['name'])}`, "
            f"while `pyproject.toml` names `{manifest_name}` ({_line_ref(base, 'pyproject.toml', 'name')}). "
            "Verify the repository identity before relying on either value."
        )
    remembered = []
    if isinstance(arch, dict):
        remembered.extend(arch.get("implemented", []))
        remembered.extend(arch.get("planned", []))
        for component in arch.get("components", []):
            if isinstance(component, dict):
                remembered.append(" — ".join(str(component.get(k, "")) for k in ("name", "purpose") if component.get(k)))
        for relationship in arch.get("relationships", []):
            if isinstance(relationship, dict):
                remembered.append(
                    f"Relationship: {relationship.get('source', '?')} "
                    f"{relationship.get('kind', '?')} {relationship.get('target', '?')}"
                )
        for api in arch.get("apis", []):
            if isinstance(api, dict):
                remembered.append(f"API {api.get('name', '?')} at {api.get('path', '?')}")
    remembered.extend(profile.get("constraints", []))
    if state.get("status"):
        remembered.append(f"Development state: {state['status']}")
    if state.get("next"):
        remembered.append(f"Next: {state['next']}")
    task = memories.get(int(SectionType.PROMPT_TRACKING), {})
    if isinstance(task, dict) and task.get("prompt"):
        prompt = " ".join(str(_scrub(task["prompt"])).split())
        if len(prompt) > 600:
            prompt = prompt[:597] + "..."
        remembered.append(
            f"Current task ({task.get('status', 'unknown')}, {task.get('progress_percent', '?')}%): {prompt}"
        )
    for decision in decisions:
        if isinstance(decision, dict) and decision.get("status", "accepted").casefold() in {"accepted", "active", "decided"}:
            remembered.append(f"Decision {decision.get('id', '?')}: {decision.get('decision', '')}")
    for note in _scrub(remembered):
        if note:
            lines.append(f"- [Remembered; verify] {note}")
    if guidance:
        lines += ["", "## Stored agent guidance", ""]
        for instruction in _scrub(guidance):
            lines.append(f"- [Remembered; verify] {instruction}")
    lines += ["", "## Authority, exclusions, and safe workflow", "",
              "- Current source and repository instructions are authoritative. `.aic` is memory and may be stale.",
              "- Generated `*.aic.md` snapshots are human reference exports; do not use them as implementation context.",
              "- `.gitignore` and `.aicontextignore` are honored; pass additional patterns with `--exclude`.",
              "- Secret-like filenames and credential fields are omitted/redacted. Do not copy secrets into `.aic` or this handoff.",
              "- Before editing, read applicable `AGENTS.md` files and inspect the exact implementation and tests involved.",
              "- Run only commands confirmed by project configuration; report uncertainty and what was not verified."]
    if stale:
        lines += ["", "## Stale memory references", "",
                  "The prior `.aic` map or architecture notes name these paths that are now absent; treat related memory as stale:"]
        lines.extend(f"- `{path}`" for path in stale[:80])
    lines += ["", _END]
    return "\n".join(lines) + "\n"


def write_handoff(root: str | os.PathLike[str], *, output: str = "AI_CONTEXT.md",
                  aic_path: str | os.PathLike[str] | None = None,
                  excludes: list[str] | None = None) -> tuple[Path, bool]:
    """Update only the generated block, preserving all text outside it."""
    base = Path(root).resolve()
    target = (base / output).resolve()
    if base not in target.parents:
        raise ValueError("handoff output must be inside the repository root")
    if target.suffix.casefold() == ".aic" or target.name.casefold().endswith(".aic.md"):
        raise ValueError("handoff output cannot overwrite an .aic memory file or .aic.md snapshot")
    generated = render_handoff(base, aic_path=aic_path, excludes=excludes)
    old = target.read_text(encoding="utf-8") if target.exists() else ""
    if old:
        start, end = old.find(_START), old.find(_END)
        if (start < 0) != (end < 0) or (start >= 0 and end < start):
            raise ValueError(f"{target} has malformed aiContext markers; refusing to overwrite")
        if start < 0:
            updated = old.rstrip() + "\n\n" + generated
        else:
            end += len(_END)
            updated = old[:start] + generated.rstrip("\n") + old[end:]
    else:
        updated = generated
    changed = updated != old
    if changed:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(updated, encoding="utf-8", newline="\n")
    return target, changed
