"""Experimental `.aic` container reader and writer."""

from __future__ import annotations

import hashlib
import os
import struct
import tempfile
import uuid
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path
from typing import Any, Iterable

from . import cbor
from .schema import SectionSchemaError, validate_section_value

MAGIC = b"AIC\r\n\x1a\n\0"
RECORD_MAGIC = b"AICS"
FOOTER_MAGIC = b"AICEND\r\n"
MAJOR_VERSION = 1
MINOR_VERSION = 0
HEADER_SIZE = 64
RECORD_SIZE = 40
FOOTER_SIZE = 96
MAX_FILE_SIZE = 256 * 1024 * 1024
MAX_SECTION_SIZE = 64 * 1024 * 1024
MAX_SECTIONS = 100_000

HEADER = struct.Struct("<8sHHI16sQQQI")
RECORD = struct.Struct("<4sHH16sBBHIII")
FOOTER = struct.Struct("<8sHHQQQQ32s16sI")


class AICFormatError(ValueError):
    """Malformed, unsupported, or corrupt `.aic` file."""


class SectionType(IntEnum):
    PROJECT_PROFILE = 1
    ARCHITECTURE = 2
    CODE_MAP = 3
    DEVELOPMENT_STATE = 4
    DECISIONS = 5
    TASKS = 6
    ISSUES = 7
    HISTORY = 8
    AGENT_GUIDANCE = 9
    PROMPT_TRACKING = 10


@dataclass(frozen=True)
class Section:
    section_id: uuid.UUID
    section_type: int
    value: Any
    revision: int = 1
    codec: int = 0


@dataclass(frozen=True)
class AICFile:
    path: Path
    project_id: uuid.UUID
    generation: int
    sections: tuple[Section, ...]
    footer_offset: int = 0
    index_entries: tuple[dict[int, Any], ...] = ()

    def get_sections(self, section_type: int | SectionType | None = None) -> tuple[Section, ...]:
        if section_type is None:
            return self.sections
        return tuple(section for section in self.sections if section.section_type == section_type)


@dataclass(frozen=True)
class AICIndex:
    """Validated active-generation metadata without decoded section payloads."""

    path: Path
    project_id: uuid.UUID
    generation: int
    footer_offset: int
    entries: tuple[dict[int, Any], ...]

    def read_sections(
        self,
        *,
        section_type: int | SectionType | None = None,
        section_id: uuid.UUID | None = None,
    ) -> tuple[Section, ...]:
        selected = [entry for entry in self.entries if
                    (section_type is None or entry[1] == int(section_type)) and
                    (section_id is None or entry[0] == section_id.bytes)]
        result = []
        with self.path.open("rb") as stream:
            for entry in selected:
                result.append(_read_section_record(stream, self.path.stat().st_size, entry))
        return tuple(result)


def read_sections(
    path: str | os.PathLike[str],
    *,
    section_type: int | SectionType | None = None,
    section_id: uuid.UUID | None = None,
    recover: bool = False,
) -> tuple[Section, ...]:
    """Read only matching records after validating the active header, index, and footer."""
    return open_index(path, recover=recover).read_sections(section_type=section_type, section_id=section_id)


def read_prompt(path: str | os.PathLike[str]) -> Section | None:
    """Read the latest prompt-tracking section without decoding unrelated sections."""
    sections = read_sections(path, section_type=SectionType.PROMPT_TRACKING)
    return sections[0] if sections else None


def read_architecture(path: str | os.PathLike[str]) -> tuple[Section, ...]:
    """Read architecture memory sections only."""
    return read_sections(path, section_type=SectionType.ARCHITECTURE)


def read_open_tasks(path: str | os.PathLike[str]) -> tuple[Section, ...]:
    """Read task memory, returning only records with a nonterminal status."""
    selected = []
    for section in read_sections(path, section_type=SectionType.TASKS):
        value = dict(section.value)
        value["tasks"] = [task for task in value["tasks"] if str(task.get("status", "")).casefold()
                           not in {"done", "closed", "complete", "completed", "resolved"}]
        selected.append(Section(section.section_id, section.section_type, value, section.revision, section.codec))
    return tuple(selected)


