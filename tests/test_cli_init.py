from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

from aicontext import SectionType, open_file
from aicontext.cli import main


def test_init_auto_names_and_seeds_profile_and_map(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname="Cool Project"\ndescription="A demo app"\n', encoding="utf-8"
    )
    (tmp_path / "app.py").write_text("print('hello')\n", encoding="utf-8")
    output = io.StringIO()

    with contextlib.redirect_stdout(output):
        assert main(["init", "--root", str(tmp_path)]) == 0

    result = json.loads(output.getvalue())
    aic_path = tmp_path / "cool-project.aic"
    memory = open_file(aic_path)
    profile = memory.get_sections(SectionType.PROJECT_PROFILE)[0].value
    code_map = memory.get_sections(SectionType.CODE_MAP)[0].value

    assert Path(result["path"]) == aic_path
    assert result["existing"] is False
    assert profile == {
        "name": "Cool Project", "purpose": "A demo app", "primary_language": "Python"
    }
    assert {entry["path"] for entry in code_map["entries"]} >= {"pyproject.toml", "app.py"}


def test_init_auto_detects_package_json_and_does_not_overwrite(tmp_path: Path) -> None:
    (tmp_path / "package.json").write_text(
        '{"name":"web-demo","description":"Web app"}', encoding="utf-8"
    )
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        assert main(["init", "--root", str(tmp_path)]) == 0
    aic_path = tmp_path / "web-demo.aic"
    before = aic_path.read_bytes()

    with contextlib.redirect_stdout(io.StringIO()) as repeated:
        assert main(["init", "--root", str(tmp_path)]) == 0

    assert json.loads(repeated.getvalue())["existing"] is True
    assert aic_path.read_bytes() == before


def test_init_falls_back_to_project_directory_name(tmp_path: Path) -> None:
    root = tmp_path / "Folder Project"
    root.mkdir()
    with contextlib.redirect_stdout(io.StringIO()):
        assert main(["init", "--root", str(root)]) == 0

    memory = open_file(root / "folder-project.aic")
    profile = memory.get_sections(SectionType.PROJECT_PROFILE)[0].value
    assert profile == {"name": "Folder Project"}


def test_init_explicit_existing_path_is_preserved(tmp_path: Path) -> None:
    aic_path = tmp_path / "manual.aic"
    aic_path.write_bytes(b"keep this file")
    error = io.StringIO()

    with contextlib.redirect_stderr(error):
        result = main(["init", str(aic_path)])

    assert result == 2
    assert "refusing to overwrite" in error.getvalue()
    assert aic_path.read_bytes() == b"keep this file"
