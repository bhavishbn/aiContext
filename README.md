# aiContext

![aiContext project mark](assets/aicontext-logo.png)

[![CI](https://github.com/bhavishbn/aiContext/actions/workflows/ci.yml/badge.svg)](https://github.com/bhavishbn/aiContext/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

**aiContext** is a proposed open, local-first project-memory format for software repositories. A `.aic` file is intended to help developers move between AI coding assistants without repeatedly rebuilding durable project context from the entire codebase.

The project is currently in the **experimental core stage**. The implementation target is described in [docs/FORMAT.md](docs/FORMAT.md), but it remains provisional until shared Python/TypeScript conformance vectors are accepted. [AIC_FORMAT_DRAFT.md](AIC_FORMAT_DRAFT.md) records historical design rationale and points to the normative target.

## Why aiContext

Project memory should capture durable, non-obvious knowledge: architecture choices, verified development state, decisions, unresolved tasks, known issues, and portable guidance. It should avoid copying source code or storing facts that can be cheaply rediscovered from the repository.

The planned format is binary and typed, with selective section reads, explicit versioning, integrity checks, local storage, and reversible updates. The design reuses established encodings and compression rather than creating a bespoke compression algorithm.

## Project status

- [x] Initial research and format proposal
- [x] Specification decisions and normative v1.0 target schemas
- [x] Experimental Python core: deterministic-CBOR subset, container read/write, integrity validation, and CLI
- [x] Experimental generation updates, optimistic generation checks, history, restore, and footer recovery
- [x] Project-named `.aic` initialization and AI project handoff generation
- [ ] Shared Python/TypeScript reference implementation and conformance vectors
- [ ] Deeper repository analysis and evidence-backed memory updates
- [ ] Python and TypeScript SDKs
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
- [CHANGELOG.md](CHANGELOG.md) — project changes
- [docs/FORMAT.md](docs/FORMAT.md) — format specification entry point and current status
- [pyproject.toml](pyproject.toml) — Python package metadata and optional Zstandard extra
- [src/aicontext/](src/aicontext/) — experimental Python core and CLI
- [assets/aicontext-logo.png](assets/aicontext-logo.png) — transparent abstract context mark used in human-reference exports
- [assets/aicontext-logo.svg](assets/aicontext-logo.svg) — editable vector source for the logo
- [tests/](tests/) — initial core checks
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — planned system boundaries
- [docs/ROADMAP.md](docs/ROADMAP.md) — staged development plan
- [docs/DESIGN_DECISIONS.md](docs/DESIGN_DECISIONS.md) — decisions requiring review
- [SECURITY.md](SECURITY.md) — private vulnerability reporting guidance
- [.github/](.github/) — continuous integration and issue/PR templates
- [CONTRIBUTING.md](CONTRIBUTING.md) — contribution process
- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) — community expectations

## Try the experimental CLI

### Install from the Git repository with pipx

If you already have `pipx` installed, you can install the CLI directly from GitHub:

```sh
pipx install git+https://github.com/bhavishbn/aiContext.git
aicontext init
```

`aicontext` is the project-branded command. `aic` is a shorter alias. This installs the checked-out project rather than the unrelated package currently registered on PyPI as `aicontext`. A PyPI release needs a distinct package name first.

If PowerShell says `pipx` is not recognized, use a project virtual environment instead. From the
other project's root on Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install git+https://github.com/bhavishbn/aiContext.git
.\.venv\Scripts\aicontext.exe init
```

These commands do not require activating the virtual environment or installing `pipx`. The
`aicontext init` command creates a `.aic` file in the current project. To use the shorter command,
replace `aicontext.exe` with `aic.exe`.

### Install from a checkout

Requires Python 3.11 or newer. Create and activate a virtual environment, then install the local project:

```sh
python -m venv .venv
```

PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS or Linux:

```sh
source .venv/bin/activate
```

Install the CLI and its test tools:

```sh
python -m pip install -e ".[test]"
aic init
python -m pytest
```

The package is not yet published for general installation. Install from this repository checkout; the PyPI name `aicontext` currently belongs to a different project.

### Run from source without installing

From the repository root in PowerShell:

```powershell
$env:PYTHONPATH = "src"
python -m aicontext.cli init sample.aic --name "My Project"
python -m aicontext.cli put sample.aic 6 '{"tasks":[{"id":"task-1","title":"First task","status":"open"}]}' --expected-generation 1
python -m aicontext.cli history sample.aic
python -m aicontext.cli validate sample.aic
python -m aicontext.cli query sample.aic prompt
python -m aicontext.cli query sample.aic architecture
python -m aicontext.cli query sample.aic open-tasks
python -m aicontext.cli export-md sample.aic
python -m aicontext.cli task start sample.aic --prompt "Add CSV import" --root .
python -m aicontext.cli task progress sample.aic 45 --note "Parser and validation are implemented"
python -m aicontext.cli task show sample.aic
```

Updates require the expected generation so stale writes fail clearly. Use `python -m aicontext.cli restore sample.aic 1 --expected-generation 2` to restore generation 1 as a new generation. JSON is used only for CLI input/output; `.aic` stores binary CBOR payloads.

`export-md` creates `sample.aic.md`, a human-only reference snapshot. AI coding assistants must not use it to understand or change the codebase; they should read `.aic` through compatible tools and inspect the repository source. People can consult the snapshot when preparing a memory update. The `.aic` file remains authoritative; edits to the Markdown snapshot are not imported.

The v1.0 target schema and wire layout are documented in [docs/FORMAT.md](docs/FORMAT.md). Python is the only reader/writer today; independent TypeScript interoperability and golden files in `conformance/` are still required before the format can be called frozen.

### Use `.aic` from another Python project

Install this repository into the virtual environment used by the other project. Do not install
`aicontext` by name from PyPI; that name currently belongs to an unrelated package.

In PowerShell, from the other project's root:

```powershell
python -m pip install -e "C:\path\to\aiContext"
aic init
```

Replace the path with the location of this repository. On macOS or Linux, use the equivalent
checkout path, for example `python -m pip install -e /path/to/aiContext`. Run the install command
after activating the other project's virtual environment. `aic init` creates a `.aic` file in the
other project; its filename is based on the detected project name.

The other Python project can read that file through the installed package:

```python
from aicontext import SectionType, open_file

memory = open_file("my-project.aic")
for section in memory.get_sections(SectionType.PROJECT_PROFILE):
    print(section.value)
```

The `PYTHONPATH=src` instructions above are for running from this repository's checkout; they do
not locate the package when run unchanged from a different project. Non-Python SDKs and automatic
assistant integrations are not available yet.

## Generate an AI project handoff

`aic handoff` creates or refreshes `AI_CONTEXT.md`, a concise repository guide intended for AI coding agents. It combines paths and commands verified from the current checkout with `.aic` notes labeled as remembered context. It warns about paths missing from the stored map, honors `.gitignore`, `.aicontextignore`, and repeated `--exclude` patterns, omits common secret files, and preserves text outside its generated markers.

From an installed checkout, run:

```sh
aic handoff --root .
```

Or from a source checkout without installing the package:

```sh
PYTHONPATH=src python -m aicontext.cli handoff --root .
```

Use `--aic path/to/project.aic` for a non-default memory path, `--output path/AI_CONTEXT.md` for another output location, or `--exclude 'pattern'` to add an ignore pattern. Existing output without aiContext markers is preserved, with the generated handoff appended; subsequent refreshes replace only the marked region. See [the handoff guide](docs/AI_HANDOFF.md) for its evidence and safety model.

## Initialize project memory

From a project root, run:

```sh
aic init
```

The CLI detects the project name from `pyproject.toml`, `package.json`, `Cargo.toml`, or `go.mod`, then falls back to the directory name. It creates `<project-name>.aic` with a project profile and current repository file map. If one `.aic` already exists, it reports that file without replacing it. To choose the memory path yourself, use `aic init path/to/project.aic --name "Project Name"`.

`task start` stores the latest user prompt verbatim, starts it at 0%, and refreshes a path-only project tree in the `.aic` file. `task progress` stores the assistant-reported completion estimate and note; `task show` retrieves the current record. Progress is a milestone estimate, not an automatic measurement. Task history remains available through `.aic` generations. Each assistant or provider adapter must call `task start` and update progress; the `.aic` file cannot observe prompts sent to another application by itself.

`show --type N` and `show --id UUID` use the section index and decode only matching sections. The `query` views read only prompt tracking, architecture, or task memory respectively. They still validate the active header, footer, complete index, bounds, and every indexed record header; payload CRC, digest, decompression, and schema checks run for selected records. Use `validate` or `show` without a filter when a full payload audit is needed.

## Contributing

Design feedback is welcome, especially on interoperability, section schemas, update recovery, and compatibility. Please read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report security issues privately using the process in [SECURITY.md](SECURITY.md). Until v1 conformance is frozen, proposals that affect the byte format should update the decision record, normative format page, and implementation together.

## License

The implementation is intended to use Apache License 2.0. See [LICENSE](LICENSE). Documentation and specification licensing are described in [NOTICE](NOTICE).
