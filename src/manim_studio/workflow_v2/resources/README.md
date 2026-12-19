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

## Specialization foundation (stage 2)

The preceding snapshots and default `binding(role, mode)` behavior are frozen for
the existing controller and stored workflows. Their schema and binding fingerprints
are regression fixtures. Workflow V2 is distinct from a payload or skill version.

New profiles require explicit `contract_set="specialization-v1"`, role/phase,
project_kind, didactic_scope and mode. `ContextSelection` carries the same selection.
No CLI/controller activation or stored-workflow migration happens in stage 2.
Connecting the Director loop and Designer phases is subsequent work.

- `specialization-director`: adaptation 1 of the user's selected **Director v0.1**.
  The exact reviewed source is retained in `source-director-v01`, including pilot
  references that are not injected in ordinary authoring. The adaptation maps the
  Markdown brief to Intent/2, routes handoff to Designer and delegates tools to Python.
- `specialization-didactics`: adaptation 1 of Didactics v0.1 from the Research
  project, byte-identical to the reviewed v0.1 ZIP. Exact source in
  `source-didactics-v01`. Full content is used for didactic planning; only the
  gates reference accompanies visual planning for educational lessons.
- `specialization-visual`: adaptation of the frozen scene-planner to logical scenes
  and Design/2. It does not require preregistered targets or a second Intent brief.
- `specialization-creator`: adaptation of the frozen Creator to a no-tools runner,
  with implementation and selected mode references. Operator responsibilities are
  documented separately in `specialization-operator`, not injected into every role.

`specialization-provenance.json` records source versions, source document hashes and
adapter versions. Bindings validate the packaged source inventory and fingerprint
the actual injected documents, output schema and full selected profile. Missing
resources fail with actionable errors; runtime never reads a developer home.
The wheel test builds from a clean copy and verifies all profiles after installation.

The existing contracts API now accepts an explicit payload version. Legacy defaults
stay at version 1; schemas for project/2, intent/2, design/2, scene_task/2 and
didactic_plan/1 are defined in the specialization registry helper and resolved through
`contracts.py`. Historical envelopes and schema hashes are not rewritten.

## Director controller integration (stage 3)

The controller now supports explicit specialization start through the API's
`contract_set` argument or `studio workflow start --contract-set specialization-v1`.
It persists snapshot/3 with role/phase profile fingerprints and runs the Director
Intent loop, including context requests, revision and exact-ref approval. Existing
snapshot/2 workflows remain on their original bindings and schemas.
Designer handoff is prepared but specialization dispatch beyond Intent is explicitly
unavailable until the subsequent implementation stages. This does not alter the
default contract selection or imply real-model/pilot validation.

## Designer integration (stage 4)

The specialization controller now runs didactic and visual phases in independent
task threads. Lesson projects require a READY didactic plan; Guided requires its
explicit approval and Flexible records only an orchestrator quality acceptance.
The acceptance is checked by ApprovalView separately from human approval records.
Demo/creative projects use scoped visual design directly. Logical Design/2 can be
reviewed and approved with multiple scenes and a walkthrough before any scene
registration. Registration/production remains unavailable until subsequent stages.
See the stage 4 delivery report for deterministic test evidence and limitations.

## Scene registration (stage 5)

After explicit logical Design approval, plan-registration prepares a reviewable
mapping and register-scenes approves that exact plan hash and generation. Python
services materialize baselines/catalog, reserve target ownership and publish
resolved scene_task/2 artifacts through a recoverable effect. Existing sources are
preserved; shared sources are recorded as coupled groups. No Creator invocation or
production task is started until the next integration stage. See the stage 5 report
for recovery semantics, filesystem capabilities and verified test results.

## Creator integration (stage 6)

start-production creates serial scene-scoped tasks from registered specifications;
shared sources form a single coupled task. Creator packets use selected project,
Intent and Design projections (consumption/2, builder/3), with only the task's
sources and continuity. Local revisions resume their own thread. Diagnostics are
kept separate from human feedback and routed through cases; canonical application
still requires verified draft evidence and explicit approval. Coupled drafts cover
every registered target before applying their shared source once. Legacy behavior
and default contract selection remain unchanged. See the stage 6 report for the
verified results and remaining rollback/pilot limitations.
