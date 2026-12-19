# Experimental skill-based workflow

New authoring defaults to specialization V2; see [version selection and setup](workflow-v2-defaults-stage7-he.md).
Existing stored sessions keep their contracts; standalone rendering and validation keep their behavior. `studio workflow` connects the #35
runner to versioned artifacts and three explicit approval loops.

The walkthrough below describes the historical `legacy-v1` contract bundle used by
the pilot harness. Its controller API remains compatible. New specialization
workflows add the didactic/visual split, approved registration and explicit
`start-production`; follow the current [setup](workflow-v2-defaults-stage7-he.md),
[Designer](workflow-v2-designer-stage4-he.md), [registration](workflow-v2-registration-stage5-he.md)
and [Creator](workflow-v2-creator-stage6-he.md) guides for those transitions.

## Requirements and role skills

Use Python 3.11+, the project dependencies, Git, Manim, and a native Codex CLI
with the #35 capabilities and an existing ChatGPT login. The model is explicit;
the controller never switches models, providers, or billing modes after failure.
The tested #35 client and its limitations are documented in
[Experimental agent runner](experimental-agent-runner.md).

Director and Designer use project snapshots of **scene-planner**, in separate
tasks and threads. Creator uses **manim-studio-creator**, with the explicitly
selected Guided or Flexible reference. Snapshots and their reference documents
are packaged with Python, not loaded from a particular user's home. Each input
packet records exact document hashes, role adapter version and output schema hash.
The planner's seven brief sections and beat columns map to structured contracts.

The #35 policy remains read-only, without model tools. The controller supplies
selected context and source text; Creator returns Python source in a JSON
candidate. Python's existing staged-edit services perform validation, rendering
and apply. A description of an image is not a model inspection of that image.

## Minimal operator walkthrough

First prepare an existing registered target using the ordinary project/catalog
tools. The current Production adapter works on existing targets. A small isolated
pilot can instead be initialized explicitly:

```powershell
python scripts/workflow_v2_pilot.py init --directory .manim-studio/pilot --mode guided --model <model>
```

The script creates only a tiny project fixture and a workflow; it does not call a
model, approve content, or enable research. Keep its returned workflow ID and
store path. The examples below use `<id>`, `<store>` and the latest generation
returned by status. Every mutation requires a new command ID and expected
generation. Replaying an identical command ID returns the recorded operation;
reusing that ID with different arguments is rejected.

```powershell
studio workflow status <id> --store <store> --json
studio workflow advance <id> --store <store> --command-id intent-1 --expected-generation 0 --json
studio workflow status <id> --store <store> --json
python scripts/workflow_v2_pilot.py review --directory .manim-studio/pilot
```

`advance` returns after dispatch. Poll `status` until the current task is ready
for review, needs context, or failed. Reading status never submits model work.
The review command exports proposed artifact envelopes and an exact `refs.json`
for inspection. For a custom workflow, inspect the artifact paths under the
returned state directory and create a JSON array of its proposed refs.

After reviewing Intent, approve its exact refs. Repeat `advance`, review and
approval for the Design bundle. The bundle includes shared style, design and
scene tasks with continuity and objective references; approval covers precisely
those existing revisions, not future proposals.

```powershell
studio workflow approve <id> --store <store> --refs-file <review/refs.json> --command-id approve-intent --expected-generation <g> --json
studio workflow advance <id> --store <store> --command-id design-1 --expected-generation <g> --json
```

After Design approval, `advance` runs Creator for the current scene. Review the
candidate, then request a staged preview:

```powershell
studio workflow preview <id> --store <store> --command-id preview-1 --expected-generation <g> --json
```

Inspect the preview artifact(s), source diff and any diagnostics. Production
approval needs both the current candidate refs and `digest(current_task.production.preview)`
as `--preview-hash`. `digest` is the canonical JSON SHA256 helper from
`manim_studio.agents.store`, not a hash of an arbitrarily formatted JSON file.
The status response supplies `current_task.preview_hash` for this purpose.
Approve only after review:

```powershell
studio workflow approve <id> --store <store> --refs-file <review/refs.json> --preview-hash <hash> --command-id apply-1 --expected-generation <g> --json
studio workflow finish <id> --store <store> --command-id finish-1 --expected-generation <g> --json
```

Approval durably records user intent before apply. `finish` requires all scene
tasks approved and effects settled. Export is a separate explicit operation using
the existing services. Neither mode bypasses the approved-design gate. Flexible
supports importing existing schema-valid Intent/Design content and selecting
tasks without repeating a full interview; imported content still needs approval.

## Revision, missing context, pause and cancellation

Use `revise --feedback-file` or `reject --feedback-file`, optionally selecting
`--task-id` or an unambiguous `--stage`. Feedback contains `id`, `actor: "user"`,
an exact `artifact` ref, `scope`, `observation`, `requested_change`, `severity`
(`normal` or `blocking`) and `acceptance_criterion`. Revision starts no model by
itself. An explicit subsequent `advance` resumes the same task's thread when
dependencies and skill binding are unchanged. New upstream dependencies produce
new downstream task/thread identities. Upstream edits retain historical approved
artifacts while removing their current approval and invalidating descendants.

`needs_context` stops in `WAITING_CONTEXT`. Use `supply-context --answers-file`
with `[ { "id": "<request-id>", "answer": "..." } ]`, then `advance` explicitly.
The controller does not grant new tools in response to a model context request.

`pause` stops new dispatch, while an already running invocation can finish.
`resume` reconciles and releases pause; it does not invoke the model. `cancel`
records cancellation and asks the runner to stop active work. Already applied
source is not reverted. Review after restart with `status`; use `retry` for an
explicit new thread or `continue-task` for a recorded failed/interrupted task's
thread, followed by `advance`. No automatic repair loop or retry is hidden in
status.

