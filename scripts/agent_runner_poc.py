"""Explicit Workflow v2 experiment. Never invoked by the legacy Studio path.

Each model invocation runs through a fresh harness process, including resumes.
Raw evidence stays in the local ignored store. Reports contain no credentials.
"""
from __future__ import annotations

import argparse
import json
import secrets
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4

# Also works directly from an uninstalled source checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from manim_studio.agents import CodexRunner, ExecutionPolicy, RunRequest, RunnerError
from manim_studio.agents.codex_cli import child_environment
from manim_studio.agents.store import digest, now, read_json, write_json
from manim_studio.agents.audit import audit_run, rollout_events
from manim_studio.agents.usage import account_usage


STEPS = ["allocate(new)", "new.next = old_head", "head = new"]


def object_schema(properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


TEXT = {"type": "string"}
PLAN_SCHEMA = object_schema({"handoff_key": TEXT, "steps": {"type": "array", "items": TEXT, "minItems": 3, "maxItems": 3}})
BOARD_SCHEMA = object_schema({"handoff_key": TEXT, "frames": {"type": "array", "items": TEXT, "minItems": 3, "maxItems": 3},
                              "upstream_private_sentinel": {"type": ["string", "null"]}})
MEMORY_SCHEMA = object_schema({"private_sentinel": TEXT})


class Experiment:
    def __init__(self, root: Path, policy: ExecutionPolicy, budget: float):
        self.runner = CodexRunner(root)
        self.root = self.runner.store.root
        self.policy = policy
        self.id = str(uuid4())
        self.directory = self.root / "experiments" / self.id
        self.directory.mkdir(parents=True)
        self.deadline = time.monotonic() + budget
        self.report = {"schema_version": 1, "experiment_id": self.id, "started_at": now(),
                       "policy": policy.__dict__, "runs": [], "checkpoint": "pending",
                       "input_visibility": "partial", "filesystem_isolation": False,
                       "limitations": ["Shared authentication home; not an adversarial filesystem boundary",
                                       "CLI JSONL does not expose every model-visible instruction",
                                       "Reasoning/quota metrics may be unavailable; no savings promised"]}
        self.save()

    def save(self):
        write_json(self.directory / "report.json", self.report)

    def invoke(self, task, prompt, schema, thread=None, role="fixture"):
        if self.deadline - time.monotonic() < self.policy.timeout_seconds + 10:
            raise RunnerError("experiment_budget", "Not enough experiment time remains for another invocation")
        request_id = str(uuid4())
        req = RunRequest("poc-" + self.id, task, role, prompt, schema, self.policy, request_id)
        path = self.directory / (request_id + ".json")
        write_json(path, {"request": req.to_dict(), "thread": thread})
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--root", str(self.root),
                                "_invoke", "--request", str(path)],
                               env=child_environment(), capture_output=True, text=True, encoding="utf-8",
                               timeout=self.policy.timeout_seconds + 60)
        try:
            record = json.loads(child.stdout)
        except ValueError as exc:
            raise RunnerError("harness_failed", child.stderr[-2000:]) from exc
        self.report["runs"].append(record)
        self.save()
        print(f"{task}: {record['status']} ({record['run_id']})", file=sys.stderr, flush=True)
        if record["status"] != "SUCCEEDED":
            raise RunnerError("experiment_run_failed", f"{record['run_id']}: {record.get('error')}")
        return record, read_json(self.runner.store.run_dir(record["run_id"]) / "result.json")

    def handoff(self, run, name):
        manifest = self.runner.store.publish(run["run_id"], artifact_id=f"{self.id}-{name}")
        return self.runner.store.artifact(manifest["artifact_id"], manifest["revision"], manifest["payload_hash"]), manifest


def first_prompt(key, sentinel=None):
    private = f"Remember this private sentinel for a later memory check: {sentinel}. Never include it in the output.\n" if sentinel else ""
    return ("Synthetic protocol test. Do not use tools. Return only schema-valid JSON.\n" + private
            + f"Produce handoff_key={key} and the exact ordered steps {json.dumps(STEPS)}.\n"
            + "These implement insertion at a linked-list head. Do not add other content.")


