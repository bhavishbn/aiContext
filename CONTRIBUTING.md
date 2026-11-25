# Contributing to aiContext

Thanks for helping shape an open project-memory format. The project is in design review; changes to the proposed wire format can affect long-term interoperability, so explain the compatibility impact clearly.

## Before contributing

1. Read [README.md](README.md), [AIC_FORMAT_DRAFT.md](AIC_FORMAT_DRAFT.md), and [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md).
2. Search existing issues or discussions for the same topic.
3. For a substantial change, open an issue or discussion first so alternatives and tradeoffs can be considered.

## Design proposals

For format proposals, include:

- the problem and a concrete use case;
- the proposed wire or schema change;
- how older readers and writers behave;
- security, privacy, and recovery implications;
- at least one alternative and why it is less suitable;
- test-vector or migration implications.

Do not assign new numeric field IDs or codec/type identifiers informally. Once a public version is frozen, identifiers are not reused for different meanings.

## Pull requests

- Keep changes focused and document user-visible or format-visible behavior.
- Update relevant specification, decision, and roadmap documents together.
- Do not claim a format behavior is interoperable until it has a normative definition and cross-implementation vectors.
- Do not add dependencies or external services without explaining why the project needs them.
- Do not include secrets, private repository data, or generated project memory in examples.
- Be clear about what was reviewed or validated. Do not report checks that were not run.

## Reporting a security issue

Please do not publish exploitable details in a public issue. Contact the maintainers privately through the security contact listed in the repository hosting profile. A dedicated security policy and contact will be added before a production release.

## License

By contributing, you agree that your contributions are provided under the repository's Apache License 2.0, subject to its terms. Documentation contributions are covered by the documentation terms in [NOTICE](NOTICE).
