# Roadmap

This roadmap tracks the experimental implementation. The v1.0 format target is documented in [FORMAT.md](FORMAT.md); it remains provisional until cross-language conformance passes.

## Phase 1: Research existing formats

- [x] Review binary serialization, compression, integrity, and repository-context precedents.
- [x] Summarize design distinctions in the format draft.

## Phase 2: Design the binary specification

- [x] Propose a container, section/index/footer layout, memory model, and update protocol.
- [x] Resolve the record-header layout and v1.0 design decisions.
- [x] Publish normative schemas and compatibility rules.
- [ ] Review security and recovery behavior.

## Phase 3: Experimental core foundation

- [x] Establish the Python package and CLI entry point.
- [x] Implement a strict deterministic-CBOR subset for core values.
- [x] Implement an initial header, section records, index, and commit footer.
- [x] Add basic integrity validation and atomic file creation.
- [x] Implement append-only multi-generation updates, history, restore, and recovery scanning.
- [x] Store a bounded repository path map without copying file contents.
- [x] Store the latest user prompt and reported task progress in `.aic`.
- [ ] Add compaction and recovery from a damaged fixed header.
- [ ] Publish stable conformance vectors and cross-language rules.

## Phase 4: Core engine hardening

- [ ] Publish shared golden conformance vectors.
- [ ] Implement indexed selective reads instead of decoding all sections.
- [ ] Enforce strict section schemas in the reader and writer.
- [ ] Add compaction and damaged-header recovery.
- [ ] Demonstrate cross-platform, cross-language interoperability.

## Recommended next milestones

1. Schema enforcement and shared golden files in Python and TypeScript.
2. Selective reads by section type/ID, followed by query helpers for prompts, architecture, and open tasks.
3. `.gitignore`-aware maps, stale-map detection, and prompt redaction/clear controls.
4. Malformed-input fuzzing, corruption coverage, and measured compression/context-usefulness benchmarks.
5. Python and TypeScript SDK releases, then assistant adapters and AIC Explorer.

## Phase 5: Repository analyzer

- [ ] Define evidence/provenance schema and stale-reference behavior.
- [ ] Implement local repository analysis and candidate-memory extraction.

## Phase 6: Memory updates

- [ ] Define query, patch, conflict, approval, and restore semantics.
- [ ] Implement incremental updates with crash recovery.

## Phase 7: CLI

- [x] Add initialization, inspect, validate, update, remove, history, and restore commands.
- [x] Add project-map refresh and latest-prompt progress commands.
- [ ] Add scoped knowledge query and reviewed patch proposal/apply commands.

## Phase 8: AI integration API

- [ ] Publish provider-neutral API and adapter guidance.
- [ ] Release Python SDK and TypeScript SDK.

## Phase 9: AIC Explorer

- [ ] Build the separate desktop/web inspection and review application.

## Phase 10: Open-source release

- [ ] Complete interoperability, security, and compression reviews.
- [ ] Publish stable format specification, examples, contribution process, and release artifacts.