## Durable state and recovery

The store contains existing runner `runs/`, `threads/`, and request index plus:

```text
workflows/<id>/
  state.json                  # atomic source of truth for gates/commands/effects
  artifacts/<artifact>/<rev>/artifact.json
  packets/<request-id>/packet.json
```

Artifacts are immutable and checksum-verified, with exact dependency refs.
Draft publication never implies approval. A snapshot references only fully
published artifacts, so a crash may leave an inactive orphan but not a partially
approved artifact. Unknown schema versions and foreign ownership are rejected.

Command receipts and state transitions commit in one atomic snapshot. A dispatch
intent, exact request and request ID are saved before calling the runner. The
runner's read-only `lookup(request_id)` allows restart to recover a lost handle
without dispatching another turn. Its start/resume idempotence is also retained.
Short metadata locks and a separate process-held effect lock prevent concurrent
CLI processes from executing the same project effect twice. The runner remains
serial per store.

Project writes use existing staged-edit validation/render/apply checks. Source
and preview hashes are verified again before apply. If a process crashes after
canonical source write but before controller acknowledgement, `recover-effect
--effect-id` can reconcile the exact expected result. A different canonical
checksum is `effect_uncertain`, not permission to overwrite external edits.
Proposal creation has a non-idempotent boundary: if creation started but its ID
was lost, recovery stops for inspection of the orphan proposal. To abandon an
unsettled project effect explicitly, use `abandon-effect --effect-id`, inspect
canonical/staged content, then revise the candidate. Abandonment never undoes
source writes or grants a new approval. Do not run the old authoring controller
and v2 against the same target concurrently; legacy writers do not share the
new project lock.

## Context and research boundaries

Context is assembled from global skill instructions, project, approved task
artifacts and selected local feedback/source. It excludes upstream transcripts
and unrelated logs. Creator receives shared style, verified asset references,
scene continuity, objectives, and source with a base checksum. Byte budgets are
enforced before dispatch; required content is never truncated mid-JSON/code.
Optional omissions and UTF-8 byte counts are reported per packet/layer. Token
estimates remain null when there is no verified tokenizer. Actual run usage
comes from #35 and is not added to packet-size estimates.

Minimal injection is not an adversarial access boundary: the #35 runner has
partial effective-input visibility and no filesystem isolation guarantee.
Runtime workflow/research stores are omitted from staged workspace copies.

Research remains separately opt-in through the existing lifecycle. A workflow
does not start a study, claim capture, attach its independent threads, finish
research, or export evidence automatically. The
[joint #41/#43 design](../design/workflow-v2-41-43-revisions-research-he.md)
connects feedback routing, targeted revision impact, approved editions and rollback
with multi-thread content capture, usage reconciliation and comparative exports
([local implementation and operator guide](workflow-v2-revisions-research.md)).
The joint real pilot remains pending. Even when this operator conversation is captured, runner evidence
is not automatically a fully captured managed multi-thread study.

## Verification and checkpoint

`tests/test_workflow_v2.py` tests contracts, artifact integrity, bounded role
contexts, real packaged skill selection, all three approval loops, revision,
missing context, failed task resume, stale commands/approvals, lost handles,
cancellation, effect recovery and the real staged-edit adapter with a test render
runner. Deterministic doubles are test infrastructure; runtime roles use skills.

A real pilot must additionally demonstrate all three role runs, operator
approvals, feedback/revision, restart and a verified draft render/apply. Keep
packet/skill hashes, artifact refs, run/thread IDs, render evidence and per-run
usage in the pilot report. Passing deterministic tests alone is not the #37 Go
checkpoint. No claim of teaching quality or resource savings follows from this
small integration fixture.

### Local implementation evidence — 13 December 2026

- Final workflow suite: **21 passed**, including the actual staged-edit adapter
  (with a deterministic local render runner), all three role-skill bindings,
  rejection/revision in each loop, input boundaries and crash recovery.
- Broad suite outside the restricted sandbox: **400 passed, 1 skipped, 3 failed**.
  Remaining failures are the existing Creator CRLF/LF byte comparison, Windows
  symlink privilege, and the research-time Git initialization test's full-suite
  environment interaction. The first two were reproduced with unchanged #35
  source; the third is also documented as reproduced on unchanged main in the
  #35 acceptance report. The full suite is **not green**. An initial sandboxed
  run additionally hit hard-link permission failures in research tests; those
  disappeared in the run outside the sandbox.
- `mkdocs build --strict` and `git diff --check` passed. A wheel built successfully
  in short workspace staging directories; extraction verified all eight packaged
  skill resource files and loaded each role's skill without personal paths.
- The isolated Guided pilot was initialized, using workflow
  `w-b61b5742a8d1135aaf25c86f`, under `.manim-studio/wv2-pilot/`. It is still at
  Intent `READY`, generation 0. **No real model invocation or pilot approval has
  been made for #36/#37.**

The operator explicitly selected Guided and requested research capture. The
existing research lifecycle created session
`c543d021-b217-47e7-8f02-4f46794150e3`, but repeated checks, including the explicit
current conversation ID, returned `ACTION_REQUIRED`, `capture_ready=false` and
`capture_verified=false`: no matching trusted hook source had been observed.
The only capture source visible was an older diagnostic thread. The current
conversation and independent role threads are therefore not claimed as captured.
Trust/activate the project hooks in Codex and submit a new prompt (restart/resume
the conversation if necessary), then retry research start and verify evidence
before proceeding with the requested captured pilot. The #37 Go checkpoint is
**pending**, not replaced by deterministic tests or another thread's evidence.

Designs: [#36](../design/workflow-v2-36-context-contracts-he.md),
[#37](../design/workflow-v2-37-controller-he.md).