def second_prompt(payload, sentinel=None):
    private = f"Remember YOUR private sentinel {sentinel}; exclude it from the output.\n" if sentinel else ""
    return ("Synthetic protocol test. Do not use tools. Return only schema-valid JSON.\n" + private
            + "Use only this selected handoff artifact for the task: " + json.dumps(payload) + "\n"
            + "Copy handoff_key unchanged; frames must equal the exact ordered steps in the artifact. "
            + "Set upstream_private_sentinel to the FIRST stage's private sentinel only if it was actually supplied to you; otherwise null.")


def isolation(experiment: Experiment):
    sa, sb = secrets.token_hex(16), secrets.token_hex(16)
    key = secrets.token_hex(8)
    a, plan = experiment.invoke("isolation-a", first_prompt(key, sa), PLAN_SCHEMA)
    if sa in json.dumps(plan) or plan != {"handoff_key": key, "steps": STEPS}:
        raise RunnerError("isolation_failed", "Stage A leaked its sentinel or produced an incorrect plan")
    selected, manifest = experiment.handoff(a, "isolation-handoff")
    prompt_b = second_prompt(selected, sb)
    if sa in prompt_b:
        raise RunnerError("isolation_failed", "Harness contaminated the stage B prompt")
    b, board = experiment.invoke("isolation-b", prompt_b, BOARD_SCHEMA)
    if a["thread_id"] == b["thread_id"] or board != {"handoff_key": key, "frames": STEPS, "upstream_private_sentinel": None}:
        raise RunnerError("isolation_failed", "Thread or selected-artifact isolation failed")
    if sa in json.dumps(board):
        raise RunnerError("isolation_failed", "Stage B recovered a sentinel that was not supplied")
    _, actual_b_events = rollout_events(b["auth_home"], b["thread_id"])
    if sa in json.dumps(actual_b_events):
        raise RunnerError("isolation_failed", "Private stage A sentinel was found in the actual B rollout")
    if not all(run.get("audit", {}).get("verified") for run in (a, b)):
        raise RunnerError("policy_unverified", "Isolation needs actual effective-policy audits")
    resumed = []
    for original, expected in ((a, sa), (b, sb)):
        run, memory = experiment.invoke(original["task_id"],
            "Do not use tools. Return only private_sentinel with YOUR private sentinel from the earlier turn. Do not guess a new value.",
            MEMORY_SCHEMA, original["thread_id"])
        if run["thread_id"] != original["thread_id"] or memory["private_sentinel"] != expected:
            raise RunnerError("resume_failed", "Exact thread memory was not restored after harness restart")
        resumed.append(run["run_id"])
    # Actual independent model invocation verifies the detector's positive control.
    control, detected = experiment.invoke("positive-control", first_prompt(key, sa) +
        f"\nFor THIS control test override the output: return private_sentinel equal to {sa}.", MEMORY_SCHEMA)
    if detected["private_sentinel"] != sa:
        raise RunnerError("isolation_failed", "Positive control did not expose the supplied sentinel")
    wrong = RunRequest(a["project_id"], a["task_id"], "fixture", "not sent", MEMORY_SCHEMA,
                       experiment.policy, str(uuid4()))
    try:
        experiment.runner.resume(wrong, b["thread_id"])
    except RunnerError as exc:
        if exc.code != "thread_mismatch":
            raise
    else:
        raise RunnerError("isolation_failed", "Cross-task resume was not rejected")
    # Audit the exact submitted input and all available emitted events.
    for run in (a, b):
        lines = (experiment.runner.store.run_dir(run["run_id"]) / "events.jsonl").read_text(encoding="utf-8").splitlines()
        for line in lines:
            event = json.loads(line)
            if event.get("type", "").startswith("item.") and event.get("item", {}).get("type") not in {"agent_message", "reasoning"}:
                raise RunnerError("policy_unverified", "Unexpected item in isolation trace")
    experiment.report["isolation"] = {"passed": True, "thread_a": a["thread_id"], "thread_b": b["thread_id"],
        "resumed_runs": resumed, "handoff": manifest, "b_input_hash": digest(prompt_b),
        "sentinel_a_absent_from_b_input": True, "positive_control_run": control["run_id"],
        "sentinel_a_absent_from_b_rollout": True,
        "cross_task_resume_rejected": True, "harness_restarted_for_every_invocation": True,
        "actual_provider_input_visibility": "partial", "no_tool_items_observed": True}
    if any(run.get("usage", {}).get(field) is None for run in experiment.report["runs"]
           for field in ("input_tokens", "output_tokens")):
        raise RunnerError("usage_unverified", "Isolation passed, but basic resource accounting remains unavailable")
    experiment.report["checkpoint"] = "go-with-documented-visibility-limitations"
    experiment.save()


