from __future__ import annotations

import uuid

import pytest

from aicontext import (
    AICFormatError,
    Section,
    SectionType,
    create_file,
    open_file,
    open_index,
    read_open_tasks,
    read_prompt,
    read_sections,
    update_file,
)
from aicontext import cbor


@pytest.mark.parametrize(
    "value",
    [
        None,
        False,
        True,
        0,
        23,
        24,
        255,
        256,
        -1,
        -1000,
        b"binary\x00data",
        "project λ",
        [1, "two", None],
        {0: "zero", 2: [True, False]},
    ],
)
def test_cbor_round_trip(value: object) -> None:
    assert cbor.loads(cbor.dumps(value)) == value


@pytest.mark.parametrize("encoded", [b"\x18\x01", b"\x9f\xff", b"\x01\x02", b"\xfb" + b"\0" * 8])
def test_cbor_rejects_noncanonical_or_unsupported_data(encoded: bytes) -> None:
    with pytest.raises(cbor.CBORError):
        cbor.loads(encoded)


def test_create_and_read_file(tmp_path) -> None:
    project_id = uuid.uuid4()
    section = Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": "sample", "frameworks": ["Python"]})
    path = tmp_path / "project.aic"

    result = create_file(path, [section], project_id=project_id)

    assert result.project_id == project_id
    assert result.generation == 1
    assert result.sections == (section,)
    assert open_file(path) == result


def test_file_integrity_rejects_payload_corruption(tmp_path) -> None:
    path = tmp_path / "project.aic"
    create_file(path, [Section(uuid.uuid4(), SectionType.TASKS, {"tasks": []})])
    data = bytearray(path.read_bytes())
    data[104] ^= 0x01
    path.write_bytes(data)

    with pytest.raises(AICFormatError, match="CRC-32C"):
        open_file(path)


def test_file_integrity_rejects_truncation(tmp_path) -> None:
    path = tmp_path / "project.aic"
    create_file(path)
    path.write_bytes(path.read_bytes()[:-1])

    with pytest.raises(AICFormatError):
        open_file(path)


def test_duplicate_section_ids_are_rejected(tmp_path) -> None:
    identifier = uuid.uuid4()
    sections = [
        Section(identifier, SectionType.TASKS, {"tasks": []}),
        Section(identifier, SectionType.ISSUES, {"issues": []}),
    ]
    with pytest.raises(AICFormatError, match="duplicate section ID"):
        create_file(tmp_path / "duplicate.aic", sections)


def test_unknown_extension_section_is_preserved(tmp_path) -> None:
    section = Section(uuid.uuid4(), 1024, {"vendor_data": [1, 2, 3]})
    result = create_file(tmp_path / "extension.aic", [section])
    assert result.sections == (section,)


def test_core_schema_rejects_invalid_payload_on_write(tmp_path) -> None:
    with pytest.raises(AICFormatError, match="missing required field"):
        create_file(
            tmp_path / "invalid.aic",
            [Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"legacy": "value"})],
        )


def test_selective_reader_decodes_only_requested_section(tmp_path, monkeypatch) -> None:
    path = tmp_path / "selective.aic"
    prompt = Section(uuid.uuid4(), SectionType.PROMPT_TRACKING, {
        "prompt": "do thing", "status": "running", "progress_percent": 10,
        "progress_note": "started", "started_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-01T00:00:00Z", "completed_at": None,
    })
    profile = Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": "sample"})
    create_file(path, [prompt, profile])

    import aicontext.format as fmt
    real_loads = fmt.cbor.loads
    decoded = []
    def record_load(data, **kwargs):
        decoded.append(data)
        return real_loads(data, **kwargs)
    monkeypatch.setattr(fmt.cbor, "loads", record_load)

    assert read_prompt(path) == prompt
    assert len(decoded) == 2  # the index and the selected prompt; profile payload is untouched


def test_open_index_reads_index_without_decoding_sections(tmp_path, monkeypatch) -> None:
    path = tmp_path / "index.aic"
    create_file(path, [Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": "sample"})])
    import aicontext.format as fmt
    real_loads = fmt.cbor.loads
    decoded = []
    def record_load(data, **kwargs):
        decoded.append(data)
        return real_loads(data, **kwargs)
    monkeypatch.setattr(fmt.cbor, "loads", record_load)
    index = open_index(path)
    assert len(index.entries) == 1
    assert len(decoded) == 1


def test_selective_read_detects_corruption_in_requested_section(tmp_path) -> None:
    path = tmp_path / "corrupt-selective.aic"
    section = Section(uuid.uuid4(), SectionType.PROJECT_PROFILE, {"name": "sample"})
    create_file(path, [section])
    entry = open_index(path).entries[0]
    data = bytearray(path.read_bytes())
    data[entry[2] + 40] ^= 1
    path.write_bytes(data)
    with pytest.raises(AICFormatError, match="CRC-32C"):
        read_sections(path, section_id=section.section_id)


def test_open_task_query_filters_terminal_tasks(tmp_path) -> None:
    path = tmp_path / "tasks.aic"
    section = Section(uuid.uuid4(), SectionType.TASKS, {"tasks": [
        {"id": "a", "title": "Open", "status": "open"},
        {"id": "b", "title": "Done", "status": "completed"},
    ]})
    create_file(path, [section])
    result = read_open_tasks(path)
    assert [task["id"] for task in result[0].value["tasks"]] == ["a"]