def _crc32c(data: bytes) -> int:
    """CRC-32C (Castagnoli), reflected polynomial."""
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0x82F63B78 if crc & 1 else 0)
    return crc ^ 0xFFFFFFFF


def _zstd_compress(data: bytes) -> bytes:
    try:
        import zstandard
    except ImportError as exc:
        raise AICFormatError("Zstandard support requires the optional 'zstandard' package") from exc
    return zstandard.ZstdCompressor(write_checksum=True, write_content_size=True).compress(data)


def _zstd_decompress(data: bytes, expected_size: int) -> bytes:
    try:
        import zstandard
    except ImportError as exc:
        raise AICFormatError("reading this section requires the optional 'zstandard' package") from exc
    try:
        result = zstandard.ZstdDecompressor(max_window_size=8 * 1024 * 1024).decompress(
            data, max_output_size=expected_size
        )
    except zstandard.ZstdError as exc:
        raise AICFormatError("invalid Zstandard section") from exc
    if len(result) != expected_size:
        raise AICFormatError("decompressed section length mismatch")
    return result


def _pack_header(project_id: uuid.UUID, generation: int, index_offset: int, footer_offset: int) -> bytes:
    prefix = HEADER.pack(
        MAGIC,
        MAJOR_VERSION,
        MINOR_VERSION,
        0,
        project_id.bytes,
        generation,
        index_offset,
        footer_offset,
        HEADER_SIZE,
    )
    return prefix + struct.pack("<I", _crc32c(prefix))


def _encode_section(section: Section) -> tuple[bytes, dict[int, Any]]:
    try:
        validate_section_value(int(section.section_type), section.value)
    except SectionSchemaError as exc:
        raise AICFormatError(str(exc)) from exc
    raw = cbor.dumps(section.value)
    if len(raw) > MAX_SECTION_SIZE:
        raise AICFormatError("section exceeds configured maximum size")
    if section.codec == 0:
        encoded = raw
    elif section.codec == 1:
        encoded = _zstd_compress(raw)
    else:
        raise AICFormatError(f"unsupported codec: {section.codec}")
    if len(encoded) > MAX_SECTION_SIZE:
        raise AICFormatError("encoded section exceeds configured maximum size")
    record_header = RECORD.pack(
        RECORD_MAGIC,
        RECORD_SIZE,
        int(section.section_type),
        section.section_id.bytes,
        section.codec,
        0,
        0,
        len(encoded),
        len(raw),
        _crc32c(encoded),
    )
    record = record_header + encoded
    entry = {
        0: section.section_id.bytes,
        1: int(section.section_type),
        2: 0,
        3: len(record),
        4: len(encoded),
        5: len(raw),
        6: section.codec,
        7: section.revision,
        8: hashlib.sha256(raw).digest(),
    }
    return record, entry


def _build_container(
    project_id: uuid.UUID, sections: Iterable[Section], generation: int = 1
) -> bytes:
    sections = tuple(sections)
    if len(sections) > MAX_SECTIONS:
        raise AICFormatError("too many sections")
    ids = [section.section_id for section in sections]
    if len(ids) != len(set(ids)):
        raise AICFormatError("duplicate section ID")
    chunks: list[bytes] = []
    entries: list[dict[int, Any]] = []
    offset = HEADER_SIZE
    for section in sections:
        chunk, entry = _encode_section(section)
        entry[2] = offset
        chunks.append(chunk)
        entries.append(entry)
        offset += len(chunk)

    index_offset = offset
    index_payload = cbor.dumps({0: 1, 1: generation, 2: 0, 3: sorted(entries, key=lambda x: x[0])})
    index_record = b"AICI" + struct.pack("<I", len(index_payload)) + index_payload
    footer_offset = index_offset + len(index_record)
    footer_prefix = FOOTER.pack(
        FOOTER_MAGIC,
        1,
        FOOTER_SIZE,
        generation,
        index_offset,
        len(index_record),
        0,
        hashlib.sha256(index_record).digest(),
        b"\0" * 16,
        0,
    )
    footer_prefix = footer_prefix[:92]
    footer = footer_prefix + struct.pack("<I", _crc32c(footer_prefix))
    header = _pack_header(project_id, generation, index_offset, footer_offset)
    return header + b"".join(chunks) + index_record + footer