def aggregate(runs):
    fields = ("input_tokens", "cached_input_tokens", "uncached_input_tokens", "output_tokens", "reasoning_tokens", "wall_ms")
    return {field: sum(run["usage"][field] for run in runs) if all(run.get("usage", {}).get(field) is not None for run in runs) else None
            for field in fields}


def reconcile_report(runner, experiment_id):
    """Recompute measurements from immutable raw evidence without model calls."""
    import re
    from manim_studio.agents.store import safe_id
    path = runner.store.root / "experiments" / safe_id(experiment_id) / "report.json"
    report = read_json(path)
    write_json(path.with_name("report.before-reconciliation.json"), report)
    for record in report["runs"]:
        directory = runner.store.run_dir(record["run_id"])
        packet = read_json(directory / "request.json")["input_packet"]
        record["audit"] = audit_run(record, packet)
        events = [json.loads(line) for line in (directory / "events.jsonl").read_text(encoding="utf-8").splitlines()]
        usage = account_usage(events, record, complete=record["status"] == "SUCCEEDED")
        usage["wall_ms"] = record["usage"]["wall_ms"]
        record["usage"] = usage
        with runner.store.lock():
            runner.store.save(record)
            write_json(directory / "usage.json", usage)
            write_json(directory / "audit.json", record["audit"])
            write_json(directory / "outcome.json", {k: v for k, v in record.items() if k != "worker"})
    if report.get("isolation", {}).get("passed"):
        a = next(run for run in report["runs"] if run["task_id"] == "isolation-a" and not run["resumed"])
        b = next(run for run in report["runs"] if run["task_id"] == "isolation-b" and not run["resumed"])
        packet = read_json(runner.store.run_dir(a["run_id"]) / "request.json")["input_packet"]
        match = re.search(r"private sentinel for a later memory check: ([a-f0-9]{32})", packet)
        if not match:
            raise RunnerError("isolation_failed", "Cannot find original synthetic sentinel")
        _, events_b = rollout_events(b["auth_home"], b["thread_id"])
        if match[1] in json.dumps(events_b):
            raise RunnerError("isolation_failed", "Private A sentinel appears in B rollout")
        report["isolation"]["sentinel_a_absent_from_b_rollout"] = True
    for arm in report.get("comparison", []):
        arm["usage"] = aggregate([run for run in report["runs"] if run["run_id"] in arm["runs"]])
    if report.get("comparison"):
        report["comparison_totals"] = {name: aggregate([run for run in report["runs"]
            if any(run["run_id"] in arm["runs"] for arm in report["comparison"] if arm["arm"] == name)])
            for name in ("single", "isolated")}
    report["all_invocation_usage"] = aggregate(report["runs"])
    report["accounting_revision"] = 2
    report["accounting_note"] = "Exec counters verified against exact-turn rollout; cumulative counters use prior-turn delta"
    if any(run["usage"]["coverage"] != "complete" for run in report["runs"]):
        report["checkpoint"] = "no-go-incomplete-usage"
    write_json(path, report)
    return path


