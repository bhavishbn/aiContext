from __future__ import annotations

import uuid

from aicontext import Section, SectionType, create_file, render_handoff, write_handoff


def _code_map(entries: list[dict[str, str]]) -> dict:
    return {
        "root_name": "sample", "generated_at": "2026-01-01T00:00:00Z",
        "entries": entries, "file_count": len(entries), "directory_count": 0,
        "truncated": False, "max_entries": 100,
    }


def test_handoff_attributes_commands_to_current_source(tmp_path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools"]\n[project]\nname="demo"\n'
        '[project.optional-dependencies]\ntest=["pytest"]\n'
        '[project.scripts]\ndemo = "demo.cli:main"\n[tool.pytest.ini_options]\ntestpaths=["tests"]\n',
        encoding="utf-8",
    )
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "cli.py").write_text("def main(): pass\n", encoding="utf-8")

    handoff = render_handoff(tmp_path)

    assert "CLI: `demo`" in handoff
    assert "pyproject.toml:" in handoff
    assert "python -m pytest" in handoff
    assert "`demo/cli.py`" in handoff


def test_handoff_marks_stale_memory_and_sanitizes_secret_values(tmp_path) -> None:
    (tmp_path / "current.py").write_text("pass\n", encoding="utf-8")
    aic_path = tmp_path / "aiContext.aic"
    create_file(aic_path, [
        Section(uuid.uuid4(), SectionType.PROJECT_PROFILE,
                {"name": "demo", "purpose": "token=abc123"}),
        Section(uuid.uuid4(), SectionType.CODE_MAP, _code_map([
            {"path": "deleted.py", "kind": "file"},
        ])),
    ])

    handoff = render_handoff(tmp_path)

    assert "Stale memory references" in handoff
    assert "`deleted.py`" in handoff
    assert "abc123" not in handoff
    assert "[REDACTED]" in handoff


def test_handoff_honors_ignore_rules_and_omits_sensitive_files(tmp_path) -> None:
    (tmp_path / ".gitignore").write_text("ignored.py\n", encoding="utf-8")
    (tmp_path / ".aicontextignore").write_text("private/**\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("ignored", encoding="utf-8")
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "notes.txt").write_text("private", encoding="utf-8")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / ".gitignore").write_text("excluded.py\n", encoding="utf-8")
    (nested / "excluded.py").write_text("pass", encoding="utf-8")
    (tmp_path / ".env.production").write_text("TOKEN=secret", encoding="utf-8")
    (tmp_path / "visible.py").write_text("pass", encoding="utf-8")

    handoff = render_handoff(tmp_path, excludes=["visible.py"])

    assert "ignored.py" not in handoff
    assert "private/notes.txt" not in handoff
    assert "nested/excluded.py" not in handoff
    assert ".env.production" not in handoff
    assert "visible.py" not in handoff


def test_write_handoff_is_repeatable_and_preserves_authored_text(tmp_path) -> None:
    (tmp_path / "app.py").write_text("pass\n", encoding="utf-8")
    output = tmp_path / "AI_CONTEXT.md"
    output.write_text("Human note before.\n\n", encoding="utf-8")

    target, changed = write_handoff(tmp_path)
    first = target.read_text(encoding="utf-8")
    target.write_text(first + "\nHuman note after.\n", encoding="utf-8")
    (tmp_path / "added.py").write_text("pass\n", encoding="utf-8")
    target, second_changed = write_handoff(tmp_path)
    second = target.read_text(encoding="utf-8")
    target, third_changed = write_handoff(tmp_path)

    assert changed is True
    assert second_changed is True
    assert third_changed is False
    assert second.startswith("Human note before.")
    assert second.endswith("Human note after.\n")


def test_write_handoff_preserves_unmanaged_file_content(tmp_path) -> None:
    output = tmp_path / "AI_CONTEXT.md"
    output.write_text("Human documentation", encoding="utf-8")

    write_handoff(tmp_path)
    result = output.read_text(encoding="utf-8")
    assert result.startswith("Human documentation\n")
    assert "<!-- aicontext:generated:start -->" in result


def test_handoff_reports_identity_conflicts_and_protects_aic_exports(tmp_path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nname="actual-name"\n', encoding="utf-8")
    create_file(tmp_path / "aiContext.aic", [
        Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": "remembered-name"}),
    ])

    handoff = render_handoff(tmp_path)

    assert "Conflict to resolve" in handoff
    assert "remembered-name" in handoff and "actual-name" in handoff
    try:
        write_handoff(tmp_path, output="reference.aic.md")
    except ValueError as exc:
        assert "cannot overwrite" in str(exc)
    else:
        raise AssertionError("AIC snapshots must not be used as handoff outputs")
