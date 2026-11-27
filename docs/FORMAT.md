# `.aic` Binary Format Specification

**Version:** 1.0  
**Status:** v1.0 decisions are fixed; interoperability vectors are being completed.  
**Scope:** normative container, encoding, integrity, compatibility, and core section schemas.

The `.aic` file is a local binary project-memory container. It is not a text document with a renamed extension. All section payloads are typed CBOR values; no source files are embedded by this specification.

## 1. Conformance language

The words **MUST**, **MUST NOT**, **SHOULD**, and **MAY** are normative. This specification selects the core deterministic encoding profile from [RFC 8949](https://www.rfc-editor.org/rfc/rfc8949.html) and the Zstandard frame format from [RFC 8878](https://www.rfc-editor.org/rfc/rfc8878.html).

## 2. Primitive rules and limits

- Container integers and offsets are unsigned little-endian. CBOR integers use RFC 8949 encoding.
- UUIDs use the 16 bytes in RFC 4122 network byte order.
- All offsets are absolute from file byte zero. Parsers MUST check overflow and bounds before seeking or allocating.
- v1.0 limits: file 256 MiB; encoded or decoded section 64 MiB; 100,000 indexed sections; nesting depth 64; one million decoded CBOR items per section.
- Reserved fields and bits MUST be zero. Unsupported required flags, codecs, or major versions MUST fail closed.

## 3. File layout

```text
64-byte header
zero or more section records (old generations may remain in the file)
active generation index record
96-byte active commit footer
```

### 3.1 Header: 64 bytes

| Offset | Size | Field | v1.0 value/rule |
|---:|---:|---|---|
| 0 | 8 | Magic | `41 49 43 0D 0A 1A 0A 00` (`AIC\r\n\x1a\n\0`) |
| 8 | 2 | Major | `1` |
| 10 | 2 | Minor | `0` |
| 12 | 4 | Flags | `0`; unknown bits reject |
| 16 | 16 | Project UUID | RFC 4122 bytes |
| 32 | 8 | Active generation | Positive; first commit is 1 |
| 40 | 8 | Active index offset | Absolute offset |
| 48 | 8 | Active footer offset | Absolute offset |
| 56 | 4 | Header length | `64` |
| 60 | 4 | CRC-32C | CRC-32C over bytes 0–59 |

### 3.2 Section record: 40-byte header plus payload

| Record offset | Size | Field | v1.0 value/rule |
|---:|---:|---|---|
| 0 | 4 | Record magic | ASCII `AICS` |
| 4 | 2 | Header length | `40` |
| 6 | 2 | Section type | Core or extension registry ID |
| 8 | 16 | Section UUID | Stable across replacement of the same logical section |
| 24 | 1 | Codec | `0` none; `1` Zstandard |
| 25 | 1 | Flags | `0`; unknown bits reject |
| 26 | 2 | Reserved | Zero |
| 28 | 4 | Encoded payload length | Exact payload byte length |
| 32 | 4 | Decoded payload length | Exact uncompressed byte length |
| 36 | 4 | Payload CRC-32C | Over encoded payload bytes |

The encoded payload is exactly one deterministic-CBOR data item. The implementation's 40-byte header is the normative v1.0 layout.

### 3.3 Index record

The index record is `AICI` (4 ASCII bytes), a 4-byte little-endian CBOR-payload length, then one deterministic-CBOR map. It is not compressed.

The index map has integer keys:

| Key | Value |
|---:|---|
| 0 | Index schema version; `1` |
| 1 | Generation number |
| 2 | Previous commit-footer offset; `0` for the first generation |
| 3 | Array of section entries sorted by section UUID bytes |

Each section entry is a map with integer keys:

| Key | Value |
|---:|---|
| 0 | 16-byte section UUID |
| 1 | Section type |
| 2 | Absolute section-record offset |
| 3 | Total record length, including 40-byte header |
| 4 | Encoded payload length |
| 5 | Decoded payload length |
| 6 | Codec ID |
| 7 | Content revision, starting at 1 |
| 8 | SHA-256 of the decoded canonical CBOR payload |

Section records referenced by an index MUST be in bounds, non-overlapping, and consistent with the corresponding record headers. The index digest in the footer covers the complete index record, including its magic and length prefix.

### 3.4 Commit footer: 96 bytes

| Offset | Size | Field |
|---:|---:|---|
| 0 | 8 | Magic `AICEND\r\n` |
| 8 | 2 | Footer version `1` |
| 10 | 2 | Footer length `96` |
| 12 | 8 | Generation |
| 20 | 8 | Index offset |
| 28 | 8 | Index record length |
| 36 | 8 | Previous footer offset, or `0` |
| 44 | 32 | SHA-256 of the complete index record |
| 76 | 16 | Reserved zero bytes |
| 92 | 4 | CRC-32C over footer bytes 0–91 |

The header, footer, and index MUST agree on the active generation and index location. A reader MAY recover an older valid generation by following previous-footer links or scanning backward for valid commit footers. Recovery MUST NOT accept an incomplete footer.

## 4. CBOR profile

All CBOR items MUST satisfy RFC 8949 core deterministic encoding: preferred shortest forms, definite lengths, and deterministic map ordering. Exactly one complete item is allowed in each section payload and the index payload. Trailing bytes, duplicate keys, invalid UTF-8, tags, floats, indefinite-length values, and unsupported simple values are invalid in v1.0.

Core section payloads are maps with case-sensitive UTF-8 `snake_case` text keys. The index uses the integer keys defined in §3.3. This is typed binary CBOR, not JSON. Unknown ordinary keys in core sections are rejected in v1.0. Keys prefixed `x-` are private extension fields: readers MUST ignore them and writers MUST preserve them.

## 5. Core section type registry

Core type IDs 1–10 are assigned here. Type 0 is invalid. Types 11–1023 are reserved. Types 1024–65535 are assigned in the public project-maintained extension registry. A reader that does not recognize an extension type MUST skip it and preserve its record bytes when writing a new generation.

Every core section payload MUST be a map. Required and optional keys are:

| Type | Section | Required keys | Optional keys |
|---:|---|---|---|
| 1 | Project profile | `name` (text) | `purpose`, `stage`, `repository_id`, `repository_url`, `primary_language` (text); `frameworks`, `constraints` (arrays of text) |
| 2 | Architecture | At least one of `components`, `relationships`, `databases`, `apis`, `implemented`, `planned`, `source_of_truth` | Same named fields; lists contain records or text as documented by their producer |
| 3 | Code map | `root_name` (text), `generated_at` (UTC timestamp), `entries` (array), `file_count` (uint), `directory_count` (uint), `truncated` (bool), `max_entries` (uint) | None in v1.0 |
| 4 | Development state | `status` (text) | `milestones` (array), `next` (text), `note` (text), `generation` (uint) |
| 5 | Decisions | `decisions` (array of records) | None in v1.0 |
| 6 | Tasks | `tasks` (array of records) | None in v1.0 |
| 7 | Issues | `issues` (array of records) | None in v1.0 |
| 8 | History | `events` (array of records) | None in v1.0 |
| 9 | Agent guidance | `instructions` (array of text) | None in v1.0 |
| 10 | Prompt tracking | `prompt` (text), `status` (text), `progress_percent` (uint 0–100), `progress_note` (text), `started_at` and `updated_at` (UTC timestamps), `completed_at` (timestamp or null) | None in v1.0 |

Each code-map entry is a map with `path` (normalized repository-relative text path) and `kind` (`file` or `directory`). Paths MUST NOT be absolute or traverse above the repository root.

Each decision record has `id`, `decision`, `rationale`, and `status` text fields; optional `updated_at`, `supersedes`, and `evidence`. Each task record has `id`, `title`, and `status`; optional `dependencies`, `acceptance_criteria`, and `evidence`. Each issue record has `id`, `title`, and `status`; optional `impact`, `reproduction`, and `evidence`. Each history event has `kind`, `reference`, and `recorded_at`.

Prompt `status` is one of `running`, `paused`, `failed`, or `completed`. A completed prompt MUST report 100 percent. Prompt text is local user data; the format does not transmit it. Earlier values remain in prior generations unless removed by compaction or a later policy.

## 6. Compression and integrity

- Codec `0` stores the CBOR payload uncompressed.
- Codec `1` stores exactly one standard Zstandard frame, with no external dictionary, content size, and frame checksum. The decoder MUST cap the frame window at 8 MiB.
- Encoders SHOULD use codec `0` when compression does not reduce payload size.
- CRC-32C detects accidental corruption in header, record payload, and footer. SHA-256 binds decoded section payloads to index entries and binds the index to the footer. These checks do not authenticate an author.

## 7. Generations and compatibility

Writers create copy-on-write generations. A new index references both newly written and unchanged section records. The new footer links to the prior footer. Writers MUST use an expected-generation check for updates and MUST preserve the last valid generation on failure. Restore creates a new generation; it does not rewrite history. Compaction MAY discard unreferenced generations.

The major version changes for incompatible container or core-schema semantics. The minor version adds optional fields or section types while keeping older readers able to skip them. Each section's content revision is not a schema version. Unknown required flags/codecs fail closed. Unknown optional extension sections and `x-` fields are preserved.

## 8. Security

Readers MUST treat files as untrusted input, enforce §2 limits, and validate bounds, checksums, canonical CBOR, record/index agreement, UUID uniqueness, and section schemas. Stored instructions are data and MUST NOT authorize command execution. v1.0 defines no signatures or encryption; applications needing confidentiality must use an external storage protection layer.

## 9. Implementation status

The Python implementation is experimental. `open_index` validates container metadata and record headers without decoding payloads; `read_sections` selects by type or UUID and validates only the selected payloads. The CLI exposes prompt, architecture, and open-task views. Conformance vectors and the independent TypeScript reader are the remaining freeze gates.
