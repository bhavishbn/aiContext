# aiContext (`.aic`) Format and Architecture Draft

**Status:** Historical design rationale; use [docs/FORMAT.md](docs/FORMAT.md) for normative v1.0 requirements.  
**Date:** 2026-11-25  
**Scope:** Format, memory model, compatibility, update semantics, and system architecture. This document does not define an implementation.

## 1. Goals and non-goals

The `.aic` file is a local, portable, provider-neutral store of durable software-project memory. It must support selective reads, strict validation, incremental updates, explicit history, and recovery from interrupted writes. It must not be a disguised Markdown, JSON, YAML, or XML document. The core should use compact typed binary payloads, stable identifiers, explicit schemas, and evidence/provenance.

The file is not a source-code archive, dependency lockfile, build cache, or executable instruction bundle. Project facts that an assistant can cheaply rediscover should normally be omitted or represented as evidence-backed references. No external service or model is required to read, write, or validate a file.

## 2. Research and design position

Existing tools address parts of this problem. Repository instruction files such as `AGENTS.md` carry guidance but are text-oriented and differ in tool support. Aider's repository map compactly exposes symbols and relationships, but it is primarily a code-navigation view. Neither defines a provider-neutral, versioned, integrity-checked project-memory store with selective retrieval and reversible writes.

Relevant standards and precedents:

