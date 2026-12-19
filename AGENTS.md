# Manim Studio agent instructions

New authoring defaults to Workflow V2 with specialization contracts. Use `studio authoring start` or `studio workflow start` with explicit mode, model, project request and command ID. Select `--workflow-version 1` explicitly for legacy authoring. Never silently fall back after a V2 error. Continue existing sessions and workflows through their stored IDs and original contracts; migration requires approval. Workflow version does not select Guided/Flexible or grant research consent. Standalone render, validate and maintenance commands retain their behavior.

For every new educational scene or deck creation task, the Manim-Studio Creator skill at `.agents/skills/manim-studio-creator/SKILL.md` is required. Obtain an explicit **Guided** or **Flexible** selection before creating content, unless the user has already explicitly selected a mode for this task. Never infer or silently select a mode. Read the corresponding reference before content creation. Existing-scene revisions also follow the skill; do not silently switch modes.

Research capture is optional and requires explicit consent. Verify research status and current conversation binding before claiming capture is active. Declining capture never blocks creation. Completion and export require user approval. Follow the shared skill for lifecycle commands and verification.

Inspect available CLI commands and project context. Preserve existing work. Check rendered Hebrew RTL and mathematics. Report only verified results.
