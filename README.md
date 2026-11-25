# aiContext

**aiContext** is a proposed open, local-first project-memory format for software repositories. A `.aic` file is intended to help developers move between AI coding assistants without repeatedly rebuilding durable project context from the entire codebase.

The project is currently in the **design review stage**. No stable binary format or implementation is published yet. The current proposal is in [AIC_FORMAT_DRAFT.md](AIC_FORMAT_DRAFT.md); treat it as a review draft, not a compatibility guarantee.

## Why aiContext

Project memory should capture durable, non-obvious knowledge: architecture choices, verified development state, decisions, unresolved tasks, known issues, and portable guidance. It should avoid copying source code or storing facts that can be cheaply rediscovered from the repository.

The planned format is binary and typed, with selective section reads, explicit versioning, integrity checks, local storage, and reversible updates. The design reuses established encodings and compression rather than creating a bespoke compression algorithm.

## Project status

- [x] Initial research and format proposal
- [ ] Specification review and decisions
- [ ] Normative v1 format and schemas
- [ ] Reference implementation and conformance vectors
- [ ] Repository analyzer and memory update workflow
- [ ] CLI and SDKs
- [ ] AIC Explorer

See [the roadmap](docs/ROADMAP.md) and [open design questions](docs/DESIGN_DECISIONS.md).

## Design principles

- Provider-neutral and usable without an external API
- Local-first and privacy-conscious
- Compact typed binary data, not a renamed text serialization
- Selective retrieval and independently verifiable sections
- Evidence and provenance for extracted or AI-proposed memory
- Safe, incremental, reversible updates
- Explicit compatibility and extension rules
- Human review through tools, not direct binary editing

## Repository map

- [AIC_FORMAT_DRAFT.md](AIC_FORMAT_DRAFT.md) — research findings, proposed wire format, memory model, and architecture
- [docs/FORMAT.md](docs/FORMAT.md) — format specification entry point and current status
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — planned system boundaries
- [docs/ROADMAP.md](docs/ROADMAP.md) — staged development plan
- [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md) — decisions requiring review
- [CONTRIBUTING.md](CONTRIBUTING.md) — contribution process
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community expectations

## Contributing

Design feedback is welcome, especially on interoperability, section schemas, update recovery, and compatibility. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request. Until v1 is frozen, proposals that affect the byte format should update the design decision record and format draft together.

## License

The implementation is intended to use Apache License 2.0. See [LICENSE](LICENSE). Documentation and specification licensing are described in [NOTICE](NOTICE).
