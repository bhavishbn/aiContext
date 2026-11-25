# Roadmap

This roadmap follows the staged project strategy. Work is intentionally limited to design and repository foundations until the format has been reviewed.

## Phase 1: Research existing formats

- [x] Review binary serialization, compression, integrity, and repository-context precedents.
- [x] Summarize design distinctions in the format draft.

## Phase 2: Design the binary specification

- [x] Propose a container, section/index/footer layout, memory model, and update protocol.
- [ ] Resolve the record-header layout and other open design decisions.
- [ ] Publish normative schemas, registries, and compatibility rules.
- [ ] Review security and recovery behavior.

## Phase 3: Core engine

- [ ] Define conformance vectors before implementation.
- [ ] Implement encoder, decoder, parser, validation, compression, and recovery.
- [ ] Demonstrate cross-platform, cross-language interoperability.

## Phase 4: Repository analyzer

- [ ] Define evidence/provenance schema and stale-reference behavior.
- [ ] Implement local repository analysis and candidate-memory extraction.

## Phase 5: Memory updates

- [ ] Define query, patch, conflict, approval, and restore semantics.
- [ ] Implement incremental updates with crash recovery.

## Phase 6: CLI

- [ ] Add initialization, inspect, query, validate, propose, apply, history, and restore commands.

## Phase 7: AI integration API

- [ ] Publish provider-neutral API and adapter guidance.
- [ ] Release Python SDK and TypeScript SDK.

## Phase 8: AIC Explorer

- [ ] Build the separate desktop/web inspection and review application.

## Phase 9: Open-source release

- [ ] Complete interoperability, security, and compression reviews.
- [ ] Publish stable format specification, examples, contribution process, and release artifacts.
