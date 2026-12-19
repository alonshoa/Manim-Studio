# Experimental agent runner (Workflow v2, issue #35)

New authoring defaults to V2; see [version selection](workflow-v2-defaults-stage7-he.md). The runner launches independent Codex CLI threads, resumes
only a recorded task's thread, and transfers explicitly selected JSON artifacts.
Starting a workflow does not launch a model until explicitly advanced. Standalone rendering and research keep their behavior.

## Requirements

- Python 3.11+ and the project's dependencies, including `jsonschema`.
- Git on PATH and a native Codex executable. Windows `.cmd`, `.bat` and PowerShell
  wrappers are rejected; point `ExecutionPolicy.executable` at `codex.exe` instead.
- Existing ChatGPT authentication: `codex login status` must report ChatGPT login.
  The runner does not copy credentials or fall back to API billing. API key/base
  URL overrides are removed from its child environment.
- Windows Job Objects with kill-on-close and nested job assignment available to
  the process. The implementation fails if it cannot establish this boundary.
- Readable local rollout files for the runner's own threads, under the same
  authentication home used for start and resume. Missing or changed rollout
  formats prevent effective-policy verification and therefore prevent success.

The tested client is **`codex-cli 0.177.0-alpha.2.1`** on Windows, with
`gpt-6.1-sol`, medium reasoning and the existing ChatGPT login. This is an observed
compatible version, not a claim that every newer or older version works. Capability
probes and actual rollout verification run for every invocation. No package is
downloaded, no provider is switched and no research capture is enabled automatically.

## Run the experiment

From this checkout, using its Python environment:

```powershell
python -m pip install -e ".[dev]"
python scripts/agent_runner_poc.py probe --model gpt-6.1-sol
python scripts/agent_runner_poc.py isolation --model gpt-6.1-sol
python scripts/agent_runner_poc.py compare --model gpt-6.1-sol --pairs 2
```

Choose an available model explicitly. `probe` checks installation/auth/help without
calling a model. `isolation` makes five small model invocations: two independent
threads, two individual resumes in fresh harness processes, and a positive control.
`compare --pairs 2` makes eight invocations in single/isolated/isolated/single order.
`all` runs both experiments under one report. Model calls consume the existing
account's quota. The default budget is 900 seconds, with 180 seconds per invocation;
the harness refuses another invocation unless enough budget remains for it.

Raw evidence is local and ignored under `.manim-studio/workflow-v2/`. Experiment
commands print the report path. The store contains requests, exact supplied inputs,
schemas, JSONL, stderr, policy audits, usage, immutable selected artifacts, and
run/thread IDs. Treat these as project data; do not publish a whole auth home or
an unrelated conversation archive. Research consent remains a separate control.

Inspect/cancel from another terminal, using the same store:

```powershell
python scripts/agent_runner_poc.py status <run-id>
python scripts/agent_runner_poc.py cancel <run-id>
python scripts/agent_runner_poc.py report <experiment-id>
python scripts/agent_runner_poc.py reconcile-report <experiment-id>
```

`reconcile-report` revalidates the report against existing exact-turn rollout
evidence and recomputes usage without calling a model. It retains the previous
report locally. Keep the original rollout files if you need this reconciliation.

## Python interface

```python
from manim_studio.agents import CodexRunner, ExecutionPolicy, RunRequest

runner = CodexRunner(".manim-studio/workflow-v2")
schema = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}
request = RunRequest(
    project_id="demo", task_id="scene-1", role="fixture",
    input_packet="Do not use tools. Return a brief summary of this supplied packet.",
    output_schema=schema,
    policy=ExecutionPolicy(model="gpt-6.1-sol"),
    request_id="initial-request-1",
)
handle = runner.start(request)
record = runner.wait(handle)
# For a revision, use a NEW request_id with the same project/task/role/policy:
# handle = runner.resume(revision_request, record["thread_id"])
```

The interface is provider-neutral; `CodexRunner` is the real adapter and
`FakeRunner` is an explicitly offline subprocess fixture for tests. Each invocation
has a distinct `run_id`; a resumed thread keeps its provider `thread_id` and cwd.
Repeated identical request IDs return the original handle. Conflicting payloads,
foreign thread ownership and changed policies/configurations are rejected.

Execution is serial per store. Start/resume return after worker creation; status
and cancellation work from another process. A worker owns the CLI tree in a
kill-on-close Windows Job Object. Cancellation is a durable, idempotent control
request. If the worker dies, the next status/start reconciles durable evidence or
marks the run interrupted; it never silently replays input. An interrupted thread
can be explicitly resumed when its identity is known. There are no automatic retries.

`RunStore.publish` explicitly selects a successful result and freezes a revision;
`artifact` requires its revision and checksum. A candidate output is never a
selected handoff. JSON Schema validation also runs locally and external schema
references are rejected. Full workflow approvals and role contracts are follow-ups
#36/#37, not implied by selecting a synthetic fixture artifact here.