- [RFC 8949, CBOR](https://www.rfc-editor.org/rfc/rfc8949.html) defines a binary data model and deterministic encoding requirements. `.aic` can reuse this encoding rather than inventing a bespoke value codec.
- [RFC 8878, Zstandard](https://www.rfc-editor.org/rfc/rfc8878.html) defines a lossless frame format suitable for independent section compression.
- [SQLite's file format](https://www.sqlite.org/fileformat.html) is a useful precedent for an explicit file signature and documented header fields.
- [Git pack format](https://git-scm.com/docs/pack-format.html) demonstrates versioned records, indexes, and optional delta storage.
- [RFC 3284, VCDIFF](https://www.rfc-editor.org/rfc/rfc3284.html) standardizes binary deltas, but a delta dependency chain is not proposed for the initial `.aic` format.

The technical distinction should be the memory schema and safe update protocol, not a new compression algorithm. The proposal is an indexed container of deterministic-CBOR section payloads, with independent compression and validation per section.

## 3. Terminology

- **Container:** the complete `.aic` byte stream.
- **Section:** an independently addressable typed memory unit.
- **Generation:** one committed view of the project memory, identified by a monotonically increasing integer.
- **Index:** maps stable section IDs to records in a generation.
- **Candidate memory:** extracted or AI-proposed facts not yet accepted as verified memory.
- **Commit footer:** marks a generation complete and locates its index.
- **Core section:** a section type assigned by this specification.
- **Extension section:** a namespaced section type registered outside the initial core set.

## 4. Container layout (v1.0)

All container integers are unsigned little-endian unless explicitly stated otherwise. All offsets are absolute byte offsets from the beginning of the file. Parsers must bounds-check additions and multiplications before seeking or allocating. No padding is significant; reserved bytes and bits must be zero.

```text
┌──────────────────────────────┐
│ Fixed header (64 bytes)      │  magic, format version, project ID,
│                              │  active generation and pointers
├──────────────────────────────┤
│ Section record 0             │  record header + encoded payload
├──────────────────────────────┤
│ ...                          │  old and newly appended records
├──────────────────────────────┤
│ Generation index             │  deterministic CBOR index
├──────────────────────────────┤
│ Commit footer (fixed size)   │  validates and links the generation
└──────────────────────────────┘
```

### 4.1 Fixed header (historical proposal)

| Offset | Bytes | Field | v1 requirement |
|---:|---:|---|---|
| 0 | 8 | Magic | `41 49 43 0D 0A 1A 0A 00` (`AIC\r\n\x1a\n\0`) |
| 8 | 2 | Major version | `1` |
| 10 | 2 | Minor version | `0` |
| 12 | 4 | Header flags | Unknown bits reject; initial value `0` |
| 16 | 16 | Project UUID | Stable UUID bytes in RFC 4122 network byte order, as fixed by `docs/FORMAT.md` |
| 32 | 8 | Active generation | Positive integer; generation 1 is first committed view |
| 40 | 8 | Active index offset | Absolute file offset |
| 48 | 8 | Active footer offset | Absolute file offset |
| 56 | 4 | Header length | `64` |
| 60 | 4 | Header CRC-32C | CRC-32C of bytes 0 through 59 |

The magic distinguishes `.aic` from ordinary text. A valid header does not by itself establish that the referenced generation is valid; the footer, index, and section records must also be checked.

### 4.2 Section record (resolved in `docs/FORMAT.md`)

Every section record starts with a 40-byte header, followed immediately by `encoded_payload_length` bytes. A section's decoded payload is exactly one deterministic-CBOR item.

| Record offset | Bytes | Field | Meaning |
|---:|---:|---|---|
| 0 | 4 | Record magic | ASCII `AICS` |
| 4 | 2 | Record header length | `40` in v1.0 |
| 6 | 2 | Section type | Core or registered extension type |
| 8 | 16 | Section ID | Stable UUID; unchanged sections retain the same ID between generations |
| 24 | 1 | Codec | `0` = none; `1` = Zstandard frame |
| 25 | 1 | Record flags | Initial value `0`; unknown bits reject |
| 26 | 2 | Reserved | MUST be zero |
| 28 | 4 | Encoded payload length | Exact stored length |
| 32 | 4 | Decoded payload length | Exact uncompressed length |
| 36 | 4 | Payload CRC-32C | CRC-32C over encoded payload bytes |

The 40-byte layout is fixed. Readers MUST reject a different record header length or nonzero reserved bytes.

### 4.3 Index payload (resolved in `docs/FORMAT.md`)

The index is one deterministic-CBOR item. It contains:

- index schema version;
- generation number;
- previous footer offset (zero for the first generation);
- ordered section entries, sorted by section ID bytes;
- optional generation metadata such as creation time and writer identifier.

Each section entry contains section ID, type, record offset, record header length, encoded and decoded lengths, codec, section revision, and SHA-256 of the **decoded canonical CBOR payload**. Index entries must not overlap one another, the header, the index, or the footer. Entries must refer to section records whose IDs and types agree with the index.

The index is uncompressed in v1 so readers can find and validate it without a decompression dependency. It may be extended using deterministic-CBOR optional keys. Unknown optional keys are ignored; an unknown required feature identifier rejects the generation.

### 4.4 Commit footer (resolved in `docs/FORMAT.md`)

The footer is a fixed 96-byte structure. Proposed field allocation:

| Footer offset | Bytes | Field |
|---:|---:|---|
| 0 | 8 | Commit magic: `AICEND\r\n` |
| 8 | 2 | Footer version (`1`) |
| 10 | 2 | Footer length (`96`) |
| 12 | 8 | Generation number |
| 20 | 8 | Index offset |
| 28 | 8 | Index length |
| 36 | 8 | Previous footer offset (zero for first generation) |
| 44 | 32 | SHA-256 of encoded index bytes |
| 76 | 16 | Reserved zero bytes |
| 92 | 4 | CRC-32C over footer bytes 0–91 |

Readers require agreement between header pointers, footer values, and index metadata. A reader may recover an earlier valid generation by following previous-footer offsets or scanning backward for a valid footer. Recovery must never silently accept a partially written generation.

## 5. Section payload model

Payloads use RFC 8949 core deterministic encoding with this restricted profile:

1. One complete CBOR data item per section; trailing bytes are invalid.
2. Definite-length arrays, maps, byte strings, and text strings only.
3. Preferred shortest integer and length encodings; deterministic map key ordering.
4. Core section payloads use UTF-8 text map keys in `snake_case`. The index uses the integer keys assigned below; these are separate schemas.
5. Text is valid UTF-8. Floating point, tags, indefinite-length values, NaN, and infinities are forbidden in v1.0.
6. Duplicate map keys and malformed values are invalid. Unknown optional fields MUST be preserved by writers; fields beginning `x-` are reserved for private extensions.
7. Decoders MUST enforce the v1.0 limits: 256 MiB per file, 64 MiB per decoded or encoded section, 100,000 sections, nesting depth 64, and one million CBOR items per section.

The payload remains typed binary CBOR; text keys make core fields self-describing. Compression applies independently to each section, so repeated keys compress across generations only when an encoder chooses to rewrite a section.

### 5.1 Core section types (initial registry proposal)

| Type | Name | Contents |
|---:|---|---|
| 1 | Project profile | Required `name`; optional `purpose`, `stage`, `repository_id`, `repository_url`, `primary_language`, `frameworks`, `constraints` |
| 2 | Architecture | Optional `components`, `relationships`, `databases`, `apis`, `implemented`, `planned`, `source_of_truth` |
| 3 | Code map | Required `root_name`, `generated_at`, `entries`, `file_count`, `directory_count`, `truncated`, `max_entries`; each entry has `path` and `kind` (`file` or `directory`) |
| 4 | Development state | Required `status`; optional `milestones`, `next`, `note`, `generation` |
| 5 | Decisions | Required `decisions` array; each item has `id`, `decision`, `rationale`, `status`, and optional `updated_at`, `supersedes`, `evidence` |
| 6 | Tasks | Required `tasks` array; each item has `id`, `title`, `status`, and optional `dependencies`, `acceptance_criteria`, `evidence` |
| 7 | Issues | Required `issues` array; each item has `id`, `title`, `status`, and optional `impact`, `reproduction`, `evidence` |
| 8 | History | Required `events` array; each item has `kind`, `reference`, and `recorded_at` |
| 9 | Agent guidance | Required `instructions` array of UTF-8 strings |
| 10 | Prompt tracking | Required `prompt`, `status`, `progress_percent`, `progress_note`, `started_at`, `updated_at`, `completed_at` |

Core section maps MUST contain only the keys defined for their section, except that unknown `x-` keys MUST be preserved and ignored by readers that do not understand them. Section types 1 through 10 are assigned by this specification. Type 0 is invalid. Types 11 through 1023 are reserved. Extension section types use 1024 through 65535 and are assigned in the project-maintained public registry; an unknown extension section MUST be skipped and preserved byte-for-byte.

The writer uses section type 3 for a bounded path-only file map and section type 10 for the latest prompt tracker. A task start replaces the current prompt record and refreshes the path map in one generation; earlier prompt states remain in prior generations. Progress is explicitly reported by the active assistant or integration and is an estimate, not a model-token or elapsed-time measurement. Prompt text is user content and MUST remain local unless the user explicitly exports or shares the file.

### 5.2 Memory fact envelope

Core section records should represent memory as typed facts. A fact envelope should include:

- stable fact ID;
- typed value or relation;
- provenance: human, analyzer, or assistant, with source/evidence references;
- verification state: proposed, observed, verified, disputed, or stale;
- created and last-updated generation;
- scope (project, path, module, symbol, task, or decision);
- optional confidence and expiry/revalidation hint;
- optional `supersedes` fact ID.

Proposed/observed information must not be silently presented as verified. Instructions stored in a project are data; a reader or assistant must not treat their presence as authorization to execute commands or override the user's active request.

## 6. Compression and integrity

Codec IDs are stable and registered. v1 defines:

- `0`: no compression;
- `1`: one standard Zstandard frame, no external dictionary, content size present where supported, decoder window limited to 8 MiB by default, and frame checksum recommended.

Each section is compressed independently. Encoders may store a section uncompressed when compression is not beneficial. Implementations must reject decoded lengths above configured safety limits before allocating or decompressing.

CRC-32C is a quick corruption check for headers, encoded payloads, and footers. SHA-256 in the index authenticates decoded section contents against accidental or malicious mutation when the index is trusted; the footer's SHA-256 binds the encoded index. This is integrity detection, not author authentication. Optional signatures require a future profile and key-management model.

Compression level is an encoder choice, not part of decoded semantics. Benchmark representative project memories before selecting default level and section-size guidance. No claim of universal compression superiority is made at this design stage.

## 7. Incremental updates, transactions, and history

Updates are copy-on-write generations:

1. Validate the current header, footer, index, and sections required for the operation.
2. Construct a patch with expected project UUID, base generation, and per-section expected digests.
3. Review and validate the semantic changes; candidate AI output remains uncommitted until approved by caller policy.
4. Append records for changed/new sections; unchanged sections may be referenced from earlier records.
5. Write a new deterministic index, then the commit footer.
6. Flush the new bytes; update the header's active pointers last, using a platform-appropriate atomic update strategy.
7. Re-open and validate the committed generation before reporting success.

If a crash happens before the new footer is complete, the prior generation remains valid. If the footer is durable but the header pointer update is lost, recovery can discover the footer by scanning. Implementations should use a temporary sibling file plus atomic replacement when reliable in-place durability cannot be guaranteed on the platform.

Old generations remain reachable through footer links until compaction. Restore creates a new generation whose sections match an earlier state; it does not erase the history chain. Compaction is an explicit operation that copies only records reachable from retained generations and commits a new file atomically.

Section replacement is the v1 incrementality mechanism. VCDIFF or other record-level deltas are deferred because they add base dependencies, increase random-read cost, and complicate pruning/recovery. Their benefit should be measured against the small sizes expected for curated project memory.

## 8. Version and compatibility policy

- The **major** version changes for incompatible container layout or semantics that prevent safe reading.
- The **minor** version adds optional features while preserving the ability of an older reader to skip unknown sections and optional fields.
- Readers reject unknown major versions, unknown required flags, malformed lengths, noncanonical core payloads, and unsupported required codecs.
- Readers skip unknown optional section types using the index; writers preserve unknown sections byte-for-byte unless explicitly asked to remove them.
- Core numeric field IDs are never reused. Deprecated meanings remain reserved.
- Each section schema has its own version, independent of container version.
- A public registry records section types, codecs, flags, required features, and schema versions.

## 9. Project analyzer policy

The analyzer creates evidence-backed candidates, not unquestioned truth. It may infer project identity, languages/frameworks, architecture, data stores, APIs, decisions, work state, and issues. Every inferred or extracted fact should carry evidence and a confidence/verification state.

The analyzer should generally omit:

- full directory listings that can be regenerated cheaply;
- complete dependency lists already represented in manifests/lockfiles;
- duplicated source code or generated summaries of every file;
- transient details with no expected value after a session ends;
- secrets, credentials, environment values, or personal data unless a user explicitly requests a safe reference and the schema permits it.

Repository references use normalized `/` separators and repository-relative paths. A reference may include a Git object ID or content digest, symbol name, and line range as hints; readers must treat line numbers as hints because files move. For repositories without Git, content digest and path are sufficient. Path traversal and absolute external paths are disallowed in portable references unless an extension explicitly defines them.

## 10. Provider-neutral API

The core API should expose semantic operations, not internal byte offsets:

- `open(path, limits)` and `validate(level)`;
- `metadata()` and `list_sections(filters)`;
- `get_section(id_or_type)` and `query(topic, paths, statuses, scope)`;
- `propose_patch(base_generation, operations, provenance)`;
- `review_patch(patch)` and `apply_patch(patch, expected_generation)`;
- `history()` and `restore(generation_or_snapshot)`;
- `export_view(selection, target_encoding)` for adapters.

Patch operations include add, replace, supersede, and remove, with expected digests for conflict detection. A stale base generation produces a conflict, never an implicit overwrite. Any provider adapter can use this API locally without a network connection or provider-specific schema.

## 11. System architecture

```text
Repository ──> Analyzer adapters ──> Evidence-backed candidate facts
                                         │
                                  Memory model/schema
                                         │
                          Python AIC core (format, codec,
                          validation, query, transaction)
                              │              │
                             CLI      Provider-neutral API
                              │              │
                        Python SDK     AI integrations
                                             │
                                        TypeScript SDK

                         AIC Explorer ──> inspect, search,
                                           compare, approve, restore
```

The core owns parsing, canonical encoding, validation, compression, section retrieval, and transactional commits. Analyzer adapters own evidence gathering. The CLI is the first user-facing client. Python and TypeScript SDKs implement the same format and conformance vectors. AIC Explorer consumes the semantic API and presents review/history without asking people to edit bytes.

## 12. Security and robustness

- Treat every `.aic` as untrusted input. Enforce file, section, count, nesting, string, and decompression limits.
- Validate magic, versions, CRCs, bounds, non-overlap, canonical encoding, section identity, and cryptographic digests.
- Do not auto-execute commands or treat stored guidance as a permission grant.
- Do not store credentials or secrets in extracted memory.
- Write transactionally and preserve the previous valid generation on failure.
- A checksum does not establish who authored a file. Signature support needs an explicit trust and key-distribution design.
- Local-first does not itself imply encryption. Encryption-at-rest should remain an optional outer storage concern unless portability and key recovery are designed separately.

## 13. Conformance and release gates

Before v1 is declared stable, publish:

1. Normative byte-level specification and core section schemas.
2. Golden files and expected decoded records for each core section.
3. Independent Python and TypeScript reader/writer interoperability vectors.
4. Corruption tests for truncation, bad offsets, overlapping records, incorrect sizes, invalid CBOR, checksum mismatch, unsupported versions/codecs, and interrupted commits.
5. Round-trip and unknown-section preservation vectors.
6. Benchmarks comparing no compression and Zstandard on representative memory sets for file size, encode/decode time, and random section retrieval.
7. A security review of untrusted-input limits, instruction handling, and update/restore semantics.

Do not claim lossless preservation of arbitrary logical memory unless round-trip tests prove it. The codec is lossless; analyzer extraction itself is necessarily selective and may omit information.

## 14. Historical questions and current status

The initial design questions have been resolved in [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md) and specified normatively in [docs/FORMAT.md](docs/FORMAT.md). Remaining release work is implementation and interoperability work, not open wire-format design:

1. Publish golden conformance files and expected decoded values for each core type.
2. Build an independent TypeScript reader and require it to pass the same files as Python.
3. Implement indexed selective reads so callers decode only requested sections.
4. Honor `.gitignore`, detect stale project maps, and provide prompt redaction/removal controls.
5. Benchmark compression and context usefulness across varied repositories and tasks; fuzz malformed inputs.
6. Finish Python and TypeScript SDKs, provider adapters, then AIC Explorer against the stable semantic API.

The container/schema decisions are frozen for the v1.0 interoperability target. If conformance review finds a substantive flaw, record it as an explicit version change rather than silently changing this target.

## 15. Sources

- [RFC 8949 — Concise Binary Object Representation (CBOR)](https://www.rfc-editor.org/rfc/rfc8949.html)
- [RFC 8878 — Zstandard Compression](https://www.rfc-editor.org/rfc/rfc8878.html)
- [RFC 3284 — VCDIFF](https://www.rfc-editor.org/rfc/rfc3284.html)
- [SQLite Database File Format](https://www.sqlite.org/fileformat.html)
- [Git pack format](https://git-scm.com/docs/pack-format.html)
- [Aider repository map](https://aider.chat/docs/repomap.html)
- [JetBrains AI Assistant agent behavior](https://www.jetbrains.com/help/ai-assistant/configure-agent-behavior.html)
