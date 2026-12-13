# Skill snapshot provenance

These project-local snapshots were imported on 2026-12-13 for Workflow v2.

- `scene-planner/`: the user's existing scene-planner skill at
  `C:/Users/shoaa/.codex/skills/scene-planner`, including its three references.
- `manim-studio-creator/`: the existing project skill and mode references from
  commit `5a671f2`, `.agents/skills/manim-studio-creator`.

Director and Designer share planner source instructions but have distinct role
adapters, tasks, outputs, and provider threads. Creator uses the project Creator
skill. `role_skills.binding()` records SHA256 of every effective resource and the
schema/adapter fingerprints in each packet. The controller pins these fingerprints
when starting the workflow; changed resources require a new workflow rather than
silently resuming old skill instructions. Snapshots are retained here to make
installed wheels independent of the developer's skill directories.

The original scene-planner brief structure is represented in the contract's
seven `brief` properties; its exact beat columns map to snake_case JSON keys.
Interactive questions and tool operations are explicitly routed through the
workflow controller. The model never owns approval or research state.
