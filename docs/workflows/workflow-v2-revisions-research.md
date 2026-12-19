# Workflow v2: revisions and research

This is the local implementation of the [joint #41/#43 design](../design/workflow-v2-41-43-revisions-research-he.md).
New authoring now defaults to V2; see [version selection](workflow-v2-defaults-stage7-he.md). A real teaching pilot and user review are still
required before closing either issue. Automated fixtures are not evidence of
teaching quality or of capture of an actual operator conversation.

## Start and inspect

Use the [existing workflow walkthrough](experimental-workflow-v2.md) to start
with an explicit mode and model, obtain proposals, preview and approve exact refs.
Every mutation below needs a unique `--command-id` and the latest
`--expected-generation`. Status never dispatches a model. Structured operation
arguments are JSON objects supplied through `--data-file`.

```powershell
studio workflow status <workflow-id> --store <store> --json
studio workflow submit-feedback <workflow-id> --store <store> --data-file feedback.json --command-id feedback-1 --expected-generation <g> --json
```

`feedback.json` contains `case_id` and `feedback`. Feedback uses the existing
contract: `id`, `actor: "user"`, exact `artifact` ref, `scope`, `observation`,
`requested_change`, `severity` (`normal` or `blocking`), and `acceptance_criterion`.
It may address approved, proposed or historical artifacts. Historical feedback
retains its original ref; explicitly select `historical_decision: "review-current"`
when routing against the current edition, or prepare a rollback instead.

## Route and approve impact

An ambiguous case starts in `ROUTE_REQUIRED`; submission changes no approvals.
Route explicitly using data such as:

```json
{
  "case_id": "case1",
  "stage": "production",
  "scene_ids": ["scene-a"],
  "rework_kind": "technical",
  "reason": "The approved design is correct; fix text positioning"
}
```

```powershell
studio workflow route-revision <id> --store <store> --data-file route.json --command-id route-1 --expected-generation <g> --json
studio workflow plan-revision <id> --store <store> --case-id case1 --command-id plan-1 --expected-generation <g> --json
studio workflow approve-plan <id> --store <store> --case-id case1 --plan-hash <exact-hash> --command-id accept-plan-1 --expected-generation <g> --json
```

Review `cases.case1.plans`: affected and unaffected scenes, unknown dependencies,
base edition and source checksums. A stale plan is rejected. Shared assets,
shared source files and declared continuity expand the scope conservatively.
For declared local helper Python files, use `confirm-dependencies` with an
`evidence` object mapping scene IDs to path/checksum objects, then replan.
Changing confirmed evidence requires review in a new revision before delivery.

Approval of a plan authorizes revision work, not the resulting content. Continue
through `advance` or explicit `import`, `preview`, and exact `approve` as before.
The current task supplies `task_id` when multiple production tasks exist.
Local revisions preserve their thread only while dependencies and skill match.
Changed upstream dependencies produce new task/thread identities. Unaffected
production remains approved through exact reuse attestations; it is not rerun.

If actual Design changes exceed the approved scope, the case returns to
`IMPACT_REVIEW`. Create and approve the expanded plan before preview/apply.
An agent can return `needs_revision` with blocking context requests instead of
changing approved upstream contracts in production code. The user routes that
escalation explicitly.

After all case tasks are approved, use `resolve-case` with data
`{"case_id":"case1","outcome":"accepted"}`. A case that never began work can
instead be resolved as `no_change` or `cancelled`; this does not claim a fix.
An active revision is abandoned through reviewed rollback, not by deleting it.

## Editions, rollback and delivery

Status lists immutable edition IDs and their hashes. An edition stores approval
selection, source restore bytes and content-addressed managed asset snapshots.
This operational restore data exists without optional research capture. Legacy
state is migrated to version 2 with a v1 backup on the first saved mutation.
Use `baseline-edition` for a legacy workflow that has no edition; it does not
approve pending work or reconstruct missing historical evidence.

```powershell
studio workflow rollback-plan <id> --store <store> --edition-id <edition> --command-id rollback-plan-1 --expected-generation <g> --json
studio workflow rollback <id> --store <store> --plan-hash <hash> --command-id rollback-1 --expected-generation <g> --json
```

Rollback validates current code and asset bases, selects the consistent target
contracts, stages changed code for preview/approval and restores managed assets
through checksum-guarded effects. It preserves all historical tasks, attempts
and editions. Complete previews/approvals and resolve the rollback case. External
edits or missing restore content stop recovery rather than overwriting work.

Delivery commands are explicit: `delivery-manifest`, `delivery-render`,
`delivery-build`, `delivery-export`. Mutation data selects `target` or `deck`,
optional `profile` (default `final`), and `format` (default `pptx`). PPTX uses
the existing exporter and requires a complete deck of `manim-slides` targets.
No export occurs simply because an edition or workflow is approved.

The delivery gate checks unresolved blocking/active cases, approvals, source and
asset hashes, known dependencies, preview integrity and pending effects.
Workflow-owned targets also require workflow context in ordinary render/build/
export services. `release-management` explicitly releases those targets for
continuation outside workflow v2. Unmanaged targets retain legacy behavior.
A delivery that started before a crash is not blindly rerun: inspect build
evidence and recover/abandon its unsettled effect explicitly.
Completed delivery writes a receipt under the exact workflow/effect ID before
acknowledging the effect. `recover-effect` verifies its edition, build manifest
and output hashes and adopts that result without rendering again. Missing or
changed evidence remains uncertain. Failed builds return failure in CLI/RPC.

New packets include a versioned consumption manifest for the projections actually
injected: whole artifacts, objectives/message, scene order and continuity. The
assembly records typed dependency nodes/edges and declared/verified/unknown
confidence. Reuse checks the old packet's upstream fingerprints against current
projections and keeps an independently hashed attestation. Filesystem visibility
remains partial; a packet manifest is not a filesystem isolation claim. Legacy
and imported work without a packet retains conservative graph-based treatment,
with that limitation recorded rather than invented consumption evidence.

## Optional research

Research is separately consented. First prepare/trust project hooks and use
`studio research start` with the exact operator thread ID. Verify observed
prompt/response evidence for that source and epoch; enabled settings or another
thread's messages do not verify the current conversation.

Bind using data such as:

```json
{
  "session_id": "<research-session>",
  "session_revision": 1,
  "consent": true,
  "operator_thread_id": "<actual-operator-thread>",
  "required": true,
  "experiment": {"condition": "flexible", "question": "Can a local revision preserve the other scene?"}
}
```

```powershell
studio workflow research-bind <id> --store <store> --data-file binding.json --command-id bind-1 --expected-generation <g> --json
studio workflow research-status <id> --store <store> --json
studio workflow research-sync <id> --store <store> --command-id sync-1 --expected-generation <g> --json
```

For an isolated child project, optional `research_root` explicitly chooses an
ancestor research workspace. The binding records both project identities and
the exact store. The runner observer remains in Python; model hooks and tools
remain disabled. Consent covers the bound workflow's future role threads, not
other workflows or unrelated conversations.

Input packets (including skill/reference text and schemas) are archived before
dispatch; available stream events, failed/invalid output, drafts, decisions,
applied source and reviewed media are archived during operation. Capture uses
the existing SQLite ledger and `ResearchArtifacts` archive, quotas and policies.
`required: true` prevents starting dependent work when a required content/source
checkpoint is missing. Ordinary authoring without collection still works.

Status separates content readiness, operator verification, pending items,
omissions and archival errors. No tokenizer estimate is substituted for actual
usage. Usage missing from a provider or with unknown cumulative scope stays
null, with known sums and missing counts in reports. Reasoning is not added to
inclusive output; quota observations are not consumption counters. Shared work
appears separately from scene work.

Research pause/resume/finish use the existing lifecycle for all bound sources.
They do not pause/finish the workflow. A run crossing a collection boundary has
partial coverage; later responses are not imported after resume. Never repair
a gap by replaying model calls. `research-unbind` closes collection forward.

Commands seal their exact transition payloads into a durable outbox before the
workflow compare-and-save. A failed seal leaves workflow state unchanged; an
uncommitted seal is not a committed transition. Status/export can acknowledge a
committed seal after pause/finish, without reading new content. Live files and
later stream output still require a current epoch. Other interrupted evidence
remains a declared gap. Pause/finish/global disable freeze the expected boundary;
future authoring cannot silently enlarge that closed collection.

`quality-report` accepts `report` with ID/revision, scale ID/version, numeric
value and exact approved ref; optional note/timing ref remain separate from
system timing. Existing `timing.start/report/correct` RPC accepts optional
`workflow_scope` with workflow/case/stage/scene IDs. Unallocated time stays
unallocated, tracked and self-reported families remain separate, and global
overlap warnings are retained. Do not infer human effort from message gaps.

## Research export and local RPC

Use the existing research integrity/export jobs and explicit finish/export
approval. A workflow export is version 2; current verify/restore reads v1 and v2.
Workflow aggregation is version 3 (version 2 remains replayable); the research
database is version 8, separate from the existing capture protocol version.
Expected request/run identities are recorded independently of usage. Lost
dispatch handles, registered runs without usage, streams, event acknowledgments,
operator verification, content omissions and render completion have separate
coverage. An empty unverified universe is `unknown`, and missing usage stays
in the JSON/CSV denominator. A purged association remains purged on retry even
when another association retains the same content-addressed bytes.
Full export contains `workflow/` manifests, events, run observations, content
inventory, coverage and a readable `review.md`, plus JSON/CSV comparisons and
content-addressed evidence. Metadata export excludes content and free-text
feedback/code. Research exports can include rejected/stale history with its
status; they do not authorize delivery of that content.

Verify with `studio research verify-export <zip>`. To inspect independently,
restore to a new directory with `restore-export` and open `workflow/review.md`.
Restore does not execute imported code. A structurally valid ZIP can still have
declared missing evidence; inspect coverage and integrity as well.

`studio workflow rpc --project <workspace-root>` provides JSON-lines local RPC:
`workflow.status`, `workflow.delivery_manifest`, `workflow.command`. Parameters
include workflow ID/store; commands also carry action, command ID, expected
generation and an `arguments` object. Stores must be within the selected
workspace. This is an explicit trusted local caller interface; the no-tools
model runner cannot use it to approve its own output.

See the [acceptance report](workflow-v2-41-43-acceptance-he.md) for automated
results, environment failures and the deferred real pilot.