## What the policy and isolation checks establish

The runner explicitly sets read-only, approvals=never, the selected model and
reasoning. It disables configured hooks, memory, plugins/apps, MCP, shell execution,
web search and nested agents for this PoC, uses an otherwise empty task repository,
and ignores user config. Tool items in the event stream fail the PoC. Every real
successful run must also expose a matching effective policy and the supplied user
packet in its own local rollout.

Two runtime findings motivated these checks:

1. The global approval CLI argument alone left `approval_policy=on-request` in the
   tested client's saved turn context. An explicit `approval_policy="never"`
   override fixes this; the adapter now verifies the saved value before success.
2. `turn.completed.usage` includes previous turns on resume in this client. The
   adapter compares the exact turn with rollout `total_token_usage` and
   `last_token_usage`, then subtracts the prior cumulative baseline when appropriate.

A new thread separates history. It does **not** create an adversarial filesystem
boundary: the same auth home is shared, and read-only still permits reads. The
rollout does not reveal every internal provider instruction. The report therefore
states partial input visibility and no filesystem-isolation guarantee.

For each metric the report records source, exact turn/baseline, client version and
coverage. Missing values are null with a reason. Cumulative snapshots, hook events
and per-turn totals are never added together. Reasoning is reported as an output
subset where the rollout establishes that relationship. Quota is null when it is
not exposed; tokens are not converted to money or quota percentages. `wall_ms`
measures local worker execution, including task setup, but excludes the preceding
capability probes and harness process startup. It is not human active time.

## Local acceptance evidence — 13 December 2026

Verified experiment: `0d401f8c-40ba-48c8-ac72-804198fc9dcb`, accounting revision 2.
The report and raw evidence are in the local ignored store
`.manim-studio/verified-workflow-v2/experiments/`.

- A: `01a26f78-2c8b-7482-b644-cfba04439570`.
- B: `01a26f78-4b37-7301-bda6-d8fa3600653e`.
- Both resumed with the same IDs after harness process restart and recovered their
  own 128-bit private sentinel without its value being sent again.
- B consumed the selected artifact; A's sentinel was absent from B's submitted
  packet and actual available rollout. The positive control recovered an
  intentionally supplied sentinel. Cross-task resume was rejected before spawn.
- All 13 invocations succeeded with local schema validation and an effective
  read-only/never policy audit. No tool items were observed.

The matched comparison used two pairs, each with the same three linked-list
operations and a checked handoff key. All four arms met the exact fixture rubric.
It does not evaluate actual lesson quality or rendering.

| Sum across two matched pairs | Single thread | Isolated threads |
| --- | ---: | ---: |
| Input tokens | 32,820 | 32,626 |
| Cached input tokens | 7,040 | 14,080 |
| Uncached input tokens | 25,780 | 18,546 |
| Output tokens | 168 | 168 |
| Reported reasoning tokens | 0 | 0 |
| Worker execution time | 25.250 s | 29.407 s |

Total input was nearly equal and isolated execution took longer. Cache behavior
varied; it was not controlled or reset. This small synthetic experiment establishes
execution/isolation and usable accounting, not a general resource-saving claim.
The checkpoint is **Go for #36/#37 with documented visibility limitations**.

A final smoke on the completed accounting implementation also passed:
`00d34a4c-2465-4685-a533-d273eb771f23` (five invocations), with both private
sentinels restored after restart, A's sentinel absent from B's rollout, and
`approval_policy=never` verified for every invocation. It reported 41,103 input
tokens, 268 output tokens and 62 reasoning tokens as an output subset; this
includes the memory checks and positive control, not the matched comparison.

## Automated verification

The 20 runner tests passed on Windows. They exercise actual local subprocesses
without a model: separate-thread history, fresh-process resume, duplicate requests,
thread mismatch, immutable handoffs/checksums, schema and JSONL failures, large
stderr, cancellation/timeout of grandchildren, worker death, outcome recovery,
policy auditing and cumulative usage normalization. `mkdocs build --strict` passed.

The final broad regression run returned **379 passed, 1 skipped, 2 deselected,
1 failed**. The two deselections were existing Windows environment failures,
both reproduced on unchanged main: CRLF-versus-LF byte comparison in project
generation and unavailable symlink privilege. An earlier long-path artifact
recovery failure also reproduced on main and passed after using a shorter test
directory. The remaining failure is the existing research-time Git initialization
test, which passes alone and in its module but fails in the full suite with a
Git environment/configuration error. That Git failure also reproduced in a broad
run of unchanged main source. The full suite is therefore not reported
as green; these legacy test/environment issues were not folded into the runner.

Earlier exploratory runs without effective-policy auditing are not acceptance
evidence. The report above was rechecked from immutable JSONL/rollout evidence to
correct cumulative accounting; it was not based on adding terminal thread totals.

See the [full design](../design/workflow-v2-35-agent-runner-he.md) for the scope,
failure model and decision gate.