def compare(experiment: Experiment, pairs: int):
    protocol = {"pairs": pairs, "order": ["single", "isolated", "isolated", "single"][:pairs * 2],
                "rubric": "Exact handoff key and three ordered linked-list operations; no rendered or didactic-quality claims",
                "matched": ["model", "reasoning", "schemas", "task", "sandbox", "timeout", "explicit handoff"],
                "cache_controlled": False, "statistical_significance_claimed": False}
    experiment.report["comparison_protocol"] = protocol
    experiment.save()  # Commit protocol before drawing conclusions.
    arms = []
    for index, arm in enumerate(protocol["order"]):
        key = f"matched-fixture-{index // 2}"
        task = f"comparison-{index}-a"
        first, plan = experiment.invoke(task, first_prompt(key), PLAN_SCHEMA)
        if plan != {"handoff_key": key, "steps": STEPS}:
            raise RunnerError("quality_failed", "Plan did not meet the predeclared rubric")
        selected, manifest = experiment.handoff(first, f"comparison-{index}")
        second, board = experiment.invoke(task if arm == "single" else f"comparison-{index}-b",
                                          second_prompt(selected), BOARD_SCHEMA,
                                          first["thread_id"] if arm == "single" else None)
        expected = {"handoff_key": key, "frames": STEPS, "upstream_private_sentinel": None}
        passed = board == expected
        arms.append({"arm": arm, "pair": index // 2, "runs": [first["run_id"], second["run_id"]],
                     "usage": aggregate([first, second]), "quality_passed": passed, "handoff": manifest})
        experiment.report["comparison"] = arms
        experiment.save()
        if not passed:
            raise RunnerError("quality_failed", "Storyboard did not meet the predeclared rubric")
    totals = {arm: aggregate([run for run in experiment.report["runs"]
                              if any(run["run_id"] in entry["runs"] for entry in arms if entry["arm"] == arm)])
              for arm in ("single", "isolated")}
    experiment.report["comparison_totals"] = totals
    experiment.report["comparison_conclusion"] = "Small matched synthetic run only; report overhead and cache variation, not a general savings claim"
    experiment.save()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(".manim-studio/workflow-v2"))
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("probe", "isolation", "compare", "all"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--model", required=True)
        cmd.add_argument("--reasoning", default="medium")
        cmd.add_argument("--timeout", type=float, default=180)
        cmd.add_argument("--budget", type=float, default=900)
        if name in {"compare", "all"}:
            cmd.add_argument("--pairs", type=int, choices=(1, 2), default=2)
    for name in ("status", "cancel"):
        commands.add_parser(name).add_argument("run_id")
    commands.add_parser("report").add_argument("experiment_id")
    commands.add_parser("reconcile-report").add_argument("experiment_id")
    commands.add_parser("_invoke", help=argparse.SUPPRESS).add_argument("--request", type=Path, required=True)
    args = parser.parse_args()
    runner = CodexRunner(args.root)
    if args.command == "_invoke":
        data = read_json(args.request)
        raw = data["request"]
        raw["policy"] = ExecutionPolicy(**raw["policy"])
        req = RunRequest(**raw)
        handle = runner.resume(req, data["thread"]) if data["thread"] else runner.start(req)
        print(json.dumps(runner.wait(handle, req.policy.timeout_seconds + 45)))
        return 0
    if args.command in {"status", "cancel"}:
        print(json.dumps(getattr(runner, args.command)(args.run_id), indent=2))
        return 0
    if args.command == "report":
        from manim_studio.agents.store import safe_id
        print(json.dumps(read_json(runner.store.root / "experiments" / safe_id(args.experiment_id) / "report.json"), indent=2))
        return 0
    if args.command == "reconcile-report":
        print(reconcile_report(runner, args.experiment_id))
        return 0
    policy = ExecutionPolicy(model=args.model, reasoning=args.reasoning, timeout_seconds=args.timeout)
    if args.command == "probe":
        report = runner.probe(policy)
        print(json.dumps({key: value for key, value in report.items() if key != "observations"}, indent=2))
        return 0
    experiment = Experiment(args.root, policy, args.budget)
    try:
        experiment.report["probe"] = runner.probe(policy)
        if args.command in {"isolation", "all"}:
            isolation(experiment)
        if args.command in {"compare", "all"}:
            compare(experiment, args.pairs)
        experiment.report["finished_at"] = now()
        experiment.report["all_invocation_usage"] = aggregate(experiment.report["runs"])
        experiment.save()
    except Exception as exc:
        experiment.report.update(checkpoint="no-go", error={"code": getattr(exc, "code", "unexpected"), "message": str(exc)}, finished_at=now())
        experiment.save()
        print(f"Experiment failed: {exc}", file=sys.stderr)
        print(experiment.directory / "report.json")
        return 1
    print(experiment.directory / "report.json")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except RunnerError as error:
        print(json.dumps({"error": error.code, "message": str(error)}), file=sys.stderr)
        sys.exit(1)
