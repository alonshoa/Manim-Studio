"""Durable serial orchestration. Models own proposals; Python owns transitions."""
from __future__ import annotations

from copy import deepcopy
from contextlib import nullcontext
import ast
import json
from pathlib import Path

from manim_studio.agents import CodexRunner, ExecutionPolicy, RunRequest
from manim_studio.agents.contracts import RunnerError, TERMINAL
from manim_studio.agents.store import RunStore, digest, now, read_json, safe_id, write_json
from .artifacts import ApprovalView, ArtifactRepository
from .context import ContextBuilder, ContextSelection, source_snapshot
from .contracts import (FEEDBACK, ROLE_KIND, WorkflowError, has_blockers, output_schema, role_contract, semantic,
                        validate, validate_output)
from .production import ProductionAdapter
from .role_skills import binding
from .store import WorkflowStore
from .revisions import RevisionController, CASE_ACTIONS, record_event
from .dependencies import compare, closure, design_payload, reference_proof
from . import telemetry
from . import delivery
from . import registration, project_references
from .runtime_references import runtime_cards

STAGES = ("intent", "design", "production")
ROLES = {"intent": "director", "design": "designer", "production": "creator"}
SETTLED = {"applied", "abandoned"}


class WorkflowController(RevisionController):
    def __init__(self, root, *, runner=None, production=None, budget_bytes=100_000):
        self.store = WorkflowStore(root)
        self.runner = runner if runner is not None else CodexRunner(self.store.root)
        self.production = production
        self.budget_bytes = budget_bytes

    def repo(self, state):
        return ArtifactRepository(self.store.directory(state["workflow_id"]) / "artifacts",
                                  state["project_id"], state["workflow_id"])

    def adapter(self, state):
        return self.production or ProductionAdapter(state["project_root"], state["catalog_path"])

    def start(self, project, *, model, command_id, reasoning="medium", contract_set="legacy-v1"):
        safe_id(command_id)
        if project.get("mode") not in {"guided", "flexible"}:
            raise WorkflowError("mode_required", "Select Guided or Flexible explicitly")
        policy = ExecutionPolicy(model=model, reasoning=reasoning)
        policy.validate()
        project = deepcopy(project)
        project["root"] = str(Path(project["root"]).resolve())
        if contract_set not in {"legacy-v1", "specialization-v1"}:
            raise WorkflowError("unsupported_version", "Unknown workflow contract set")
        specialized = contract_set == "specialization-v1"
        semantic("project", project, 2 if specialized else 1)
        workflow_id = "w-" + digest({"root": project["root"], "command_id": command_id})[:24]
        identity = {"project": project, "policy": policy.__dict__}
        if specialized:
            identity["contract_set"] = contract_set
        request_hash = digest(identity)
        with self.store.lock(workflow_id):
            path = self.store.directory(workflow_id) / "state.json"
            if path.exists():
                state = self.store.load(workflow_id)
                if state["start_hash"] != request_hash:
                    raise WorkflowError("command_conflict", "Start command ID reused with different content")
                return self.summary(state)
            state = {"schema_version": 2, "workflow_id": workflow_id,
                     "project_id": "p-" + digest(project["root"])[:24], "start_hash": request_hash,
                     "project_root": project["root"], "catalog_path": project["catalog_path"],
                     "mode": project["mode"], "policy": policy.__dict__, "policy_version": 1,
                     "skill_bindings": {r: binding(r, project["mode"])["fingerprint"] for r in ROLE_KIND},
                     "generation": 0, "lifecycle": "ACTIVE", "cursor": "intent", "created_at": now(),
                     "stages": {s: {"status": "PENDING", "proposed": [], "approved": [], "tasks": []}
                                for s in STAGES}, "tasks": {}, "approved_refs": {}, "approvals": [],
                     "commands": {}, "effects": {}, "last_error": None,
                     "research": {"enabled_by_workflow": False, "consent": "separate_existing_lifecycle"},
                     "cases": {}, "editions": {}, "events": [], "current_edition": None,
                     "reuse_attestations": {}, "rollback_plan": None, "dependency_evidence": {}}
            if specialized:
                state.update(schema_version=3, contract_set=contract_set,
                             quality_acceptances={},
                             project_kind=project["project_kind"], didactic_scope=project["didactic_scope"])
                state["skill_bindings"] = self._bindings(state)
            repo = self.repo(state)
            ref = repo.publish("project", "project", project, [], actor="user", role="operator", task_id="start",
                               payload_version=2 if specialized else 1)
            state["project_ref"] = ref
            state["approved_refs"]["project"] = ref
            self._task(state, "intent", [ref])
            record_event(state, "workflow.started", actor="user", project_ref=ref)
            self.store.save(state)
        delivery.register(state, self.store.root)
        return self.summary(state)

    def _task(self, state, stage, dependencies, scene_ref=None, phase=None):
        number = len(state["tasks"]) + 1
        task_id = f"{stage}-{number}"
        task = {"task_id": task_id, "stage": stage, "role": ROLES[stage], "state": "READY",
                "dependencies": deepcopy(dependencies), "dependency_fingerprint": digest(dependencies),
                "scene_ref": scene_ref, "attempts": [], "thread_ref": None, "proposed": [],
                "feedback": [], "answers": [], "context_requests": [], "previous_proposal": None,
                "production": None, "error": None}
        if state.get("contract_set") == "specialization-v1":
            task["phase"] = phase or {"intent": "intent", "design": "didactic" if state["didactic_scope"] == "lesson" else "visual",
                             "production": "production"}[stage]
        state["tasks"][task_id] = task
        state["stages"][stage]["tasks"].append(task_id)
        state["stages"][stage]["status"] = "WORKING"
        return task

    def _view(self, state):
        return ApprovalView(self.repo(state), state["approved_refs"], state["reuse_attestations"],
                            state.get("quality_acceptances") if state.get("contract_set") == "specialization-v1" else None)

    def _current(self, state, task_id=None):
        if task_id:
            task = state["tasks"].get(task_id)
            if not task or task_id not in state["stages"][task["stage"]]["tasks"]:
                raise WorkflowError("invalid_task", str(task_id))
            return task
        tasks = [state["tasks"][t] for t in state["stages"][state["cursor"]]["tasks"]]
        return next((t for t in tasks if t["state"] != "APPROVED"), tasks[-1] if tasks else None)

    def _deps(self, state, task):
        self._view(state).fingerprint(task["dependencies"])
        current = binding(task["role"], state["mode"], **self._profile(state, task))["fingerprint"]
        key = self._profile_key(state, task)
        if current != state["skill_bindings"][key]:
            raise WorkflowError("skill_changed", "Pinned role skill changed; start a new workflow")

    def _profile(self, state, task):
        if state.get("contract_set") != "specialization-v1":
            return {}
        return {"contract_set": state["contract_set"], "phase": task["phase"],
                "project_kind": state["project_kind"], "didactic_scope": state["didactic_scope"]}

    def _output_options(self, state, task):
        return {k: v for k, v in self._profile(state, task).items() if k in {"contract_set", "phase"}}

    def _profile_key(self, state, task):
        return f"{task['role']}/{task['phase']}" if state.get("contract_set") == "specialization-v1" else task["role"]

    def _bindings(self, state):
        if state.get("contract_set") != "specialization-v1":
            return {r: binding(r, state["mode"])["fingerprint"] for r in ROLE_KIND}
        profiles = [("director", "intent"), ("designer", "visual"), ("creator", "production")]
        if state["didactic_scope"] == "lesson":
            profiles.append(("designer", "didactic"))
        return {f"{r}/{p}": binding(r, state["mode"], **self._profile(state, {"phase": p}))["fingerprint"]
                for r, p in profiles}

    def _invalidate(self, state, stage):
        # Coarse bundle invalidation is deliberate in v1. Preserve history, block its reuse.
        for name in STAGES[STAGES.index(stage):]:
            record = state["stages"][name]
            for ref in record["approved"]:
                state["approved_refs"].pop(ref["artifact_id"], None)
            for task_id in record["tasks"]:
                task = state["tasks"][task_id]
                task["state"] = "SUPERSEDED"
                for attempt in task["attempts"]:
                    attempt["superseded"] = True
            record.update(status="STALE", proposed=[], approved=[], tasks=[])
        state["cursor"] = stage

    def _active_attempts(self, state):
        return [(t, a) for t in state["tasks"].values() for a in t["attempts"]
                if not a["consumed"]]

    def _task_actions(self, state, task):
        actions = {"READY": ["advance", "import"], "DISPATCH_PENDING": ["advance"],
                   "REVIEW_REQUIRED": ["approve", "revise", "reject", "import"],
                   "WAITING_CONTEXT": ["supply-context"], "FAILED": ["retry", "continue-task"],
                   "INTERRUPTED": ["retry", "continue-task"], "BLOCKED": ["advance"],
                   "APPROVED": ["revise"]}.get(task["state"], [])[:]
        if task.get("phase") == "didactic" and task["proposed"] and "approve" in actions:
            plan = self.repo(state).get(task["proposed"][0])["payload"]
            if plan["gate"]["status"] != "READY":
                actions.remove("approve")
        if task["role"] == "creator" and task["state"] == "REVIEW_REQUIRED":
            if not task["production"] or not task["production"].get("preview"):
                actions.remove("approve")
            actions.insert(0, "preview")
        if any(e["task_id"] == task["task_id"] and e["kind"] != "dispatch" and e["status"] not in SETTLED
               for e in state["effects"].values()):
            actions = [a for a in actions if a not in {"preview", "approve", "revise", "reject", "import"}]
        return actions

    def _record_command(self, state, command_id, request_hash):
        state["generation"] += 1
        state["commands"][command_id] = {"hash": request_hash, "generation": state["generation"]}
        state["last_error"] = None

    def command(self, workflow_id, action, *, command_id, expected_generation, **args):
        safe_id(command_id)
        request_hash = digest({"action": action, "args": args, "expected_generation": expected_generation})
        before = self.store.load(workflow_id)
        replay = command_id in before["commands"]
        if not replay and before["generation"] != expected_generation:
            raise WorkflowError("stale_generation", f"Expected generation {before['generation']}")
        if action == "research-bind" and not replay:
            from manim_studio.research_workflow import WorkflowResearch
            prepared = WorkflowResearch(args.get("research_root") or before["project_root"]).prepare(before, self.store.root,
                session_id=args.get("session_id"), expected_revision=args.get("session_revision"),
                consent=args.get("consent"), operator_thread_id=args.get("operator_thread_id"),
                experiment=args.get("experiment"), required=args.get("required", True), command_id=command_id)
            prepared["prior_editions"] = list(before["editions"])
            prepared["baseline_refs"] = list(before["approved_refs"].values())
            prepared["baseline_edition"] = before["current_edition"]
            args["prepared_binding"] = prepared
        if action == "research-unbind" and not replay and telemetry.service(before):
            telemetry.service(before).close(before["research"]["binding"]["binding_id"])
        if action == "quality-report" and not replay:
            if not telemetry.service(before):
                raise WorkflowError("research_binding_missing", "Bind research before quality reporting")
            report = args.get("report")
            if not isinstance(report, dict):
                raise WorkflowError("invalid_quality_report", "Provide a structured report")
            if report.get("ref") not in before["approved_refs"].values():
                raise WorkflowError("stale_approval", "Report quality against an exact approved ref")
            telemetry.service(before).quality(before["research"]["binding"]["binding_id"], report, command_id=command_id)
        operation_permit = telemetry.permit(before) if not replay else None
        if (not replay and operation_permit and before["research"]["binding"].get("required")
                and action in {"preview", "approve", "delivery-render", "delivery-build", "delivery-export"}):
            capture_status = telemetry.sync(self, before)
            if not capture_status["content_ready"]:
                raise WorkflowError("content_not_ready", "Resolve pending research content before this operation")
        execution_guard = (RunStore(self.store.directory(workflow_id) / "execution").lock()
                           if action == "abandon-effect" else nullcontext())
        with execution_guard:
            self._commit_command(workflow_id, action, command_id, expected_generation, args, request_hash, operation_permit)
        if action != "abandon-effect":
            # Never hold workflow metadata lock while calling runner or project services.
            self._perform(workflow_id, command_id)
        return self.status(workflow_id)

    def _commit_command(self, workflow_id, action, command_id, expected_generation, args, request_hash, operation_permit=None):
        with self.store.lock(workflow_id):
            state = self.store.load(workflow_id)
            state["research"]["permit"] = deepcopy(operation_permit)
            previous = state["commands"].get(command_id)
            if previous:
                if previous["hash"] != request_hash:
                    raise WorkflowError("command_conflict", "Command ID reused with different content")
            else:
                if state["generation"] != expected_generation:
                    raise WorkflowError("stale_generation", f"Expected generation {state['generation']}")
                publications = []
                if action == "supply-context" and "share_refs" in args:
                    task = self._current(state, args.get("task_id"))
                    if not task or task["state"] != "WAITING_CONTEXT" or task["role"] != "creator":
                        raise WorkflowError("invalid_transition", "Only waiting Creators can share references")
                    publications = project_references.prepare(
                        self.store, state, task, self._targets(state, task), args["share_refs"], command_id)
                self._transition(state, action, command_id, args)
                self._record_command(state, command_id, request_hash)
                state["commands"][command_id]["action"] = action
                record_event(state, "command." + action, actor="user", command_id=command_id, arguments=args)
                baseline = digest(self.store.load(workflow_id))
        if previous:
            return
        # SQLite and workflow write locks never nest. Uncommitted seals remain
        # prepared evidence; they cannot become transitions without the state CAS.
        if operation_permit:
            research = telemetry.service(state)
            seals = state["research"].setdefault("seals", {})
            for event in state["events"]:
                if event.get("capture") == operation_permit and event["id"] not in seals:
                    sealed = research.seal(operation_permit["binding_id"], event["id"], event, operation_permit)
                    if sealed:
                        seals[event["id"]] = sealed
        with self.store.lock(workflow_id):
            if digest(self.store.load(workflow_id)) != baseline:
                raise WorkflowError("stale_generation", "Workflow changed while sealing command evidence")
            if publications:
                project_references.publish(self.store, state, publications, command_id)
            else:
                self.store.save(state)

    def _targets(self, state, task):
        repo = self.repo(state)
        return {repo.get(r)["payload"]["target"]
                for r in task.get("coupled_scene_refs", [task["scene_ref"]])}

    def _references(self, state, targets, style):
        adapter = self.adapter(state)
        entries = {target: adapter.entry(target) for target in targets}
        return {"runtime": runtime_cards(entries, style),
                "project": project_references.resolve(self.store, state, targets)}

    def _current_references(self, state, task, deps=None):
        repo = self.repo(state)
        artifacts = (repo.get(r) for r in deps or task["dependencies"])
        style = next(a["payload"] for a in artifacts if a["kind"] == "style")
        return self._references(state, self._targets(state, task), style)

    @staticmethod
    def _previous_references(state, task):
        if task["attempts"]:
            effect = state["effects"][task["attempts"][-1]["effect_id"]]
            return effect.get("consumption", {}).get("references")

    def _check_references(self, state, task):
        previous = self._previous_references(state, task)
        if previous and previous != reference_proof(self._current_references(state, task)):
            raise WorkflowError("source_stale", "Creator references changed; prepare a new proposal")

    def _transition(self, state, action, command_id, args):
        lifecycle = state["lifecycle"]
        if action == "release-management":
            self._idle(state)
            return
        if action in {"delivery-render", "delivery-build", "delivery-export"}:
            edition = self._delivery_guard(state)
            task = self._current(state)
            effect_id = "delivery-" + command_id
            state["effects"][effect_id] = {"effect_id": effect_id, "kind": "delivery", "status": "prepared",
                "task_id": task["task_id"], "command_id": command_id, "operation": action.split("-")[1],
                "edition_id": edition["edition_id"], "edition_hash": edition["content_hash"],
                **{k: args[k] for k in ("profile", "target", "deck", "format") if k in args}}
            return
        if action == "research-bind":
            state["research"].update(binding=args["prepared_binding"], enabled_by_workflow=False)
            return
        if action == "research-unbind":
            state["research"] = {"enabled_by_workflow": False, "consent": "separate_existing_lifecycle"}
            return
        if action in {"research-sync", "quality-report"}:
            return
        if action in CASE_ACTIONS:
            if lifecycle not in {"ACTIVE", "COMPLETED"}:
                raise WorkflowError("invalid_transition", "Resume the workflow before revision")
            if action == "rollback":
                args = {**args, "rollback_command_id": command_id}
            self._revision_command(state, action, args)
            if action in {"approve-plan", "rollback"}:
                state["lifecycle"] = "ACTIVE"
            return
        if action == "cancel":
            if lifecycle not in {"COMPLETED", "CANCELLED"}:
                state["lifecycle"] = "CANCELLING"
            return
        if action == "pause" and lifecycle == "ACTIVE":
            state["lifecycle"] = "PAUSED"
            return
        if action == "resume" and lifecycle == "PAUSED":
            state["lifecycle"] = "ACTIVE"
            return
        if lifecycle != "ACTIVE":
            raise WorkflowError("invalid_transition", f"{action} not allowed while {lifecycle}")
        if action == "start-production":
            if state.get("contract_set") != "specialization-v1":
                raise WorkflowError("invalid_transition", "Explicit production setup applies to specialization workflows")
            self._idle(state)
            if state["stages"]["design"]["status"] != "APPROVED" or state["stages"]["production"]["tasks"]:
                raise WorkflowError("invalid_transition", "Approve Design and start production only once")
            repo = self.repo(state)
            design_ref = next(r for r in state["stages"]["design"]["approved"] if repo.get(r)["kind"] == "design")
            record = state.get("registrations", {}).get(digest(design_ref))
            if not record:
                raise WorkflowError("approval_required", "Register the approved Design before production")
            style = next(r for r in repo.get(design_ref)["dependencies"] if repo.get(r)["kind"] == "style")
            groups = {}
            for ref in record["scene_refs"].values():
                spec = self._view(state).require(ref)["payload"]
                source_snapshot(state["project_root"], spec["source_path"], spec["base_checksum"])
                groups.setdefault(spec["source_path"], []).append(ref)
            for refs in groups.values():
                task = self._task(state, "production", [state["project_ref"], *state["stages"]["intent"]["approved"], design_ref, style, *refs], scene_ref=refs[0])
                task.update(scene_ids=[repo.get(r)["payload"]["scene_id"] for r in refs], coupled_scene_refs=refs)
            record_event(state, "production.prepared", actor="orchestrator", task_ids=state["stages"]["production"]["tasks"])
            return
        if action == "revise-diagnostic":
            self._idle(state)
            task = self._current(state, args.get("task_id"))
            if not task or task["role"] != "creator" or not task["proposed"]:
                raise WorkflowError("invalid_task", "Select a Creator candidate for diagnostic revision")
            if any(c["state"] not in {"RESOLVED", "CANCELLED", "SUPERSEDED"} and c["task_ids"] and
                   task["task_id"] not in c["task_ids"] for c in state["cases"].values()):
                raise WorkflowError("revision_conflict", "Resolve the active revision before changing another scope")
            diagnostic = args.get("diagnostic")
            if not isinstance(diagnostic, dict) or set(diagnostic) != {"criterion_id", "message", "evidence_ref"} or not all(isinstance(v, str) and v for v in diagnostic.values()):
                raise WorkflowError("invalid_contract", "Provide criterion_id, message and evidence_ref")
            case_id = "diagnostic-" + digest([command_id, task["task_id"]])[:24]
            case = {"case_id": case_id, "state": "WORKING", "feedback": [], "diagnostics": [deepcopy(diagnostic)],
                    "base_edition": state["current_edition"], "route": {"stage": "production", "scene_ids": task.get("scene_ids", []), "actor": "orchestrator"},
                    "plans": [], "task_ids": [task["task_id"]], "outcome": None, "historical": False}
            prior_case = state["cases"].get(task.get("case_id"))
            if prior_case and prior_case["state"] not in {"RESOLVED", "CANCELLED", "SUPERSEDED"}:
                case_id, case = prior_case["case_id"], prior_case
                case.setdefault("diagnostics", []).append(deepcopy(diagnostic))
                case["state"] = "WORKING"
            # Reuse the local revision mutation without fabricating human feedback.
            for ref in task["proposed"]:
                state["approved_refs"].pop(ref["artifact_id"], None)
            state["stages"]["production"]["approved"] = [r for r in state["stages"]["production"]["approved"] if r not in task["proposed"]]
            task.update(previous_proposal=self.repo(state).get(task["proposed"][0])["payload"], proposed=[], production=None,
                        state="READY", case_id=case_id)
            task.setdefault("diagnostics", []).append(deepcopy(diagnostic))
            state["cases"][case_id] = case
            state["stages"]["production"]["status"] = "WORKING"
            record_event(state, "diagnostic.revision", actor="orchestrator", case_id=case_id, task_id=task["task_id"], diagnostic=diagnostic)
            return
        if action in {"plan-registration", "register-scenes"}:
            if state.get("contract_set") != "specialization-v1":
                raise WorkflowError("invalid_transition", "Registration requires specialization contracts")
            if self._active_attempts(state) or any(e["status"] not in SETTLED for e in state["effects"].values()):
                raise WorkflowError("effect_uncertain", "Resolve pending work before registration planning")
            if action == "plan-registration":
                state["registration_plan"] = registration.make_plan(self, state)
                record_event(state, "registration.planned", actor="orchestrator", plan=state["registration_plan"])
            else:
                plan = state.get("registration_plan")
                if not plan or plan["plan_hash"] != args.get("plan_hash") or plan["generation"] != state["generation"]:
                    raise WorkflowError("stale_plan", "Review and approve the exact current registration plan")
                self._view(state).require(plan["design_ref"])
                current = next((r for r in state["stages"]["design"]["approved"] if self.repo(state).get(r)["kind"] == "design"), None)
                if current != plan["design_ref"]:
                    raise WorkflowError("stale_plan", "Approved Design changed after registration planning")
                effect_id = "register-" + digest([state["workflow_id"], command_id])[:24]
                design_task = next(t for t in state["tasks"].values() if plan["design_ref"] in t["proposed"])
                state["effects"][effect_id] = {"effect_id": effect_id, "kind": "register-scenes", "status": "prepared",
                    "command_id": command_id, "task_id": design_task["task_id"], "plan": deepcopy(plan)}
                state["approvals"].append({"actor": "user", "kind": "registration", "plan_hash": plan["plan_hash"],
                                           "command_id": command_id, "refs": [plan["design_ref"]], "timestamp": now()})
            return
        if action == "recover-effect":
            effect = state["effects"].get(args.get("effect_id"))
            if not effect or effect["status"] in SETTLED:
                raise WorkflowError("invalid_transition", "No pending effect to recover")
            effect["command_id"] = command_id
            return
        if action == "abandon-effect":
            effect = state["effects"].get(args.get("effect_id"))
            if not effect or effect["kind"] == "dispatch" or effect["status"] in SETTLED:
                raise WorkflowError("invalid_transition", "Select an unsettled project effect")
            if effect["kind"] == "register-scenes":
                raise WorkflowError("effect_uncertain", "Registration may have reserved ownership or written files; recover the effect explicitly")
            effect["status"] = "abandoned"
            task = state["tasks"][effect["task_id"]]
            task.update(state="REVIEW_REQUIRED", production=None)
            return
        task = self._current(state, args.get("task_id"))
        if action == "finish":
            self._delivery_guard(state)
            if any(s["status"] != "APPROVED" for s in state["stages"].values()) or any(
                    e["status"] not in SETTLED for e in state["effects"].values()):
                raise WorkflowError("invalid_transition", "All stages and effects must be complete")
            state["lifecycle"] = "COMPLETED"
            return
        if action == "set-timeout":
            self._idle(state)
            value = args.get("timeout_seconds")
            if type(value) not in (int, float) or not 0 < value <= 3600:
                raise WorkflowError("invalid_policy", "Timeout must be a number in (0, 3600]")
            candidate = {**state["policy"], "timeout_seconds": value}
            ExecutionPolicy(**candidate).validate()
            previous = state["policy"]["timeout_seconds"]
            previous_policy_hash = digest(state["policy"])
            state["policy"] = candidate
            for item in state["tasks"].values():
                item["thread_ref"] = None
            record_event(state, "policy.timeout_changed", actor="user", previous=previous,
                         timeout_seconds=value, previous_policy_hash=previous_policy_hash,
                         policy_hash=digest(candidate))
            return
        if action == "set-mode":
            mode = args.get("mode")
            if mode not in {"guided", "flexible"}:
                raise WorkflowError("mode_required", "Explicit Guided or Flexible required")
            if self._active_attempts(state):
                raise WorkflowError("invalid_transition", "Reconcile or cancel runs before changing mode")
            if any(e["status"] not in SETTLED for e in state["effects"].values()):
                raise WorkflowError("effect_uncertain", "Resolve project effects before changing mode")
            state["mode"] = mode
            state["skill_bindings"] = self._bindings(state)
            # Existing project provenance remains immutable; execution mode is explicit in packet.
            for t in state["tasks"].values():
                t["thread_ref"] = None
            if state.get("contract_set") == "specialization-v1" and mode == "guided":
                for tid in list(state["stages"]["design"]["tasks"]):
                    candidate = state["tasks"][tid]
                    if candidate.get("phase") == "didactic" and candidate["state"] == "APPROVED" and not any(
                            candidate["proposed"] == a["refs"] for a in state["approvals"]):
                        self._invalidate(state, "design")
                        candidate["state"] = "REVIEW_REQUIRED"
                        state["stages"]["design"].update(tasks=[tid], proposed=list(candidate["proposed"]), status="REVIEW_REQUIRED")
                        break
            return
        if task is None:
            raise WorkflowError("invalid_transition", "No task available")
        self._deps(state, task)
        case = state["cases"].get(task.get("case_id"))
        if case and case["state"] == "IMPACT_REVIEW" and action in {"advance", "approve", "preview"}:
            raise WorkflowError("impact_review_required", "Approve the expanded actual impact first")
        if action not in self._task_actions(state, task):
            if action == "approve" and task["role"] == "creator" and task["state"] == "REVIEW_REQUIRED":
                raise WorkflowError("preview_required", "Approve exact preview evidence after preview")
            raise WorkflowError("invalid_transition", f"{action} not allowed for {task['state']}")
        if task["role"] == "creator" and action in {"approve", "preview"}:
            self._check_references(state, task)
        if action in {"retry", "continue-task"}:
            if task["state"] not in {"FAILED", "INTERRUPTED"}:
                raise WorkflowError("invalid_transition", "Only failed/interrupted tasks can be retried")
            if state.get("contract_set") == "specialization-v1" and task.get("error"):
                diagnostic = {"criterion_id": task["error"]["code"],
                              "message": task["error"].get("message", task["error"]["code"])[:6000],
                              "evidence_ref": "run:" + str(task["attempts"][-1].get("run_id"))}
                if diagnostic not in task.get("diagnostics", []):
                    task.setdefault("diagnostics", []).append(diagnostic)
                    record_event(state, "diagnostic.recorded", actor="service", task_id=task["task_id"], diagnostic=diagnostic)
            if action == "retry":
                task["thread_ref"] = None
            elif not task["thread_ref"]:
                raise WorkflowError("resume_unavailable", "Explicit retry required when thread identity is missing")
            task.update(state="READY", error=None)
        elif action == "supply-context":
            if task["state"] != "WAITING_CONTEXT":
                raise WorkflowError("invalid_transition", "Task is not waiting for context")
            answers = args.get("answers")
            if not isinstance(answers, list) or not all(isinstance(a, dict) and set(a) == {"id", "answer"}
                    and isinstance(a["answer"], str) and a["answer"] for a in answers):
                raise WorkflowError("invalid_contract", "Provide answers as [{id, answer}]")
            required = {q["id"] for q in task["context_requests"] if q["blocking"]}
            if state.get("contract_set") == "specialization-v1":
                ids = [a.get("id") for a in answers]
                known = {q["id"] for q in task["context_requests"]}
                if any(not isinstance(i, str) for i in ids) or len(ids) != len(set(ids)) or not set(ids) <= known:
                    raise WorkflowError("invalid_contract", "Context answers must uniquely address current request IDs")
            if not required <= {a["id"] for a in answers}:
                raise WorkflowError("context_required", "Missing blocking answers")
            task["answers"].extend(answers)
            task.update(state="READY", context_requests=[])
        elif action in {"revise", "reject"}:
            if any(c["state"] not in {"RESOLVED", "CANCELLED", "SUPERSEDED"} and c["task_ids"]
                   and task["task_id"] not in c["task_ids"] for c in state["cases"].values()):
                raise WorkflowError("revision_conflict", "Resolve or replan the active revision before changing another scope")
            feedback = args.get("feedback")
            validate(FEEDBACK, feedback)
            if feedback["artifact"] not in task["proposed"]:
                raise WorkflowError("stale_approval", "Feedback must address the current proposal")
            previous = self.repo(state).get(task["proposed"][0])["payload"]
            thread = task["thread_ref"]
            dependencies = task["dependencies"]
            stage = task["stage"]
            scene_ref = task["scene_ref"]
            if self._active_attempts(state):
                raise WorkflowError("invalid_transition", "Wait for active runs before revising upstream")
            if any(e["status"] not in SETTLED for e in state["effects"].values()):
                raise WorkflowError("effect_uncertain", "Resolve pending effects before revision")
            # Keep the same task identity only when its dependencies and skill are unchanged.
            if stage == "production":
                for ref in task["proposed"]:
                    state["approved_refs"].pop(ref["artifact_id"], None)
                state["stages"][stage]["approved"] = [r for r in state["stages"][stage]["approved"]
                                                        if r not in task["proposed"]]
                for attempt in task["attempts"]:
                    attempt["superseded"] = True
            elif task.get("phase") in {"didactic", "visual"}:
                # Keep the accepted didactic dependency when revising only visual design.
                previous_refs = list(state["stages"][stage]["approved"])
                old_tasks = list(state["stages"][stage]["tasks"])
                self._invalidate(state, stage)
                for dep in dependencies:
                    if dep in previous_refs:
                        state["approved_refs"][dep["artifact_id"]] = dep
                        state["stages"][stage]["approved"].append(dep)
                retained = [tid for tid in old_tasks if tid != task["task_id"] and
                            any(r in dependencies for r in state["tasks"][tid]["proposed"])]
                for tid in retained:
                    state["tasks"][tid]["state"] = "APPROVED"
                state["stages"][stage]["tasks"] = [*retained, task["task_id"]]
            else:
                self._invalidate(state, stage)
                state["stages"][stage]["tasks"] = [task["task_id"]]
            state["stages"][stage]["status"] = "WORKING"
            task.update(state="READY" if action == "revise" else "BLOCKED", proposed=[], production=None,
                        previous_proposal=previous, thread_ref=thread, dependencies=dependencies, scene_ref=scene_ref)
            task["feedback"].append(feedback)
        elif action == "advance":
            if task["state"] == "DISPATCH_PENDING":
                # A new explicit operator command may finish an earlier interrupted dispatch.
                state["effects"][task["attempts"][-1]["effect_id"]]["command_id"] = command_id
                return
            if task["state"] == "BLOCKED" and task["feedback"]:
                task["state"] = "READY"
            if task["state"] != "READY":
                raise WorkflowError("invalid_transition", "Task must be READY")
            if self._active_attempts(state):
                raise WorkflowError("runner_busy", "Another attempt is active")
            answers = deepcopy(task["answers"])
            if task["role"] == "designer" and state.get("contract_set") != "specialization-v1":
                project = self.repo(state).get(state["project_ref"])["payload"]
                registrations = []
                for target in project["targets"]:
                    entry = self.adapter(state).entry(target)
                    registrations.append({"target": target, "class_name": entry.class_name,
                                          "source_path": entry.source_path})
                answers.append({"id": "registered-targets", "answer":
                    json.dumps(registrations, ensure_ascii=False)})
            sources = []
            if task["role"] == "creator":
                scene = self.repo(state).get(task["scene_ref"])["payload"]
                source = self.adapter(state).source(scene["target"])
                if source["path"] != scene["source_path"]:
                    raise WorkflowError("source_stale", "Scene source differs from registered target")
                sources = [{"path": source["path"], "sha256": source["sha256"]}]
                specs = [self.repo(state).get(r)["payload"] for r in task.get("coupled_scene_refs", [task["scene_ref"]])]
                selected = {source["path"]: source["sha256"]}
                for spec in specs:
                    for path, sha in state["dependency_evidence"].get(spec["scene_id"], {}).items():
                        if path in spec["code_references"]:
                            if path in selected and selected[path] != sha:
                                raise WorkflowError("source_stale", "Coupled scenes disagree about a selected code checksum")
                            selected[path] = sha
                sources = [{"path": path, "sha256": sha} for path, sha in selected.items()]
            builder = ContextBuilder(self.repo(state), state["project_root"], self.budget_bytes,
                                     references=lambda targets, style: self._references(state, targets, style))
            working = {"feedback": task["feedback"], "answers": answers,
                       "previous_proposal": task["previous_proposal"], "mode": state["mode"]}
            if state.get("contract_set") == "specialization-v1":
                working["diagnostics"] = task.get("diagnostics", [])
            selection = ContextSelection(task["task_id"], task["role"], state["mode"], task["dependencies"],
                                         sources=sources, local_working=working, **self._profile(state, task))
            context = builder.build(selection, self._view(state))
            if task["role"] == "creator" and task["attempts"]:
                prior = self._previous_references(state, task)
                current = context["manifest"]["consumption"]["references"]
                if not prior or prior["runtime"] != current["runtime"] or any(
                        r not in current["project"] for r in prior["project"]):
                    # A revoked excerpt cannot be removed from the old model thread.
                    task.update(thread_ref=None, previous_proposal=None)
                    working["previous_proposal"] = None
                    context = builder.build(selection, self._view(state))
            request_id = f"{state['workflow_id']}-{task['task_id']}-{len(task['attempts']) + 1}"
            request = RunRequest(state["project_id"], task["task_id"], task["role"], context["text"],
                                 output_schema(task["role"], **self._output_options(state, task)), ExecutionPolicy(**state["policy"]), request_id)
            packet_dir = self.store.directory(state["workflow_id"]) / "packets" / request_id
            write_json(packet_dir / "packet.json", context)
            effect = {"effect_id": request_id, "kind": "dispatch", "command_id": command_id,
                      "task_id": task["task_id"], "status": "prepared", "request": request.to_dict(),
                      "thread_ref": task["thread_ref"], "packet_hash": context["manifest"]["packet_hash"],
                      "consumption": deepcopy(context["manifest"]["consumption"])}
            effect.update(case_id=task.get("case_id"), scene_id=(self.repo(state).get(task["scene_ref"])["payload"]["scene_id"]
                          if task["scene_ref"] else None), stage=task["stage"])
            state["effects"][request_id] = effect
            task["attempts"].append({"effect_id": request_id, "run_id": None, "directory": None,
                                     "consumed": False, "superseded": False})
            task["state"] = "DISPATCH_PENDING"
        elif action == "import":
            if task["state"] not in {"READY", "REVIEW_REQUIRED"}:
                raise WorkflowError("invalid_transition", "Cannot import while task is active")
            result = {"outcome": "proposal", "proposal": args.get("payload"), "context_requests": []}
            task["production"] = None
            self._import(state, task, validate_output(task["role"], result, **self._output_options(state, task)), actor="user")
        elif action == "preview":
            if task["role"] != "creator" or task["state"] != "REVIEW_REQUIRED":
                raise WorkflowError("invalid_transition", "Preview needs a Creator proposal")
            effect_id = "preview-" + command_id
            state["effects"][effect_id] = {"effect_id": effect_id, "kind": "preview",
                "command_id": command_id, "task_id": task["task_id"], "status": "prepared",
                "candidate_ref": task["proposed"][0], "proposal": task["production"]}
        elif action == "approve":
            if task["state"] != "REVIEW_REQUIRED" or args.get("refs") != task["proposed"]:
                raise WorkflowError("stale_approval", "Approve the exact current proposal bundle")
            for ref in task["proposed"]:
                artifact = self.repo(state).get(ref)
                if has_blockers(artifact["payload"]):
                    raise WorkflowError("context_required", "Blocking questions prevent approval")
            if task["role"] == "creator":
                proposal = task["production"]
                if not proposal or args.get("preview_hash") != digest(proposal["preview"]):
                    raise WorkflowError("preview_required", "Approve exact preview evidence")
                # verify again inside the adapter just before apply, outside this lock.
                effect_id = "apply-" + command_id
                state["effects"][effect_id] = {"effect_id": effect_id, "kind": "apply",
                    "command_id": command_id, "task_id": task["task_id"], "status": "prepared",
                    "proposal": deepcopy(proposal), "refs": deepcopy(task["proposed"])}
                task["state"] = "APPLY_PENDING"
            else:
                self._approve(state, task)
            state["approvals"].append({"actor": "user", "command_id": command_id,
                "refs": deepcopy(task["proposed"]), "dependencies": task["dependency_fingerprint"],
                "expected_generation": state["generation"], "timestamp": now()})
        else:
            raise WorkflowError("invalid_transition", action)

    def _import(self, state, task, result, *, actor, record=None, packet_hash=None):
        self._deps(state, task)
        if result["outcome"] == "needs_revision":
            cid = task.get("case_id") or f"escalation-{task['task_id']}-{len(task['attempts'])}"
            case = state["cases"].setdefault(cid, {"case_id": cid, "feedback": [], "base_edition": state["current_edition"],
                "route": None, "plans": [], "task_ids": [task["task_id"]], "outcome": None, "historical": False})
            case.update(state="ROUTE_REQUIRED", escalation=deepcopy(result["context_requests"]), escalated=True)
            task.update(state="BLOCKED", context_requests=deepcopy(result["context_requests"]), case_id=cid)
            state["stages"][task["stage"]]["status"] = "BLOCKED"
            record_event(state, "revision.escalated", actor="agent", case_id=cid, questions=result["context_requests"])
            return
        if result["outcome"] == "needs_context":
            if task["role"] == "creator" and result["context_requests"]:
                sent = self._previous_references(state, task) or {"project": []}
                available = project_references.resolve(self.store, state, self._targets(state, task))
                new = {r["id"] for r in available if not any(
                    p["fingerprint"] == digest(r) for p in sent["project"])}
                if all(q["information_type"] == "shared_helper" and q["scope"] in new
                       for q in result["context_requests"]):
                    task.update(state="READY", context_requests=[])
                    return
            task.update(state="WAITING_CONTEXT", context_requests=result["context_requests"])
            state["stages"][task["stage"]]["status"] = "WAITING_CONTEXT"
            return
        payload = result["proposal"]
        repo = self.repo(state)
        refs = []
        provenance = {"actor": actor, "role": task["role"], "task_id": task["task_id"],
                      "run_id": record["run_id"] if record else None,
                      "thread_id": record.get("thread_id") if record else None, "packet_hash": packet_hash}
        if task["role"] == "designer" and state.get("contract_set") == "specialization-v1":
            intent = next(repo.get(r)["payload"] for r in task["dependencies"] if repo.get(r)["kind"] == "intent")
            objectives = {o["id"] for o in intent["objectives"]}
            if task["phase"] == "didactic":
                declared = {o for s in payload["stages"] for o in s["objective_ids"]}
                assessed = {o for t in payload["transfer"] for o in t["objective_ids"]}
                if not (declared | assessed) <= objectives or (payload["gate"]["status"] == "READY" and assessed != objectives):
                    raise WorkflowError("invalid_contract", "Didactic plan must assess the approved objectives without inventing new ones")
                refs = [repo.publish(task["task_id"], "didactic_plan", payload, task["dependencies"], **provenance)]
            else:
                plans = [r for r in task["dependencies"] if repo.get(r)["kind"] == "didactic_plan"]
                if state["didactic_scope"] == "lesson" and (len(plans) != 1 or payload["didactic_ref"] != plans[0]):
                    raise WorkflowError("invalid_dependency", "Visual design must consume the exact accepted didactic plan")
                if state["didactic_scope"] != "lesson" and (payload["didactic_ref"] is not None or not payload["didactic_exemption"]):
                    raise WorkflowError("invalid_contract", "Nonlesson design must state the scoped didactic exemption")
                if {c["objective_id"] for c in payload["objectives_coverage"]} != objectives:
                    raise WorkflowError("invalid_contract", "Design must assess every approved Intent objective")
                stages = {s["id"] for s in repo.get(plans[0])["payload"]["stages"]} if plans else set()
                if any(not set(s["didactic_stage_ids"]) <= stages for s in payload["scenes"]):
                    raise WorkflowError("invalid_contract", "Unknown didactic stage in logical scene")
                style = repo.publish(f"style-{task['task_id']}", "style", payload["style"], task["dependencies"], **provenance)
                design = repo.publish(task["task_id"], "design", payload, [*task["dependencies"], style], payload_version=2, **provenance)
                refs = [design, style]
        elif task["role"] == "designer":
            case = state["cases"].get(task.get("case_id"))
            if case and case.get("baseline_design"):
                actual = compare(case["baseline_design"], payload)
                base = state["editions"].get(case["base_edition"], {}).get("selection", {}).get("dependency_evidence", {})
                changed = [sid for sid in set(base) | set(state["dependency_evidence"])
                           if base.get(sid) != state["dependency_evidence"].get(sid)]
                valid_scenes = {s["scene_id"] for s in payload["scenes"]}
                if changed:
                    actual["affected"] = sorted(set(actual["affected"]) | set(closure(payload, set(changed) & valid_scenes)))
                    actual["unaffected"] = sorted(valid_scenes - set(actual["affected"]))
                case["actual_diff"] = actual
                if set(actual["affected"]) - set(case["plans"][-1]["affected"]):
                    case["state"] = "IMPACT_REVIEW"
            intent = next(repo.get(r)["payload"] for r in task["dependencies"] if repo.get(r)["kind"] == "intent")
            project = repo.get(state["project_ref"])["payload"]
            objectives = {o["id"] for o in intent["objectives"]}
            for scene in payload["scenes"]:
                if not set(scene["objective_ids"]) <= objectives or scene["target"] not in project["targets"]:
                    raise WorkflowError("invalid_contract", "Unknown objective or unregistered project target")
                entry = self.adapter(state).entry(scene["target"])
                if (scene["source_path"] != entry.source_path or scene["class_name"] != entry.class_name
                        or scene["scene_id"] != scene["target"].split("/")[-1]):
                    raise WorkflowError("invalid_contract", "Scene must preserve registered source/class")
            style = repo.publish("style", "style", payload["style"], task["dependencies"], **provenance)
            design = repo.publish("design", "design", payload, [*task["dependencies"], style], **provenance)
            refs = [design, style]
            by_scene = {}
            for scene in payload["scenes"]:
                deps = [design, style, *[by_scene[x] for x in scene["continuity"]["depends_on_scenes"]]]
                ref = repo.publish("scene-" + scene["scene_id"], "scene_task", scene, deps, **provenance)
                refs.append(ref)
                by_scene[scene["scene_id"]] = ref
        else:
            if task["role"] == "creator":
                scene = repo.get(task["scene_ref"])["payload"]
                if any(payload[k] != scene[k] for k in ("scene_id", "target", "source_path")):
                    raise WorkflowError("invalid_contract", "Candidate identity differs from scene task")
                if task.get("phase") == "production":
                    baseline = source_snapshot(state["project_root"], payload["source_path"], payload["base_checksum"])
                    try:
                        classes = {n.name for n in ast.parse(payload["source_text"]).body if isinstance(n, ast.ClassDef)}
                    except SyntaxError as exc:
                        raise WorkflowError("invalid_python", str(exc)) from exc
                    expected = {repo.get(r)["payload"]["class_name"] for r in task.get("coupled_scene_refs", [task["scene_ref"]])}
                    if not expected <= classes:
                        raise WorkflowError("invalid_contract", "Creator must preserve all registered group classes")
                    previous_tree = ast.parse(baseline["text"].lstrip('\ufeff'))
                    proposed_tree = ast.parse(payload["source_text"])
                    protected = [n for n in previous_tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.name not in expected]
                    proposed_nodes = {n.name: n for n in proposed_tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))}
                    if any(n.name not in proposed_nodes or ast.dump(n, include_attributes=False) != ast.dump(proposed_nodes[n.name], include_attributes=False) for n in protected):
                        raise WorkflowError("edit_scope_denied", "Escalate changes to unrelated classes or shared helper functions")
            kind, version = role_contract(task["role"], **self._output_options(state, task))
            if version == 2 and kind == "intent":
                project = repo.get(state["project_ref"])["payload"]
                if not set(project["constraints"]) <= set(payload["constraints"]):
                    raise WorkflowError("invalid_contract", "Intent must preserve explicit project constraints verbatim")
                prior = task.get("previous_proposal")
                if prior:
                    decisions = {d["id"]: d for d in payload["decisions"]}
                    for old in prior["decisions"]:
                        if old["status"] not in {"established", "accepted", "delegated", "superseded"}:
                            continue
                        new = decisions.get(old["id"])
                        if not new or any(new[k] != old[k] for k in ("value", "source", "evidence")):
                            raise WorkflowError("invalid_contract", "Revised Intent must preserve sourced decision history")
                        if new["status"] != old["status"] and new["status"] != "superseded":
                            raise WorkflowError("invalid_contract", "Settled decisions cannot silently become tentative")
            refs = [repo.publish(task["task_id"], kind, payload,
                                 task["dependencies"], payload_version=version, **provenance)]
        task.update(state="REVIEW_REQUIRED", proposed=refs, context_requests=[], error=None)
        capture = state["research"].get("permit")
        if capture:
            for ref in refs:
                state["research"].setdefault("captured_refs", {})[digest(ref)] = capture["epoch"]
        case = state["cases"].get(task.get("case_id"))
        if case and case["state"] != "IMPACT_REVIEW":
            case["state"] = "RESULT_REVIEW"
        record_event(state, "artifact.proposed", actor=actor, task_id=task["task_id"],
                     case_id=task.get("case_id"), refs=refs)
        stage = state["stages"][task["stage"]]
        stage.update(status="REVIEW_REQUIRED", proposed=refs)
        if task.get("phase") == "didactic" and state["mode"] == "flexible" and payload["gate"]["status"] == "READY" and not has_blockers(payload):
            self._accept_didactic(state, task)

    def _accept_didactic(self, state, task):
        ref = task["proposed"][0]
        plan = self.repo(state).get(ref)
        if plan["payload"]["gate"]["status"] != "READY" or has_blockers(plan["payload"]):
            raise WorkflowError("quality_gate_failed", "A nonblocking READY didactic plan is required")
        receipt = {"ref": deepcopy(ref), "kind": "didactic_quality", "actor": "orchestrator",
                   "dependencies": deepcopy(task["dependencies"]), "task_id": task["task_id"]}
        receipt["proof_hash"] = digest(receipt)
        state.setdefault("quality_acceptances", {})[digest(ref)] = receipt
        state["approved_refs"][ref["artifact_id"]] = ref
        task["state"] = "APPROVED"
        stage = state["stages"]["design"]
        stage["approved"].append(ref)
        stage.update(status="WORKING", proposed=[])
        self._task(state, "design", [*task["dependencies"], ref], phase="visual")
        record_event(state, "didactic.accepted", actor="orchestrator", task_id=task["task_id"], ref=ref,
                     acceptance_kind="quality", human_approval=state["mode"] == "guided")

    def _approve(self, state, task):
        if task.get("phase") == "didactic":
            self._accept_didactic(state, task)
            return
        if task.get("phase") == "visual":
            for ref in task["proposed"]:
                state["approved_refs"][ref["artifact_id"]] = ref
            task["state"] = "APPROVED"
            stage = state["stages"]["design"]
            stage["approved"].extend(task["proposed"])
            stage.update(status="APPROVED", proposed=[])
            state["cursor"] = "production"
            self._edition(state)
            record_event(state, "approval.applied", actor="user", task_id=task["task_id"], refs=task["proposed"])
            return
        task["state"] = "APPROVED"
        if task["role"] == "creator" and state["research"].get("permit"):
            for ref in task["proposed"]:
                state["research"].setdefault("applied_refs", {})[digest(ref)] = state["research"]["permit"]["epoch"]
        for ref in task["proposed"]:
            state["approved_refs"][ref["artifact_id"]] = ref
        stage = state["stages"][task["stage"]]
        if task["stage"] != "production":
            old_refs = list(stage["approved"])
            stage["approved"] = []
            for ref in old_refs:
                if state["approved_refs"].get(ref["artifact_id"]) == ref and ref not in task["proposed"]:
                    state["approved_refs"].pop(ref["artifact_id"], None)
        stage["approved"].extend(r for r in task["proposed"] if r not in stage["approved"])
        if not all(state["tasks"][t]["state"] == "APPROVED" for t in stage["tasks"]):
            self._edition(state)
            return
        stage["status"] = "APPROVED"
        project = state["project_ref"]
        if task["stage"] == "intent":
            if task.get("case_id"):
                self._invalidate(state, "design")
            state["cursor"] = "design"
            next_task = self._task(state, "design", [project, *stage["approved"]])
            if task.get("case_id"):
                case = state["cases"][task["case_id"]]
                state["stages"]["design"]["tasks"] = [next_task["task_id"]]
                next_task.update(case_id=task["case_id"], feedback=deepcopy(case["feedback"]),
                                 previous_proposal=None if state.get("contract_set") == "specialization-v1" else case.get("baseline_design"))
                case["task_ids"].append(next_task["task_id"])
        elif task["stage"] == "design":
            state["cursor"] = "production"
            repo = self.repo(state)
            intent_refs = state["stages"]["intent"]["approved"]
            style_design = [r for r in stage["approved"] if repo.get(r)["kind"] in {"style", "design"}]
            if task.get("case_id"):
                selected_ids = {repo.get(r)["payload"]["scene_id"] for r in stage["approved"]
                                if repo.get(r)["kind"] == "scene_task"}
                for tid in list(state["stages"]["production"]["tasks"]):
                    old = state["tasks"][tid]
                    if repo.get(old["scene_ref"])["payload"]["scene_id"] not in selected_ids:
                        old["state"] = "SUPERSEDED"
                        state["stages"]["production"]["tasks"].remove(tid)
                        for old_ref in old["proposed"]:
                            state["approved_refs"].pop(old_ref["artifact_id"], None)
            for ref in stage["approved"]:
                if repo.get(ref)["kind"] == "scene_task":
                    self._production_after_design(state, task, ref, [project, *intent_refs, *style_design, ref])
        self._edition(state)
        record_event(state, "approval.applied", actor="user", task_id=task["task_id"],
                     case_id=task.get("case_id"), refs=task["proposed"])

    def _production_after_design(self, state, design_task, ref, deps):
        case = state["cases"].get(design_task.get("case_id"))
        if not case:
            self._task(state, "production", deps, scene_ref=ref)
            return
        repo = self.repo(state)
        scene_id = repo.get(ref)["payload"]["scene_id"]
        old_ids = case["baseline_production"]["tasks"]
        old = next((state["tasks"][tid] for tid in old_ids if
                    repo.get(state["tasks"][tid]["scene_ref"])["payload"]["scene_id"] == scene_id), None)
        affected = set(case.get("actual_diff", {}).get("affected", case["plans"][-1]["affected"]))
        # Intent changes always require fresh downstream review.
        if case["route"]["stage"] == "intent":
            affected.add(scene_id)
        from .dependencies import reuse_consumption
        consumption_proof = (reuse_consumption(repo, old, [*deps[:-1], old["scene_ref"]], state["effects"],
                                              self._current_references(state, old, deps))
                             if old and scene_id not in affected else {"confidence": "unknown"})
        if consumption_proof["confidence"] == "unknown":
            affected.add(scene_id)
        if old and scene_id not in affected and old["state"] == "APPROVED":
            for old_ref in [old["scene_ref"], *old["proposed"]]:
                replacement_deps = [d for d in deps if d != ref]
                if old_ref in old["proposed"]:
                    replacement_deps.append(old["scene_ref"])
                state["reuse_attestations"][digest(old_ref)] = {"schema_version": 1, "ref": deepcopy(old_ref),
                    "payload_hash": old_ref["payload_hash"], "dependencies": replacement_deps,
                    "case_id": case["case_id"], "actual_diff": deepcopy(case["actual_diff"])}
                proof = state["reuse_attestations"][digest(old_ref)]
                proof["consumption"] = deepcopy(consumption_proof)
                proof["proof_hash"] = digest(proof)
                state["approved_refs"][old_ref["artifact_id"]] = old_ref
            # The current scene ref remains old with an exact attestation, not a mutated artifact.
            state["stages"]["design"]["approved"] = [old["scene_ref"] if r == ref else r
                                                       for r in state["stages"]["design"]["approved"]]
            old.update(dependencies=[*deps[:-1], old["scene_ref"]],
                       dependency_fingerprint=digest([*deps[:-1], old["scene_ref"]]))
            return
        if old:
            old["state"] = "SUPERSEDED"
            state["stages"]["production"]["tasks"] = [t for t in state["stages"]["production"]["tasks"] if t != old["task_id"]]
            for old_ref in old["proposed"]:
                state["approved_refs"].pop(old_ref["artifact_id"], None)
            state["stages"]["production"]["approved"] = [r for r in state["stages"]["production"]["approved"]
                                                         if r in state["approved_refs"].values()]
        new = self._task(state, "production", deps, scene_ref=ref)
        new.update(case_id=case["case_id"], feedback=deepcopy(case["feedback"]))
        case["task_ids"].append(new["task_id"])

    def _perform(self, workflow_id, command_id):
        # A process-held nonblocking lock serializes effects even across two CLI invocations.
        # It never blocks status/pause/cancel metadata operations.
        with RunStore(self.store.directory(workflow_id) / "execution").lock():
            return self._perform_locked(workflow_id, command_id)

    def _perform_locked(self, workflow_id, command_id):
        state = self.store.load(workflow_id)
        command = state["commands"].get(command_id, {})
        if command.get("action") == "release-management":
            delivery.register(state, self.store.root, release=True)
        for effect in list(state["effects"].values()):
            if effect["command_id"] != command_id or effect["status"] in SETTLED:
                continue
            task = state["tasks"][effect["task_id"]]
            if effect["kind"] == "register-scenes":
                if state["lifecycle"] != "ACTIVE":
                    continue
                try:
                    result = registration.apply_plan(self, state, effect)
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        repo = self.repo(latest)
                        design = self._view(latest).require(result["design_ref"])
                        style = next(r for r in design["dependencies"] if repo.get(r)["kind"] == "style")
                        by_scene = {}
                        rows = {r["logical_scene_id"]: r for r in result["registrations"]}
                        for scene in design["payload"]["scenes"]:
                            row = rows[scene["scene_id"]]
                            payload = {k: deepcopy(v) for k, v in scene.items() if k != "registration_hint"}
                            payload.update(logical_scene_id=scene["scene_id"], design_ref=result["design_ref"],
                                registration_effect_id=effect["effect_id"], base_checksum=row["base_checksum"],
                                target=row["target"], source_path=row["source_path"], class_name=row["class_name"])
                            deps = [result["design_ref"], style, *[by_scene[d] for d in scene["continuity"]["depends_on_scenes"]]]
                            artifact_id = "scene-" + digest([effect["effect_id"], scene["scene_id"]])[:24]
                            # A crash may leave an immutable orphan artifact: reuse its exact bytes.
                            candidate = repo.root / artifact_id / "1" / "artifact.json"
                            if candidate.exists():
                                saved = read_json(candidate)
                                ref = {k: saved[k] for k in ("artifact_id", "revision", "payload_hash")}
                                stored = repo.get(ref)
                                if stored["payload"] != payload or stored["dependencies"] != deps:
                                    raise WorkflowError("effect_uncertain", "Orphan scene specification differs from the approved plan")
                            else:
                                ref = repo.publish(artifact_id, "scene_task", payload, deps, payload_version=2,
                                                   actor="user", role="operator", task_id=task["task_id"])
                            by_scene[scene["scene_id"]] = ref
                            latest["approved_refs"][ref["artifact_id"]] = ref
                            if latest["research"].get("permit"):
                                latest["research"].setdefault("captured_refs", {})[digest(ref)] = latest["research"]["permit"]["epoch"]
                            if ref not in latest["stages"]["design"]["approved"]:
                                latest["stages"]["design"]["approved"].append(ref)
                        latest.setdefault("registrations", {})[digest(result["design_ref"])] = {**result, "scene_refs": by_scene,
                                                                                             "effect_id": effect["effect_id"]}
                        latest["effects"][effect["effect_id"]].update(status="applied", result={**result, "scene_refs": by_scene})
                        latest["registration_plan"] = None
                        latest["last_error"] = None
                        self._edition(latest)
                        edition = latest["editions"][latest["current_edition"]]
                        expected_catalog = next(f["after"] for f in effect["plan"]["files"] if f["path"] == latest["catalog_path"])
                        if edition["assets"].get(latest["catalog_path"]) != expected_catalog:
                            raise WorkflowError("effect_uncertain", "Catalog changed before registration metadata commit")
                        record_event(latest, "scenes.registered", actor="orchestrator", effect_id=effect["effect_id"],
                                     design_ref=result["design_ref"], scene_refs=by_scene, registration=result)
                        latest["generation"] += 1
                        self.store.save(latest)
                except Exception as exc:
                    self._effect_error(workflow_id, effect["effect_id"], exc, terminal=False)
                continue
            if effect["kind"] == "restore-asset":
                try:
                    from .production import restore_asset
                    result = restore_asset(state["project_root"], effect, self.store.content(effect["result_checksum"]))
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        latest["effects"][effect["effect_id"]].update(status="applied", result=result)
                        latest["generation"] += 1
                        record_event(latest, "asset.restored", effect_id=effect["effect_id"], result=result)
                        self.store.save(latest)
                except Exception as exc:
                    self._effect_error(workflow_id, effect["effect_id"], exc, terminal=True)
                continue
            if effect["kind"] == "delivery":
                try:
                    # A started non-idempotent render/export is reconciled by build evidence,
                    # never blindly repeated after a crash.
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        started = latest["effects"][effect["effect_id"]].get("creation_started")
                        if not started:
                            latest["effects"][effect["effect_id"]].update(calling=True, creation_started=True)
                            self.store.save(latest)
                    result = (delivery.recover(self, state, effect) if started else delivery.perform(self, state, effect))
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        latest["effects"][effect["effect_id"]].update(status="applied", result=result, calling=False)
                        latest["research"].setdefault("archive_errors", []).extend(result.get("archive_errors", []))
                        if result["build"]["status"] != "success":
                            latest["last_error"] = {"code": "delivery_failed", "message":
                                "Delivery build failed: " + result["build"]["build_id"]}
                        latest["generation"] += 1
                        record_event(latest, "delivery.completed", result=result)
                        self.store.save(latest)
                except Exception as exc:
                    self._effect_error(workflow_id, effect["effect_id"], exc, terminal=True)
                continue
            if effect["kind"] == "dispatch":
                if state["lifecycle"] != "ACTIVE":
                    continue
                request = deepcopy(effect["request"])
                request["policy"] = ExecutionPolicy(**request["policy"])
                request = RunRequest(**request)
                try:
                    if task["role"] == "creator":
                        self._check_references(state, task)
                    capture_epoch = telemetry.before_dispatch(self, state, effect)
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        if latest["lifecycle"] != "ACTIVE":
                            continue
                        latest["effects"][effect["effect_id"]]["calling"] = True
                        latest["effects"][effect["effect_id"]]["dispatch_started"] = True
                        if capture_epoch:
                            latest["effects"][effect["effect_id"]].update(capture_epoch=capture_epoch,
                                binding_id=latest["research"]["binding"]["binding_id"])
                        self.store.save(latest)
                    handle = (self.runner.resume(request, effect["thread_ref"]) if effect["thread_ref"]
                              else self.runner.start(request))
                except Exception as exc:
                    self._effect_error(workflow_id, effect["effect_id"], exc, terminal=False)
                    continue
                with self.store.lock(workflow_id):
                    latest = self.store.load(workflow_id)
                    live_task = latest["tasks"][task["task_id"]]
                    attempt = next(a for a in live_task["attempts"] if a["effect_id"] == effect["effect_id"])
                    attempt.update(run_id=handle.run_id, directory=str(handle.directory))
                    latest["effects"][effect["effect_id"]]["status"] = "applied"
                    latest["effects"][effect["effect_id"]]["calling"] = False
                    if live_task["state"] == "DISPATCH_PENDING":
                        live_task["state"] = "RUNNING"
                    latest["generation"] += 1
                    self.store.save(latest)
                if latest["lifecycle"] in {"CANCELLING", "CANCELLED"}:
                    self.runner.cancel(handle.run_id)
            else:
                if state["lifecycle"] != "ACTIVE" or task["state"] == "SUPERSEDED":
                    continue
                try:
                    self._deps(state, task)
                    adapter = self.adapter(state)
                    if effect["kind"] == "preview":
                        proposal = effect["proposal"]
                        if proposal is None:
                            # Durable intent before non-idempotent proposal creation. If this boundary
                            # was crossed and process died, stop instead of creating a duplicate proposal.
                            with self.store.lock(workflow_id):
                                latest = self.store.load(workflow_id)
                                if latest["effects"][effect["effect_id"]].get("creation_started"):
                                    raise WorkflowError("effect_uncertain", "Inspect orphan staged proposal before retry")
                                latest["effects"][effect["effect_id"]]["creation_started"] = True
                                self.store.save(latest)
                            candidate = self.repo(state).get(effect["candidate_ref"])["payload"]
                            if len(task.get("coupled_scene_refs", [])) > 1:
                                if not hasattr(adapter, "prepare_group"):
                                    raise WorkflowError("capability_missing", "Adapter must support draft previews for every coupled target")
                                targets = [self.repo(state).get(r)["payload"]["target"] for r in task["coupled_scene_refs"]]
                                proposal = adapter.prepare_group(candidate, effect["effect_id"], targets)
                            else:
                                proposal = adapter.prepare(candidate, effect["effect_id"])
                            with self.store.lock(workflow_id):
                                latest = self.store.load(workflow_id)
                                latest["effects"][effect["effect_id"]]["proposal"] = proposal
                                latest["tasks"][task["task_id"]]["production"] = proposal
                                self.store.save(latest)
                        with delivery.scope(self, state) as capture:
                            result = adapter.preview(proposal)
                    else:
                        result = adapter.apply(effect["proposal"])
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        live_task = latest["tasks"][task["task_id"]]
                        live_effect = latest["effects"][effect["effect_id"]]
                        live_effect.update(status="applied", result=result)
                        record_event(latest, "effect.completed", effect_id=effect["effect_id"],
                                     effect_kind=effect["kind"], result=result, task_id=task["task_id"])
                        if effect["kind"] == "preview":
                            live_task["production"] = result
                            latest["research"].setdefault("archive_errors", []).extend(capture.get("archive_errors", []))
                        else:
                            if latest["lifecycle"] not in {"CANCELLING", "CANCELLED"}:
                                self._approve(latest, live_task)
                        latest["generation"] += 1
                        self.store.save(latest)
                except Exception as exc:
                    self._effect_error(workflow_id, effect["effect_id"], exc, terminal=True)
        state = self.store.load(workflow_id)
        if state["lifecycle"] == "CANCELLING":
            for _, attempt in self._active_attempts(state):
                if attempt["run_id"]:
                    self.runner.cancel(attempt["run_id"])

    def _effect_error(self, workflow_id, effect_id, exc, terminal):
        with self.store.lock(workflow_id):
            state = self.store.load(workflow_id)
            error = {"code": getattr(exc, "code", "service_failed"), "message": str(exc)}
            effect = state["effects"][effect_id]
            effect["error"] = error
            effect["status"] = "uncertain" if terminal else "prepared"
            effect["calling"] = False
            if effect["kind"] == "dispatch" and error["code"] == "source_stale" and not effect.get("dispatch_started"):
                effect["status"] = "abandoned"
                failed = state["tasks"][effect["task_id"]]
                failed["attempts"][-1]["consumed"] = True
                failed.update(state="FAILED", error=error, thread_ref=None)
            state["last_error"] = error
            task = state["tasks"].get(effect["task_id"])
            if (task and task.get("phase") == "production" and effect["kind"] == "preview" and
                    error["code"] in {"render_failed", "validation_failed", "invalid_python", "source_stale"}):
                effect["status"] = "abandoned"  # failed preview, never an uncertain canonical apply
                diagnostic = {"criterion_id": error["code"], "message": error["message"], "evidence_ref": "effect:" + effect_id}
                task.setdefault("diagnostics", []).append(diagnostic)
                record_event(state, "diagnostic.recorded", actor="service", task_id=task["task_id"], diagnostic=diagnostic)
            record_event(state, "effect.failed", effect_id=effect_id, effect_kind=effect["kind"], error=error)
            state["generation"] += 1
            self.store.save(state)

    def status(self, workflow_id):
        before = self.store.load(workflow_id)
        operation_permit = telemetry.permit(before)
        for ref in before["approved_refs"].values():
            self._view(before).require(ref)
        unsubmitted = set()
        if before["lifecycle"] == "CANCELLING":
            try:
                with RunStore(self.store.directory(workflow_id) / "execution").lock():
                    # With no live dispatcher and durable cancellation, a request absent
                    # from the runner index cannot be submitted by a future command.
                    for _, attempt in self._active_attempts(before):
                        if attempt["run_id"] is None and self.runner.lookup(attempt["effect_id"]) is None:
                            unsubmitted.add(attempt["effect_id"])
            except RunnerError as exc:
                if exc.code != "runner_busy":
                    raise
        # Runner reconciliation is outside the workflow lock and never dispatches model work.
        records = {}
        discovered = {}
        for _, attempt in self._active_attempts(before):
            if attempt["run_id"] is None:
                handle = self.runner.lookup(attempt["effect_id"])
                if handle is not None:
                    discovered[attempt["effect_id"]] = handle
                    if before["lifecycle"] == "CANCELLING":
                        self.runner.cancel(handle.run_id)
                    records[handle.run_id] = self.runner.status(handle.run_id)
            if attempt["run_id"]:
                if before["lifecycle"] == "CANCELLING":
                    self.runner.cancel(attempt["run_id"])
                records[attempt["run_id"]] = self.runner.status(attempt["run_id"])
        with self.store.lock(workflow_id):
            state = self.store.load(workflow_id)
            state["research"]["permit"] = operation_permit
            changed = False
            for task, attempt in self._active_attempts(state):
                handle = discovered.get(attempt["effect_id"])
                if attempt["run_id"] is None and handle is not None:
                    attempt.update(run_id=handle.run_id, directory=str(handle.directory))
                    state["effects"][attempt["effect_id"]].update(status="applied", calling=False)
                    old_error = state["effects"][attempt["effect_id"]].pop("error", None)
                    if state["last_error"] == old_error:
                        state["last_error"] = None
                    task["state"] = "RUNNING"
                    changed = True
                record = records.get(attempt["run_id"])
                if not record or record["status"] not in TERMINAL:
                    continue
                changed = True
                attempt.update(consumed=True, runner_status=record["status"],
                               result_hash=record.get("result_hash"), usage=deepcopy(record.get("usage")))
                public_record = {k: deepcopy(record.get(k)) for k in
                    ("run_id", "thread_id", "status", "error", "result_hash", "usage", "research_capture")}
                attempt["record"] = public_record
                effect = state["effects"][attempt["effect_id"]]
                allowed_capture = not operation_permit or effect.get("capture_epoch") == operation_permit["epoch"]
                record_event(state, "run.terminal", actor="agent", capture=allowed_capture,
                             task_id=task["task_id"], case_id=task.get("case_id"), record=public_record,
                             request_id=attempt["effect_id"])
                task["thread_ref"] = record.get("thread_id") or task["thread_ref"]
                if attempt["superseded"] or state["lifecycle"] in {"CANCELLING", "CANCELLED"}:
                    task["state"] = "CANCELLED" if state["lifecycle"] != "ACTIVE" else "SUPERSEDED"
                    continue
                if record["status"] != "SUCCEEDED":
                    task["state"] = "INTERRUPTED" if record["status"] == "INTERRUPTED" else "FAILED"
                    task["error"] = record.get("error") or {"code": record["status"].lower()}
                    state["stages"][task["stage"]]["status"] = "BLOCKED"
                    continue
                try:
                    result = read_json(Path(attempt["directory"]) / "result.json")
                    if digest(result) != record.get("result_hash"):
                        raise WorkflowError("artifact_mismatch", "Runner result checksum changed")
                    validate_output(task["role"], result, **self._output_options(state, task))
                    effect = state["effects"][attempt["effect_id"]]
                    saved_permit = state["research"].get("permit")
                    if saved_permit and effect.get("capture_epoch") != saved_permit["epoch"]:
                        state["research"]["permit"] = None
                    try:
                        self._import(state, task, result, actor="agent", record=record, packet_hash=effect["packet_hash"])
                    finally:
                        state["research"]["permit"] = saved_permit
                except Exception as exc:
                    task.update(state="FAILED", error={"code": getattr(exc, "code", "invalid_output"),
                                                       "message": str(exc)})
                    if state.get("contract_set") == "specialization-v1":
                        diagnostic = {"criterion_id": task["error"]["code"], "message": str(exc)[:6000],
                                      "evidence_ref": "run:" + str(attempt["run_id"])}
                        task.setdefault("diagnostics", []).append(diagnostic)
                        record_event(state, "diagnostic.recorded", actor="service", task_id=task["task_id"], diagnostic=diagnostic)
                    state["stages"][task["stage"]]["status"] = "BLOCKED"
            if state["lifecycle"] == "CANCELLING":
                for task, attempt in self._active_attempts(state):
                    if attempt["run_id"] is None and attempt["effect_id"] in unsubmitted:
                        attempt["consumed"] = True
                        attempt["superseded"] = True
                        task["state"] = "CANCELLED"
                        state["effects"][attempt["effect_id"]]["status"] = "applied"
                        changed = True
                if not self._active_attempts(state):
                    state["lifecycle"] = "CANCELLED"
                    changed = True
            if changed:
                state["generation"] += 1
                self.store.save(state)
        result = self.summary(state)
        if telemetry.service(state):
            try:
                result["research"]["capture"] = telemetry.sync(self, state)
            except Exception as exc:
                result["research"]["capture"] = {"content_ready": False, "error": {
                    "code": getattr(exc, "code", "archive_failed"), "message": str(exc)}}
        return result

    def summary(self, state):
        task = self._current(state)
        lifecycle = state["lifecycle"]
        allowed = []
        if lifecycle == "ACTIVE":
            allowed = ["pause", "cancel"]
            if task:
                allowed += self._task_actions(state, task)
            if all(s["status"] == "APPROVED" for s in state["stages"].values()):
                allowed.append("finish")
            if any(e["status"] not in SETTLED for e in state["effects"].values()):
                allowed.extend(["recover-effect", "abandon-effect"])
            if not self._active_attempts(state) and all(e["status"] in SETTLED for e in state["effects"].values()):
                allowed.append("set-timeout")
        elif lifecycle == "PAUSED":
            allowed = ["resume", "cancel"]
        next_action = next((x for x in allowed if x not in {"pause", "cancel"}), "wait" if lifecycle == "ACTIVE" else lifecycle.lower())
        if "finish" in allowed:
            try:
                self._delivery_guard(state)
                next_action = "finish"
            except WorkflowError:
                allowed.remove("finish")
                next_action = "review-revisions"
        open_case = next((c for c in state["cases"].values() if c["state"] not in
                         {"RESOLVED", "CANCELLED", "SUPERSEDED"}), None)
        if lifecycle in {"ACTIVE", "COMPLETED"}:
            allowed.extend(["submit-feedback", "rollback-plan", "research-bind"])
            if state["research"].get("binding"):
                allowed.extend(["research-sync", "research-unbind", "quality-report"])
            if open_case:
                recommended = {"ROUTE_REQUIRED": "route-revision", "IMPACT_REVIEW": "plan-revision",
                    "RESULT_REVIEW": "review-result", "WORKING": "advance"}.get(open_case["state"], "review-revisions")
                if open_case["task_ids"] and all(state["tasks"][t]["state"] == "APPROVED" for t in open_case["task_ids"]):
                    recommended = "resolve-case"
                allowed.extend(["route-revision", "plan-revision", "approve-plan", "resolve-case"])
                next_action = recommended
        task_summary = deepcopy(task)
        if task_summary:
            preview = task_summary.get("production", {}).get("preview") if task_summary.get("production") else None
            task_summary["preview_hash"] = digest(preview) if preview else None
        result = {"workflow_id": state["workflow_id"], "generation": state["generation"],
                "cases": deepcopy(state["cases"]), "current_edition": state["current_edition"],
                "editions": [{k: v for k, v in e.items() if k not in {"selection", "sources", "assembly"}}
                             for e in state["editions"].values()], "rollback_plan": state["rollback_plan"],
                "research": deepcopy(state["research"]), "event_sequence": len(state["events"]),
                "lifecycle": lifecycle, "mode": state["mode"], "cursor": state["cursor"],
                "next_action": next_action, "allowed_actions": allowed, "current_task": task_summary,
                "stages": deepcopy(state["stages"]), "last_error": state["last_error"],
                "effects": {k: {field: deepcopy(value) for field, value in effect.items() if field != "request"}
                            for k, effect in state["effects"].items()},
                "state_path": str(self.store.directory(state["workflow_id"]) / "state.json")}
        if state.get("contract_set") == "specialization-v1":
            result["contract_set"] = state["contract_set"]
            if state["cursor"] == "production":
                design_ref = next((r for r in state["stages"]["design"]["approved"] if self.repo(state).get(r)["kind"] == "design"), None)
                registered = state.get("registrations", {}).get(digest(design_ref)) if design_ref else None
                if not state["stages"]["production"]["tasks"]:
                    result["capability_blocker"] = {"code": "setup_required", "phase": "production",
                        "message": "Start scene-scoped production" if registered else "Review and approve the scene registration plan"}
                if lifecycle == "ACTIVE" and not open_case:
                    pending = any(e["kind"] == "register-scenes" and e["status"] not in SETTLED for e in state["effects"].values())
                    plan = state.get("registration_plan")
                    result["next_action"] = ("recover-effect" if pending else result["next_action"] if state["stages"]["production"]["tasks"] else "start-production" if registered else
                                             "register-scenes" if plan and plan["generation"] == state["generation"] else "plan-registration")
                    if registered and not state["stages"]["production"]["tasks"]:
                        result["allowed_actions"].append("start-production")
                    if not registered and not any(e["status"] not in SETTLED for e in state["effects"].values()):
                        result["allowed_actions"].extend(["plan-registration", "register-scenes"] if state.get("registration_plan") else ["plan-registration"])
                result["registration_plan"] = deepcopy(state.get("registration_plan"))
                result["registration"] = deepcopy(registered)
        return result
