# v1 Format Decisions

These decisions define the v1.0 interoperability target. The normative requirements are in [FORMAT.md](FORMAT.md); this page records why the choices were made.

| ID | Decision | v1.0 resolution |
|---|---|---|
| D-001 | Section record size | Fixed 40-byte header. The prior 32-byte proposal did not fit its listed fields. |
| D-002 | Artifact layout | One `.aic` file. Generations, index, and history are inside that file; backup uses normal filesystem/Git mechanisms. |
| D-003 | Extension IDs | Types 1–10 are core, 11–1023 reserved, 1024–65535 assigned in the public project registry. |
| D-004 | UUID byte order | RFC 4122 network byte order (`uuid.UUID.bytes` in Python). |
| D-005 | Authentication/encryption | Signatures and encryption are outside v1. Checksums provide integrity detection, not author authentication. |
| D-006 | Compression | Codec 0 is uncompressed. Codec 1 is one Zstandard frame, no dictionary, content size and frame checksum required, decoder window at most 8 MiB. |
| D-007 | Approval policy | The format/core stores and applies validated patches with expected-generation checks. Clients decide whether human approval is required. |
| D-008 | Schema versioning | Container major/minor version governs core section schemas. Content revision in the index is not a schema version. |
| D-009 | Unknown sections and fields | Unknown extension sections are skipped and preserved byte-for-byte. Unknown `x-` fields are preserved; unknown ordinary core fields are rejected in v1.0. |
| D-010 | Repository evidence | Paths are normalized repository-relative `/` paths. Digests or Git object IDs are optional freshness evidence; line numbers are hints. |
| D-011 | Section payload keys | Core section payloads use deterministic CBOR with UTF-8 `snake_case` text keys. The index uses the specified compact integer keys. |
| D-012 | Prompt/progress tracking | Store the most recent prompt locally in section type 10. Progress is an explicit estimate. Prior prompt values remain in older generations until compaction or removal. |

## Freeze conditions

The decisions above are fixed for v1.0. The specification is considered frozen after the golden vectors in `conformance/` are accepted by the Python and TypeScript implementations. Any breaking change after that point requires a new major format version.
