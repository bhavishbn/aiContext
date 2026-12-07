# AI handoff generation

`aic handoff` generates `AI_CONTEXT.md` for AI coding agents entering an unfamiliar repository. It is a quick working index, not a replacement for source inspection, repository instructions, tests, or `.aic` memory.

## Command

```sh
aic handoff --root .
```

The command reads the current repository inventory and, when present, `<root>/aiContext.aic`. Options are `--aic`, `--output`, and repeatable `--exclude`. A source checkout can invoke the module directly with `PYTHONPATH=src python -m aicontext.cli handoff --root .`.

## Evidence and freshness

- Repository paths come from the live checkout. Commands are included only when their entry points and test configuration can be read from `pyproject.toml`, with source line references.
- Project profile, architecture, development state, decisions, prompt progress, and agent guidance from `.aic` are labeled remembered context and must be verified before use.
- Paths in the stored `.aic` code map that no longer exist are called out as stale. An old map is not used as the current inventory.
- Generated content is bounded and deterministic. It contains paths and selected metadata, not source file bodies.
- `.gitignore`, `.aicontextignore`, `--exclude`, standard build/cache exclusions, and common credential file names are respected. `.aicontextignore` uses simple glob patterns, one per line; `#` starts a comment and `!pattern` re-includes a matching path when its parent is still traversed.
- Secret-like keys and common credential assignments in remembered text are redacted. The generator does not claim to detect every possible secret; avoid putting credentials in project memory.

## Editing and refresh behavior

The generated region is delimited by `<!-- aicontext:generated:start -->` and `<!-- aicontext:generated:end -->`. Text before and after it belongs to the repository and is preserved. Refresh replaces only that region. If the output path already contains human-authored content but no markers, the generated region is appended without removing that content. The generator excludes its own output from the inventory to avoid self-reference.

The `.aic` format and APIs remain experimental. The handoff is also a derived view: verify all remembered claims against current source and report uncertainty when repository evidence is incomplete or conflicting.
