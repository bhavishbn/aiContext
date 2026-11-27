# Guidance for AI coding assistants

- Treat the repository source code and the binary `.aic` file as the project inputs.
- Do not use generated `*.aic.md` Markdown exports as context for understanding, analyzing, or changing the codebase. They are human reference snapshots only and may be stale or incomplete.
- Humans may consult the Markdown snapshot when reviewing or preparing a memory update. Apply accepted changes to `.aic` through the CLI or SDK; never treat edits to the snapshot as memory updates.
- Verify memory claims against the current source tree before relying on them. The `.aic` file is project memory, not a substitute for inspecting code relevant to a task.
- The `.aic` format is experimental. Follow the current format draft and label compatibility assumptions clearly.
- At the start of each project task, store the user's latest prompt and refresh the project map with `python -m aicontext.cli task start aiContext.aic --prompt "<exact user prompt>"`. During work, report a progress estimate with `python -m aicontext.cli task progress aiContext.aic <0-100> --note "<milestone>"`; set it to 100 when finished.
- The progress percentage is an explicitly reported estimate, not a measurement of model tokens or elapsed work. Update it at meaningful milestones and keep the prompt text verbatim.
