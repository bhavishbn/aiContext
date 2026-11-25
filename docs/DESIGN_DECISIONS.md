# Open Design Decisions

These decisions must be settled before the binary format is frozen. The current recommendations are proposals, not adopted compatibility commitments.

| ID | Question | Current proposal | Status |
|---|---|---|---|
| D-001 | How large is the section record header? | Use 40 bytes: the previous field list totaled 38 bytes, so 32 bytes was inconsistent. | Open |
| D-002 | Is the initial artifact one file or a package? | One `.aic` file; use ordinary filesystem/Git backup initially. | Open |
| D-003 | Who assigns extension section IDs? | Establish a public registry with namespace rules before v1. | Open |
| D-004 | What UUID byte order is used? | RFC 4122/network byte order for project and section UUIDs. | Open |
| D-005 | Are signatures or encryption in v1? | Keep them out of v1; checksums detect corruption but do not authenticate authors. | Open |
| D-006 | What compression profile is required? | Standard Zstandard frame, no external dictionary, conservative decoder window; benchmark encoder defaults. | Open |
| D-007 | Where does approval policy live? | Core exposes proposals and guarded apply; clients decide whether a human approval is required. | Open |
| D-008 | How are schemas versioned? | Container and each section schema version independently. | Open |
| D-009 | How are unknown sections handled? | Readers skip them; writers preserve bytes unless explicitly removed. | Open |
| D-010 | What defines stale repository evidence? | Record path plus content digest or Git object identity; line numbers remain hints. | Open |

## Resolved decisions

None. The format is still a draft and should not be treated as stable.
