"""Durable serial orchestration. Models own proposals; Python owns transitions."""
from __future__ import annotations

from copy import deepcopy
from contextlib import nullcontext
from pathlib import Path

from manim_studio.agents import CodexRunner, ExecutionPolicy, RunRequest
from manim_studio.agents.contracts import RunnerError, TERMINAL
from manim_studio.agents.store import RunStore, digest, now, read_json, safe_id, write_json
from .artifacts import ApprovalView, ArtifactRepository
from .context import ContextBuilder, ContextSelection
from .contracts import (FEEDBACK, ROLE_KIND, WorkflowError, has_blockers, output_schema,
                        validate, validate_output)
from .production import ProductionAdapter
from .role_skills import binding
from .store import WorkflowStore

STAGES = ("intent", "design", "production")
ROLES = {"intent": "director", "design": "designer", "production": "creator"}
SETTLED = {"applied", "abandoned"}


class WorkflowController:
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

    def start(self, project, *, model, command_id, reasoning="medium"):
        safe_id(command_id)
        if project.get("mode") not in {"guided", "flexible"}:
            raise WorkflowError("mode_required", "Select Guided or Flexible explicitly")
        policy = ExecutionPolicy(model=model, reasoning=reasoning)
        policy.validate()
        project = deepcopy(project)
        project["root"] = str(Path(project["root"]).resolve())
        workflow_id = "w-" + digest({"root": project["root"], "command_id": command_id})[:24]
        request_hash = digest({"project": project, "policy": policy.__dict__})
        with self.store.lock(workflow_id):
            path = self.store.directory(workflow_id) / "state.json"
            if path.exists():
                state = self.store.load(workflow_id)
                if state["start_hash"] != request_hash:
                    raise WorkflowError("command_conflict", "Start command ID reused with different content")
                return self.summary(state)
            state = {"schema_version": 1, "workflow_id": workflow_id,
                     "project_id": "p-" + digest(project["root"])[:24], "start_hash": request_hash,
                     "project_root": project["root"], "catalog_path": project["catalog_path"],
                     "mode": project["mode"], "policy": policy.__dict__, "policy_version": 1,
                     "skill_bindings": {r: binding(r, project["mode"])["fingerprint"] for r in ROLE_KIND},
                     "generation": 0, "lifecycle": "ACTIVE", "cursor": "intent", "created_at": now(),
                     "stages": {s: {"status": "PENDING", "proposed": [], "approved": [], "tasks": []}
                                for s in STAGES}, "tasks": {}, "approved_refs": {}, "approvals": [],
                     "commands": {}, "effects": {}, "last_error": None,
                     "research": {"enabled_by_workflow": False, "consent": "separate_existing_lifecycle"}}
            repo = self.repo(state)
            ref = repo.publish("project", "project", project, [], actor="user", role="operator", task_id="start")
            state["project_ref"] = ref
            state["approved_refs"]["project"] = ref
            self._task(state, "intent", [ref])
            self.store.save(state)
        return self.summary(state)

    def _task(self, state, stage, dependencies, scene_ref=None):
        number = len(state["tasks"]) + 1
        task_id = f"{stage}-{number}"
        task = {"task_id": task_id, "stage": stage, "role": ROLES[stage], "state": "READY",
                "dependencies": deepcopy(dependencies), "dependency_fingerprint": digest(dependencies),
                "scene_ref": scene_ref, "attempts": [], "thread_ref": None, "proposed": [],
                "feedback": [], "answers": [], "context_requests": [], "previous_proposal": None,
                "production": None, "error": None}
        state["tasks"][task_id] = task
        state["stages"][stage]["tasks"].append(task_id)
        state["stages"][stage]["status"] = "WORKING"
        return task

    def _view(self, state):
        return ApprovalView(self.repo(state), state["approved_refs"])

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
        current = binding(task["role"], state["mode"])["fingerprint"]
        if current != state["skill_bindings"][task["role"]]:
            raise WorkflowError("skill_changed", "Pinned role skill changed; start a new workflow")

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
        execution_guard = (RunStore(self.store.directory(workflow_id) / "execution").lock()
                           if action == "abandon-effect" else nullcontext())
        with execution_guard:
            self._commit_command(workflow_id, action, command_id, expected_generation, args, request_hash)
        if action != "abandon-effect":
            # Never hold workflow metadata lock while calling runner or project services.
            self._perform(workflow_id, command_id)
        return self.status(workflow_id)

    def _commit_command(self, workflow_id, action, command_id, expected_generation, args, request_hash):
        with self.store.lock(workflow_id):
            state = self.store.load(workflow_id)
            previous = state["commands"].get(command_id)
            if previous:
                if previous["hash"] != request_hash:
                    raise WorkflowError("command_conflict", "Command ID reused with different content")
            else:
                if state["generation"] != expected_generation:
                    raise WorkflowError("stale_generation", f"Expected generation {state['generation']}")
                self._transition(state, action, command_id, args)
                self._record_command(state, command_id, request_hash)
                self.store.save(state)

    def _transition(self, state, action, command_id, args):
        lifecycle = state["lifecycle"]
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
            effect["status"] = "abandoned"
            task = state["tasks"][effect["task_id"]]
            task.update(state="REVIEW_REQUIRED", production=None)
            return
        task = self._current(state, args.get("task_id"))
        if action == "finish":
            if any(s["status"] != "APPROVED" for s in state["stages"].values()) or any(
                    e["status"] not in SETTLED for e in state["effects"].values()):
                raise WorkflowError("invalid_transition", "All stages and effects must be complete")
            state["lifecycle"] = "COMPLETED"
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
            state["skill_bindings"] = {r: binding(r, mode)["fingerprint"] for r in ROLE_KIND}
            # Existing project provenance remains immutable; execution mode is explicit in packet.
            for t in state["tasks"].values():
                t["thread_ref"] = None
            return
        if task is None:
            raise WorkflowError("invalid_transition", "No task available")
        self._deps(state, task)
        if action not in self._task_actions(state, task):
            if action == "approve" and task["role"] == "creator" and task["state"] == "REVIEW_REQUIRED":
                raise WorkflowError("preview_required", "Approve exact preview evidence after preview")
            raise WorkflowError("invalid_transition", f"{action} not allowed for {task['state']}")
        if action in {"retry", "continue-task"}:
            if task["state"] not in {"FAILED", "INTERRUPTED"}:
                raise WorkflowError("invalid_transition", "Only failed/interrupted tasks can be retried")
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
            if not required <= {a["id"] for a in answers}:
                raise WorkflowError("context_required", "Missing blocking answers")
            task["answers"].extend(answers)
            task.update(state="READY", context_requests=[])
        elif action in {"revise", "reject"}:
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
            sources = []
            if task["role"] == "creator":
                scene = self.repo(state).get(task["scene_ref"])["payload"]
                source = self.adapter(state).source(scene["target"])
                if source["path"] != scene["source_path"]:
                    raise WorkflowError("source_stale", "Scene source differs from registered target")
                sources = [{"path": source["path"], "sha256": source["sha256"]}]
            context = ContextBuilder(self.repo(state), state["project_root"], self.budget_bytes).build(
                ContextSelection(task["task_id"], task["role"], state["mode"], task["dependencies"],
                                 sources=sources, local_working={"feedback": task["feedback"],
                                 "answers": task["answers"], "previous_proposal": task["previous_proposal"],
                                 "mode": state["mode"]}), self._view(state))
            request_id = f"{state['workflow_id']}-{task['task_id']}-{len(task['attempts']) + 1}"
            request = RunRequest(state["project_id"], task["task_id"], task["role"], context["text"],
                                 output_schema(task["role"]), ExecutionPolicy(**state["policy"]), request_id)
            packet_dir = self.store.directory(state["workflow_id"]) / "packets" / request_id
            write_json(packet_dir / "packet.json", context)
            effect = {"effect_id": request_id, "kind": "dispatch", "command_id": command_id,
                      "task_id": task["task_id"], "status": "prepared", "request": request.to_dict(),
                      "thread_ref": task["thread_ref"], "packet_hash": context["manifest"]["packet_hash"]}
            state["effects"][request_id] = effect
            task["attempts"].append({"effect_id": request_id, "run_id": None, "directory": None,
                                     "consumed": False, "superseded": False})
            task["state"] = "DISPATCH_PENDING"
        elif action == "import":
            if task["state"] not in {"READY", "REVIEW_REQUIRED"}:
                raise WorkflowError("invalid_transition", "Cannot import while task is active")
            result = {"outcome": "proposal", "proposal": args.get("payload"), "context_requests": []}
            task["production"] = None
            self._import(state, task, validate_output(task["role"], result), actor="user")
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
        if result["outcome"] == "needs_context":
            task.update(state="WAITING_CONTEXT", context_requests=result["context_requests"])
            state["stages"][task["stage"]]["status"] = "WAITING_CONTEXT"
            return
        payload = result["proposal"]
        repo = self.repo(state)
        refs = []
        provenance = {"actor": actor, "role": task["role"], "task_id": task["task_id"],
                      "run_id": record["run_id"] if record else None,
                      "thread_id": record.get("thread_id") if record else None, "packet_hash": packet_hash}
        if task["role"] == "designer":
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
            refs = [repo.publish(task["task_id"], ROLE_KIND[task["role"]], payload,
                                 task["dependencies"], **provenance)]
        task.update(state="REVIEW_REQUIRED", proposed=refs, context_requests=[], error=None)
        stage = state["stages"][task["stage"]]
        stage.update(status="REVIEW_REQUIRED", proposed=refs)

    def _approve(self, state, task):
        task["state"] = "APPROVED"
        for ref in task["proposed"]:
            state["approved_refs"][ref["artifact_id"]] = ref
        stage = state["stages"][task["stage"]]
        stage["approved"].extend(r for r in task["proposed"] if r not in stage["approved"])
        if not all(state["tasks"][t]["state"] == "APPROVED" for t in stage["tasks"]):
            return
        stage["status"] = "APPROVED"
        project = state["project_ref"]
        if task["stage"] == "intent":
            state["cursor"] = "design"
            self._task(state, "design", [project, *stage["approved"]])
        elif task["stage"] == "design":
            state["cursor"] = "production"
            repo = self.repo(state)
            intent_refs = state["stages"]["intent"]["approved"]
            style_design = [r for r in stage["approved"] if repo.get(r)["kind"] in {"style", "design"}]
            for ref in stage["approved"]:
                if repo.get(ref)["kind"] == "scene_task":
                    self._task(state, "production", [project, *intent_refs, *style_design, ref], scene_ref=ref)

    def _perform(self, workflow_id, command_id):
        # A process-held nonblocking lock serializes effects even across two CLI invocations.
        # It never blocks status/pause/cancel metadata operations.
        with RunStore(self.store.directory(workflow_id) / "execution").lock():
            return self._perform_locked(workflow_id, command_id)

    def _perform_locked(self, workflow_id, command_id):
        state = self.store.load(workflow_id)
        for effect in list(state["effects"].values()):
            if effect["command_id"] != command_id or effect["status"] in SETTLED:
                continue
            task = state["tasks"][effect["task_id"]]
            if effect["kind"] == "dispatch":
                if state["lifecycle"] != "ACTIVE":
                    continue
                request = deepcopy(effect["request"])
                request["policy"] = ExecutionPolicy(**request["policy"])
                request = RunRequest(**request)
                try:
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        if latest["lifecycle"] != "ACTIVE":
                            continue
                        latest["effects"][effect["effect_id"]]["calling"] = True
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
                            proposal = adapter.prepare(candidate, effect["effect_id"])
                            with self.store.lock(workflow_id):
                                latest = self.store.load(workflow_id)
                                latest["effects"][effect["effect_id"]]["proposal"] = proposal
                                latest["tasks"][task["task_id"]]["production"] = proposal
                                self.store.save(latest)
                        result = adapter.preview(proposal)
                    else:
                        result = adapter.apply(effect["proposal"])
                    with self.store.lock(workflow_id):
                        latest = self.store.load(workflow_id)
                        live_task = latest["tasks"][task["task_id"]]
                        live_effect = latest["effects"][effect["effect_id"]]
                        live_effect.update(status="applied", result=result)
                        if effect["kind"] == "preview":
                            live_task["production"] = result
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
            state["last_error"] = error
            state["generation"] += 1
            self.store.save(state)

    def status(self, workflow_id):
        before = self.store.load(workflow_id)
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
                               result_hash=record.get("result_hash"))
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
                    validate_output(task["role"], result)
                    effect = state["effects"][attempt["effect_id"]]
                    self._import(state, task, result, actor="agent", record=record, packet_hash=effect["packet_hash"])
                except Exception as exc:
                    task.update(state="FAILED", error={"code": getattr(exc, "code", "invalid_output"),
                                                       "message": str(exc)})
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
        return self.summary(state)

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
        elif lifecycle == "PAUSED":
            allowed = ["resume", "cancel"]
        next_action = next((x for x in allowed if x not in {"pause", "cancel"}), "wait" if lifecycle == "ACTIVE" else lifecycle.lower())
        if "finish" in allowed:
            next_action = "finish"
        task_summary = deepcopy(task)
        if task_summary:
            preview = task_summary.get("production", {}).get("preview") if task_summary.get("production") else None
            task_summary["preview_hash"] = digest(preview) if preview else None
        return {"workflow_id": state["workflow_id"], "generation": state["generation"],
                "lifecycle": lifecycle, "mode": state["mode"], "cursor": state["cursor"],
                "next_action": next_action, "allowed_actions": allowed, "current_task": task_summary,
                "stages": deepcopy(state["stages"]), "last_error": state["last_error"],
                "effects": {k: {field: deepcopy(value) for field, value in effect.items() if field != "request"}
                            for k, effect in state["effects"].items()},
                "state_path": str(self.store.directory(state["workflow_id"]) / "state.json")}