def create_file(
    path: str | os.PathLike[str],
    sections: Iterable[Section] = (),
    *,
    project_id: uuid.UUID | None = None,
) -> AICFile:
    """Create a new experimental `.aic` file atomically, replacing an existing path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    project_id = project_id or uuid.uuid4()
    data = _build_container(project_id, sections)
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
    return open_file(target)


def update_file(
    path: str | os.PathLike[str],
    *,
    upsert: Iterable[Section] = (),
    remove: Iterable[uuid.UUID] = (),
    expected_generation: int,
) -> AICFile:
    """Append a new generation with section upserts/removals.

    The expected generation prevents silently overwriting changes made by another writer.
    The complete updated file is installed with a same-directory atomic replacement.
    """
    target = Path(path)
    current = open_file(target)
    if current.generation != expected_generation:
        raise AICFormatError(
            f"generation conflict: expected {expected_generation}, found {current.generation}"
        )
    replacements = tuple(upsert)
    remove_ids = set(remove)
    replacement_ids = {section.section_id for section in replacements}
    if len(replacement_ids) != len(replacements):
        raise AICFormatError("duplicate section ID in update")
    sections = {section.section_id: section for section in current.sections}
    for section_id in remove_ids:
        sections.pop(section_id, None)
    sections.update({section.section_id: section for section in replacements})
    if len(sections) > MAX_SECTIONS:
        raise AICFormatError("too many sections")

    data = target.read_bytes()
    appended = bytearray(data)
    entries_by_id = {entry[0]: dict(entry) for entry in current.index_entries}
    for section in replacements:
        chunk, entry = _encode_section(section)
        entry[2] = len(appended)
        appended.extend(chunk)
        entries_by_id[section.section_id.bytes] = entry
    for section_id in remove_ids:
        entries_by_id.pop(section_id.bytes, None)

    generation = current.generation + 1
    index_offset = len(appended)
    index_payload = cbor.dumps(
        {
            0: 1,
            1: generation,
            2: current.footer_offset,
            3: sorted(entries_by_id.values(), key=lambda item: item[0]),
        }
    )
    index_record = b"AICI" + struct.pack("<I", len(index_payload)) + index_payload
    appended.extend(index_record)
    footer_offset = len(appended)
    footer_prefix = FOOTER.pack(
        FOOTER_MAGIC,
        1,
        FOOTER_SIZE,
        generation,
        index_offset,
        len(index_record),
        current.footer_offset,
        hashlib.sha256(index_record).digest(),
        b"\0" * 16,
        0,
    )[:92]
    appended.extend(footer_prefix + struct.pack("<I", _crc32c(footer_prefix)))
    appended[:HEADER_SIZE] = _pack_header(current.project_id, generation, index_offset, footer_offset)
    if len(appended) > MAX_FILE_SIZE:
        raise AICFormatError("updated file exceeds configured maximum size")
    _atomic_replace(target, bytes(appended))
    return open_file(target)


def _atomic_replace(target: Path, data: bytes) -> None:
    fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, target)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def _read_header(data: bytes) -> tuple[uuid.UUID, int, int, int]:
    if len(data) < HEADER_SIZE:
        raise AICFormatError("file is shorter than the fixed header")
    magic, major, minor, flags, project_bytes, generation, index_offset, footer_offset, header_len = (
        HEADER.unpack(data[:60])
    )
    header_crc = struct.unpack("<I", data[60:64])[0]
    if magic != MAGIC:
        raise AICFormatError("invalid .aic magic bytes")
    if major != MAJOR_VERSION or minor > MINOR_VERSION:
        raise AICFormatError(f"unsupported .aic version {major}.{minor}")
    if flags != 0 or header_len != HEADER_SIZE:
        raise AICFormatError("unsupported header flags or length")
    if _crc32c(data[:60]) != header_crc:
        raise AICFormatError("header CRC-32C mismatch")
    if generation < 1:
        raise AICFormatError("invalid generation number")
    return uuid.UUID(bytes=project_bytes), generation, index_offset, footer_offset


def open_index(
    path: str | os.PathLike[str], *, recover: bool = False, _footer_offset: int | None = None
) -> AICIndex:
    """Validate and read active-generation metadata without decoding section payloads."""
    target = Path(path)
    size = target.stat().st_size
    if size > MAX_FILE_SIZE:
        raise AICFormatError("file exceeds configured maximum size")
    if size < HEADER_SIZE + FOOTER_SIZE:
        raise AICFormatError("file is too small to contain a generation")
    with target.open("rb") as stream:
        header = stream.read(HEADER_SIZE)
    project_id, header_generation, header_index, header_footer = _read_header(header)
    if _footer_offset is not None:
        footer_offset = _footer_offset
    elif recover:
        footer_offset = _find_latest_footer_path(target)
    else:
        footer_offset = header_footer
    if footer_offset < HEADER_SIZE or footer_offset + FOOTER_SIZE > size:
        raise AICFormatError("active footer is out of bounds")
    with target.open("rb") as stream:
        stream.seek(footer_offset)
        footer_raw = stream.read(FOOTER_SIZE)
    footer_values = FOOTER.unpack(footer_raw)
    magic, footer_version, footer_len, footer_gen, footer_index, index_len, previous, index_hash, reserved, crc = footer_values
    if magic != FOOTER_MAGIC or footer_version != 1 or footer_len != FOOTER_SIZE:
        raise AICFormatError("invalid commit footer")
    if reserved != b"\0" * 16 or _crc32c(footer_raw[:92]) != crc:
        raise AICFormatError("footer reserved bytes or CRC-32C invalid")
    index_offset = footer_index
    if footer_index != index_offset:
        raise AICFormatError("footer index offset mismatch")
    if _footer_offset is None and not recover and (
        footer_gen != header_generation or index_offset != header_index
    ):
        raise AICFormatError("header and footer generation/index mismatch")
    generation = footer_gen
    if index_offset < HEADER_SIZE or index_offset + 8 > footer_offset:
        raise AICFormatError("index offset is out of bounds")
    if index_offset + index_len != footer_offset or index_len < 8:
        raise AICFormatError("index length or placement invalid")
    with target.open("rb") as stream:
        stream.seek(index_offset)
        index_record = stream.read(index_len)
    if len(index_record) != index_len:
        raise AICFormatError("truncated index record")
    if hashlib.sha256(index_record).digest() != index_hash or index_record[:4] != b"AICI":
        raise AICFormatError("index digest or magic invalid")
    payload_len = struct.unpack("<I", index_record[4:8])[0]
    if payload_len != len(index_record) - 8:
        raise AICFormatError("index payload length mismatch")
    try:
        index = cbor.loads(index_record[8:], max_depth=32, max_items=MAX_SECTIONS * 16)
    except cbor.CBORError as exc:
        raise AICFormatError(f"invalid index CBOR: {exc}") from exc
    if not isinstance(index, dict) or index.get(0) != 1 or index.get(1) != generation:
        raise AICFormatError("unsupported or inconsistent index schema")
    if index.get(2) != previous:
        raise AICFormatError("index/footer history pointer mismatch")
    entries = index.get(3)
    if not isinstance(entries, list) or len(entries) > MAX_SECTIONS:
        raise AICFormatError("invalid section index")

    occupied: list[tuple[int, int]] = []
    seen_ids: set[bytes] = set()
    for entry in entries:
        if not isinstance(entry, dict) or any(key not in entry for key in range(9)):
            raise AICFormatError("malformed section index entry")
        section_id_raw, section_type, offset, record_len, encoded_len, decoded_len, codec_id, revision, digest = (
            entry[key] for key in range(9)
        )
        if not isinstance(section_id_raw, bytes) or len(section_id_raw) != 16:
            raise AICFormatError("invalid section ID in index")
        if not isinstance(section_type, int) or isinstance(section_type, bool) or not 1 <= section_type <= 65535:
            raise AICFormatError("invalid section type in index")
        if section_id_raw in seen_ids:
            raise AICFormatError("duplicate section ID in index")
        seen_ids.add(section_id_raw)
        if any(not isinstance(value, int) or value < 0 for value in (offset, record_len, encoded_len, decoded_len)):
            raise AICFormatError("invalid section lengths or offset")
        if encoded_len > MAX_SECTION_SIZE or decoded_len > MAX_SECTION_SIZE:
            raise AICFormatError("section exceeds configured size limit")
        if record_len != RECORD_SIZE + encoded_len or offset < HEADER_SIZE or offset + record_len > index_offset:
            raise AICFormatError("section record bounds are invalid")
        if not isinstance(digest, bytes) or len(digest) != 32:
            raise AICFormatError("invalid section digest")
        occupied.append((offset, offset + record_len))
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise AICFormatError("invalid section revision")
        if codec_id not in (0, 1):
            raise AICFormatError(f"unsupported section codec {codec_id}")
        if section_type < 1 and section_type <= 1023:
            raise AICFormatError("invalid or reserved section type")
        _read_record_header(target, size, entry)

    occupied.sort()
    if any(left[1] > right[0] for left, right in zip(occupied, occupied[1:])):
        raise AICFormatError("section records overlap")
    return AICIndex(target, project_id, generation, footer_offset, tuple(entries))


def open_file(
    path: str | os.PathLike[str], *, recover: bool = False, _footer_offset: int | None = None
) -> AICFile:
    """Read and fully validate a generation; optionally recover the newest valid footer."""
    index = open_index(path, recover=recover, _footer_offset=_footer_offset)
    sections = index.read_sections()
    return AICFile(index.path, index.project_id, index.generation, sections, index.footer_offset, index.entries)


def _read_record_header(path: Path, size: int, entry: dict[int, Any]) -> tuple[int, ...]:
    section_id_raw, section_type, offset, record_len, encoded_len, decoded_len, codec_id = (
        entry[key] for key in range(7)
    )
    if any(not isinstance(value, int) or isinstance(value, bool) or value < 0
           for value in (offset, record_len, encoded_len, decoded_len)):
        raise AICFormatError("invalid section lengths or offset")
    if encoded_len > MAX_SECTION_SIZE or decoded_len > MAX_SECTION_SIZE:
        raise AICFormatError("section exceeds configured size limit")
    if record_len != RECORD_SIZE + encoded_len or offset < HEADER_SIZE or offset + record_len > size:
        raise AICFormatError("section record bounds are invalid")
    with path.open("rb") as stream:
        stream.seek(offset)
        raw = stream.read(RECORD_SIZE)
    if len(raw) != RECORD_SIZE:
        raise AICFormatError("truncated section record header")
    values = RECORD.unpack(raw)
    magic, header_len, rec_type, rec_id, rec_codec, flags, reserved, rec_encoded, rec_decoded, _crc = values
    if magic != RECORD_MAGIC or header_len != RECORD_SIZE:
        raise AICFormatError("invalid section record header")
    if (rec_type, rec_id, rec_codec, rec_encoded, rec_decoded) != (
        section_type, section_id_raw, codec_id, encoded_len, decoded_len
    ) or flags != 0 or reserved != 0:
        raise AICFormatError("section record does not match index")
    return values


def _read_section_record(stream: Any, size: int, entry: dict[int, Any]) -> Section:
    values = _read_record_header(Path(stream.name), size, entry)
    magic, _header_len, section_type, section_id_raw, codec_id, _flags, _reserved, encoded_len, decoded_len, payload_crc = values
    offset = entry[2]
    stream.seek(offset + RECORD_SIZE)
    encoded = stream.read(encoded_len)
    if len(encoded) != encoded_len or _crc32c(encoded) != payload_crc:
        raise AICFormatError("section payload CRC-32C mismatch or truncation")
    raw = encoded if codec_id == 0 else _zstd_decompress(encoded, decoded_len)
    if len(raw) != decoded_len or hashlib.sha256(raw).digest() != entry[8]:
        raise AICFormatError("section decoded size or SHA-256 mismatch")
    try:
        value = cbor.loads(raw)
        validate_section_value(section_type, value)
    except cbor.CBORError as exc:
        raise AICFormatError(f"invalid section CBOR: {exc}") from exc
    except SectionSchemaError as exc:
        raise AICFormatError(str(exc)) from exc
    return Section(uuid.UUID(bytes=section_id_raw), section_type, value, entry[7], codec_id)


def _find_latest_footer(data: bytes) -> int:
    """Find the last structurally valid footer candidate, tolerating trailing garbage."""
    position = len(data)
    while True:
        position = data.rfind(FOOTER_MAGIC, HEADER_SIZE, position)
        if position < 0:
            raise AICFormatError("no recoverable commit footer found")
        if position + FOOTER_SIZE <= len(data):
            candidate = data[position : position + FOOTER_SIZE]
            try:
                fields = FOOTER.unpack(candidate)
            except struct.error:
                position -= 1
                continue
            if (
                fields[1] == 1
                and fields[2] == FOOTER_SIZE
                and fields[8] == b"\0" * 16
                and _crc32c(candidate[:92]) == fields[9]
            ):
                return position
        position -= 1


def _find_latest_footer_path(path: Path) -> int:
    """Scan a file for a valid latest-footer candidate without loading it all in memory."""
    size = path.stat().st_size
    overlap = len(FOOTER_MAGIC) - 1
    position = size
    tail = b""
    with path.open("rb") as stream:
        while position > HEADER_SIZE:
            start = max(HEADER_SIZE, position - 1024 * 1024)
            stream.seek(start)
            chunk = stream.read(position - start) + tail
            found = chunk.rfind(FOOTER_MAGIC)
            while found >= 0:
                candidate_offset = start + found
                if candidate_offset + FOOTER_SIZE <= size:
                    stream.seek(candidate_offset)
                    candidate = stream.read(FOOTER_SIZE)
                    try:
                        fields = FOOTER.unpack(candidate)
                    except struct.error:
                        fields = ()
                    if fields and fields[1] == 1 and fields[2] == FOOTER_SIZE and fields[8] == b"\0" * 16 and _crc32c(candidate[:92]) == fields[9]:
                        return candidate_offset
                found = chunk.rfind(FOOTER_MAGIC, 0, found)
            tail = chunk[:overlap]
            position = start
    raise AICFormatError("no recoverable commit footer found")


def history(path: str | os.PathLike[str]) -> tuple[AICFile, ...]:
    """Return valid generations newest-first, stopping at the first broken ancestor."""
    current = open_file(path)
    result = [current]
    offset = current.footer_offset
    while True:
        data = current.path.read_bytes()
        footer = FOOTER.unpack(data[offset : offset + FOOTER_SIZE])
        previous = footer[6]
        if previous == 0:
            break
        try:
            prior = open_file(current.path, _footer_offset=previous)
        except AICFormatError:
            break
        if prior.generation >= result[-1].generation:
            break
        result.append(prior)
        current = prior
        offset = prior.footer_offset
    return tuple(result)


def restore_file(
    path: str | os.PathLike[str], generation: int, *, expected_generation: int
) -> AICFile:
    """Restore an earlier view as a new generation, retaining the history chain."""
    versions = history(path)
    target_version = next((item for item in versions if item.generation == generation), None)
    if target_version is None:
        raise AICFormatError(f"generation {generation} is not available")
    current = open_file(path)
    if current.generation != expected_generation:
        raise AICFormatError(
            f"generation conflict: expected {expected_generation}, found {current.generation}"
        )
    old_ids = {section.section_id for section in target_version.sections}
    return update_file(
        path,
        upsert=target_version.sections,
        remove={section.section_id for section in current.sections if section.section_id not in old_ids},
        expected_generation=expected_generation,
    )
