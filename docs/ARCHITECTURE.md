# Planned Architecture

The system is separated into format handling, memory analysis, client APIs, and human review. The Python format core, basic CLI, project file-map snapshot, and prompt-progress record are implemented experimentally; analyzer extraction, SDKs, and Explorer remain planned.

## Components

### AIC core

Owns byte-level parsing and writing, canonical payload encoding, compression, integrity checks, schema validation, indexed retrieval, transaction commits, recovery, and history. It must not depend on an AI provider or network service.

### Project analyzer

Reads a repository and emits evidence-backed candidate facts. Language and manifest detection may be deterministic; architecture, intent, technical decisions, and task-state extraction may require a local or remote model chosen by the user. Candidates retain provenance and confidence and are not silently treated as verified.

The current `map` command stores a bounded, path-only tree snapshot. `task start` refreshes that snapshot and saves the latest user prompt with a running status at 0%. `task progress` records a reported percentage and note; it is an estimate supplied by the active assistant or adapter. The format cannot observe prompts sent to unrelated assistant applications by itself; each assistant or provider adapter must call task-start and progress operations to keep the record current.

### Memory query and update API

Offers provider-neutral section listing, scoped search, context retrieval, patch proposals, conflict detection, commit, history, and restore. Patches include their expected base generation and expected section digests.

### CLI and SDKs

The experimental CLI provides file creation, inspection, validation, updates, history, restore, repository-map refresh, and prompt-progress tracking. Python and TypeScript SDKs should share conformance vectors and expose the same semantic operations. AI integrations adapt provider-specific tools to the common API without changing the file format.

### AIC Explorer

The separate human-facing application inspects project memory, architecture, and task state; searches knowledge; reviews proposed changes; compares generations; and restores previous states. It never requires manual binary editing.

## Data flow

```text
Repository -> Analyzer -> Evidence-backed candidates -> Review/policy
                                                   -> AIC core -> .aic
AI assistant <-> Provider-neutral API <-> AIC core
Human <-> AIC Explorer <-> Query, compare, approve, restore
```

## Trust boundaries

`.aic` files and repository contents are untrusted input. Core readers enforce size, nesting, bounds, canonical encoding, checksum, and decompression limits. Stored agent guidance is data and cannot grant permission to execute commands. Applying a proposed patch is an explicit API operation guarded by generation and digest checks.
