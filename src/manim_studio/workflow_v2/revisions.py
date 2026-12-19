"""Revision cases, exact impact approvals, immutable editions and staged rollback."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import hashlib

from manim_studio.agents.store import digest, now, safe_id, write_json
from .contracts import FEEDBACK, WorkflowError, validate
from .context import source_snapshot
from .dependencies import assembly, closure, compare, design_payload, graph, impact_design
from manim_studio.research_files import read_project_file

CASE_ACTIONS = {"submit-feedback", "route-revision", "plan-revision", "approve-plan", "resolve-case",
                "rollback-plan", "rollback", "confirm-dependencies", "baseline-edition"}
CLOSED = {"RESOLVED", "CANCELLED", "SUPERSEDED"}


def record_event(state, kind, *, actor="orchestrator", capture=True, **payload):
    sequence = len(state["events"]) + 1
    event = {"id": f"{state['workflow_id']}-event-{sequence}", "sequence": sequence,
             "generation": state["generation"], "timestamp": now(), "kind": kind, "actor": actor,
             "payload": deepcopy(payload), "capture": deepcopy(state["research"].get("permit")) if capture else None}
    state["events"].append(event)
    return event


class RevisionController:
    def _case(self, state, case_id):
        try:
            return state["cases"][case_id]
        except (KeyError, TypeError) as exc:
            raise WorkflowError("case_missing", str(case_id)) from exc

    def _edition(self, state):
        """Archive operational restore bytes independently of optional research."""
        sources = {}
        for ref in state["stages"]["design"]["approved"]:
            artifact = self.repo(state).get(ref)
            if artifact["kind"] == "scene_task":
                scene = artifact["payload"]
                expected = scene.get("base_checksum")
                if artifact["payload_version"] == 2:
                    prior = state["editions"].get(state["current_edition"], {}).get("sources", {}).get(scene["source_path"])
                    if prior:
                        expected = prior["sha256"]
                    for tid in state["stages"]["production"]["tasks"]:
                        task = state["tasks"][tid]
                        if task["role"] == "creator" and task["state"] == "APPROVED" and (task.get("production") or {}).get("source_path") == scene["source_path"]:
                            expected = task["production"]["result_checksum"]
                sources[scene["source_path"]] = (source_snapshot(state["project_root"], scene["source_path"], expected)
                                                if artifact["payload_version"] == 2 else self.adapter(state).source(scene["target"]))
        selection = {k: deepcopy(state[k]) for k in
                     ("stages", "approved_refs", "tasks", "reuse_attestations", "cursor", "dependency_evidence")}
        if "quality_acceptances" in state:
            selection["quality_acceptances"] = deepcopy(state["quality_acceptances"])
        if "registrations" in state:
            selection["registrations"] = deepcopy(state["registrations"])
        assets = {}
        for ref in state["stages"]["design"]["approved"]:
            artifact = self.repo(state).get(ref)
            payload = artifact["payload"]
            selected_assets = list(payload.get("assets", []))
            if artifact["kind"] == "design" and artifact["payload_version"] == 2:
                selected_assets.extend(a for s in payload["scenes"] for a in s["assets"])
            for asset in selected_assets:
                raw = read_project_file(Path(state["project_root"]), asset["path"], 100 * 1024**2)
                if hashlib.sha256(raw).hexdigest() != asset["sha256"]:
                    raise WorkflowError("source_stale", "Approved asset content changed")
                assets[asset["path"]] = self.store.retain_content(raw)
        for paths in state["dependency_evidence"].values():
            for path, sha in paths.items():
                raw = read_project_file(Path(state["project_root"]), path, 100 * 1024**2)
                if hashlib.sha256(raw).hexdigest() != sha:
                    raise WorkflowError("source_stale", "Confirmed code dependency changed")
                assets[path] = self.store.retain_content(raw)
        for relative in (state["catalog_path"], "manim.cfg", "pyproject.toml"):
            if (Path(state["project_root"]) / relative).is_file():
                raw = read_project_file(Path(state["project_root"]), relative, 100 * 1024**2)
                assets[relative] = self.store.retain_content(raw)
        content = {"selection": selection, "sources": sources, "assembly": assembly(state, self.repo(state)), "assets": assets}
        if state["current_edition"] and state["editions"][state["current_edition"]]["content_hash"] == digest(content):
            return state["current_edition"]
        eid = f"edition-{len(state['editions']) + 1}"
        edition = {"edition_id": eid, "parent": state["current_edition"], "created_at": now(),
                   "content_hash": digest(content), **content}
        state["editions"][eid] = edition
        capture = state["research"].get("permit")
        if capture:
            state["research"].setdefault("captured_editions", {})[eid] = capture["epoch"]
        state["current_edition"] = eid
        record_event(state, "edition.published", edition_id=eid, content_hash=edition["content_hash"])
        return eid

    def _revision_command(self, state, action, args):
        repo = self.repo(state)
        if state.get("contract_set") == "specialization-v1" and action in {"rollback", "rollback-plan"}:
            edition_id = args.get("edition_id") if action == "rollback-plan" else (state.get("rollback_plan") or {}).get("edition_id")
            target = state["editions"].get(edition_id)
            if (not target or not target["selection"]["stages"]["production"]["tasks"] or
                    target["selection"]["stages"]["design"]["approved"] != state["stages"]["design"]["approved"] or
                    target["selection"].get("registrations", {}) != state.get("registrations", {})):
                raise WorkflowError("phase_not_available", "Logical Design rollback awaits compatible production editions with the same Design and registration")
        if action == "baseline-edition":
            self._idle(state)
            if state["current_edition"]:
                raise WorkflowError("invalid_transition", "Baseline capture is for workflows without an edition")
            self._edition(state)
            return
        if action == "confirm-dependencies":
            evidence = args.get("evidence")
            if not isinstance(evidence, dict):
                raise WorkflowError("invalid_contract", "Provide scene IDs mapped to path/checksum objects")
            design = design_payload(state, repo)
            scenes = {s["scene_id"]: s for s in (design or {}).get("scenes", [])}
            for sid, paths in evidence.items():
                if sid not in scenes or not isinstance(paths, dict):
                    raise WorkflowError("invalid_scope", "Unknown dependency scene")
                for path, sha in paths.items():
                    if path not in scenes[sid]["code_references"]:
                        raise WorkflowError("invalid_scope", "Only explicitly declared code references may be confirmed")
                    source_snapshot(state["project_root"], path, sha)
                state["dependency_evidence"][sid] = deepcopy(paths)
            record_event(state, "dependencies.confirmed", actor="user", evidence=evidence)
            return
        if action == "submit-feedback":
            feedback = deepcopy(args.get("feedback"))
            validate(FEEDBACK, feedback)
            repo.get(feedback["artifact"])
            case_id = args.get("case_id") or feedback["id"]
            safe_id(case_id)
            if case_id in state["cases"]:
                raise WorkflowError("case_conflict", case_id)
            state["cases"][case_id] = {"case_id": case_id, "feedback": [feedback],
                "base_edition": state["current_edition"], "state": "ROUTE_REQUIRED", "route": None,
                "plans": [], "task_ids": [], "outcome": None, "historical":
                feedback["artifact"] not in state["approved_refs"].values() and not any(
                    feedback["artifact"] in t["proposed"] for t in state["tasks"].values())}
            record_event(state, "feedback.submitted", actor="user", case_id=case_id, feedback=feedback)
            return
        if action == "rollback-plan":
            edition = state["editions"].get(args.get("edition_id"))
            if not edition:
                raise WorkflowError("edition_missing", str(args.get("edition_id")))
            self._idle(state)
            current = state["editions"].get(state["current_edition"])
            if current and (self._asset_bases(state) != current.get("assets", {}) or any(
                    current["sources"][p]["sha256"] != sha for p, sha in self._source_bases(state).items())):
                raise WorkflowError("source_stale", "External source/asset/config edits must be resolved before rollback planning")
            plan = {"edition_id": edition["edition_id"], "target_hash": edition["content_hash"],
                    "base_edition": state["current_edition"], "sources": self._source_bases(state),
                    "assets": self._asset_bases(state),
                    "generation": state["generation"] + 1}
            state["rollback_plan"] = {**plan, "plan_hash": digest(plan)}
            return
        if action == "rollback":
            self._rollback(state, args)
            return
        case = self._case(state, args.get("case_id"))
        if case["state"] in CLOSED:
            raise WorkflowError("invalid_transition", "Revision case is closed")
        if action == "route-revision":
            if case["state"] not in {"ROUTE_REQUIRED", "IMPACT_REVIEW"}:
                raise WorkflowError("invalid_transition", "Cannot reroute an active revision")
            stage = args.get("stage")
            if stage not in {"intent", "design", "production"}:
                raise WorkflowError("route_required", "Choose intent, design or production explicitly")
            kind = args.get("rework_kind", "unknown")
            if kind not in {"technical", "semantic", "mixed", "unknown"}:
                raise WorkflowError("invalid_contract", "Invalid rework kind")
            if case["historical"] and args.get("historical_decision") != "review-current":
                raise WorkflowError("historical_target", "Confirm review-current or create a rollback plan")
            scene_ids = args.get("scene_ids", [])
            if not isinstance(scene_ids, list) or not all(isinstance(s, str) for s in scene_ids):
                raise WorkflowError("invalid_scope", "scene_ids must be an array of IDs")
            design = design_payload(state, repo)
            if stage == "production" and not scene_ids:
                raise WorkflowError("revision_target_required", "Select production scene(s)")
            if scene_ids and (not design or not set(scene_ids) <= {s["scene_id"] for s in design["scenes"]}):
                raise WorkflowError("invalid_scope", "Unknown scene")
            case.update(state="IMPACT_REVIEW", route={"stage": stage, "scene_ids": scene_ids,
                        "reason": args.get("reason", "Explicit user routing"), "actor": "user",
                        "rework_kind": kind, "confirmed_at": now()}, base_edition=state["current_edition"])
        elif action == "plan-revision":
            if not case["route"] or case["state"] not in {"IMPACT_REVIEW", "APPROVED_TO_REVISE"}:
                raise WorkflowError("route_required", "Confirm a route before planning")
            design = impact_design(state, repo)
            all_ids = [s["scene_id"] for s in design["scenes"]] if design else []
            route = case["route"]
            affected = (all_ids if route["stage"] == "intent" or not route["scene_ids"] else
                        closure(design, route["scene_ids"]))
            if case.get("actual_diff"):
                affected = sorted(set(affected) | set(case["actual_diff"]["affected"]))
            plan = {"revision": len(case["plans"]) + 1, "base_edition": state["current_edition"],
                    "graph_hash": digest(graph(design)) if design else None,
                    "stage": route["stage"], "affected": affected,
                    "unaffected": sorted(set(all_ids) - set(affected)), "unknown": self._unknown_dependencies(state),
                    "generation": state["generation"] + 1, "approved": False, "source_bases": self._source_bases(state),
                    "asset_bases": self._asset_bases(state)}
            plan["plan_hash"] = digest(plan)
            case["plans"].append(plan)
            case["state"] = "IMPACT_REVIEW"
        elif action == "approve-plan":
            self._idle(state)
            if not case["plans"]:
                raise WorkflowError("plan_required", "Create an impact plan")
            plan = case["plans"][-1]
            if args.get("plan_hash") != plan["plan_hash"] or plan["generation"] != state["generation"]:
                raise WorkflowError("stale_plan", "Approve the exact current impact plan")
            if plan["base_edition"] != state["current_edition"]:
                raise WorkflowError("stale_plan", "The selected edition has changed")
            if plan["source_bases"] != self._source_bases(state):
                raise WorkflowError("source_stale", "Source changed after impact planning")
            if plan.get("asset_bases") != self._asset_bases(state):
                raise WorkflowError("source_stale", "Asset/config changed after impact planning; replan")
            if plan["unknown"]:
                raise WorkflowError("context_required", "Confirm unknown code dependencies and replan")
            for other in state["cases"].values():
                if other is not case and other["state"] not in CLOSED and other["task_ids"]:
                    raise WorkflowError("revision_conflict", "Finish or explicitly cancel the active revision first")
            plan["approved"] = True
            case["state"] = "APPROVED_TO_REVISE"
            if case.get("escalated"):
                case.setdefault("prior_task_ids", []).extend(case["task_ids"])
                case["task_ids"] = []
                case["escalated"] = False
            if not case["task_ids"]:
                self._begin_revision(state, case)
            else:
                case["state"] = "RESULT_REVIEW"
        elif action == "resolve-case":
            outcome = args.get("outcome")
            if outcome not in {"accepted", "no_change", "cancelled"}:
                raise WorkflowError("invalid_contract", "Choose accepted, no_change or cancelled")
            if outcome == "accepted" and (not case["task_ids"] or any(
                    state["tasks"][tid]["state"] != "APPROVED" for tid in case["task_ids"])):
                raise WorkflowError("approval_required", "Approve all revision tasks before resolving")
            if outcome != "accepted" and case["task_ids"]:
                raise WorkflowError("rollback_required", "Use staged rollback to abandon an active content revision")
            if outcome == "accepted":
                self._idle(state)
                if all(state["tasks"][t]["state"] == "APPROVED" for t in state["stages"]["production"]["tasks"]):
                    state["stages"]["production"]["status"] = "APPROVED"
                self._edition(state)
                if case.get("restores_edition_id"):
                    outcome = "rolled_back"
            case.update(state="CANCELLED" if outcome == "cancelled" else "RESOLVED", outcome=outcome,
                        result_edition=state["current_edition"])
        record_event(state, "revision." + action, actor="user", case_id=case["case_id"],
                     case_state=case["state"], route=case["route"], plans=case["plans"],
                     task_ids=case["task_ids"], outcome=case["outcome"])

    def _idle(self, state):
        if self._active_attempts(state):
            raise WorkflowError("runner_busy", "Reconcile/cancel active attempts first")
        if any(e["status"] not in {"applied", "abandoned"} for e in state["effects"].values()):
            raise WorkflowError("effect_uncertain", "Resolve pending effects first")

    def _begin_revision(self, state, case):
        plan, repo = case["plans"][-1], self.repo(state)
        stage = plan["stage"]
        if stage == "production":
            tasks = [state["tasks"][tid] for tid in state["stages"]["production"]["tasks"]
                     if set(state["tasks"][tid].get("scene_ids", [repo.get(state["tasks"][tid]["scene_ref"])["payload"]["scene_id"]])) & set(plan["affected"])]
            if not tasks:
                raise WorkflowError("invalid_scope", "No production tasks for this scope")
            for task in tasks:
                previous = repo.get(task["proposed"][0])["payload"] if task["proposed"] else None
                for ref in task["proposed"]:
                    state["approved_refs"].pop(ref["artifact_id"], None)
                task.update(state="READY", previous_proposal=previous, proposed=[], production=None,
                            feedback=deepcopy(case["feedback"]), case_id=case["case_id"])
                case["task_ids"].append(task["task_id"])
            state["stages"][stage]["approved"] = [r for r in state["stages"][stage]["approved"]
                                                    if r in state["approved_refs"].values()]
        else:
            deps = [state["project_ref"], *([] if stage == "intent" else state["stages"]["intent"]["approved"])]
            previous = (design_payload(state, repo) if stage == "design" else next(
                (repo.get(r)["payload"] for r in state["stages"]["intent"]["approved"]), None))
            if stage == "design" and state.get("contract_set") == "specialization-v1":
                previous = next((repo.get(r)["payload"] for r in state["stages"]["design"]["approved"]
                                 if repo.get(r)["kind"] == "didactic_plan"), None) if state["didactic_scope"] == "lesson" else previous
            case["baseline_design"] = deepcopy(design_payload(state, repo))
            case["baseline_production"] = deepcopy(state["stages"]["production"])
            task = self._task(state, stage, deps)
            task.update(previous_proposal=previous, feedback=deepcopy(case["feedback"]), case_id=case["case_id"])
            state["stages"][stage]["tasks"] = [task["task_id"]]
            case["task_ids"].append(task["task_id"])
        state["cursor"] = stage
        state["stages"][stage]["status"] = "WORKING"
        case["state"] = "WORKING"

    def _source_bases(self, state):
        edition = state["editions"].get(state["current_edition"])
        return {path: source_snapshot(state["project_root"], path)["sha256"]
                for path in (edition or {}).get("sources", {})}

    def _unknown_dependencies(self, state):
        design = impact_design(state, self.repo(state))
        unknown = []
        for scene in (design or {}).get("scenes", []):
            for path in scene["code_references"]:
                if path.endswith(".py") and path != scene.get("source_path"):
                    sha = state["dependency_evidence"].get(scene["scene_id"], {}).get(path)
                    try:
                        if not sha:
                            raise ValueError("unconfirmed")
                        source_snapshot(state["project_root"], path, sha)
                    except (ValueError, OSError, WorkflowError):
                        unknown.append({"scene_id": scene["scene_id"], "path": path})
        return unknown

    def _asset_bases(self, state):
        edition = state["editions"].get(state["current_edition"], {})
        return {p: hashlib.sha256(read_project_file(Path(state["project_root"]), p, 100 * 1024**2)).hexdigest()
                for p in edition.get("assets", {})}

    def _rollback(self, state, args):
        self._idle(state)
        plan = state.get("rollback_plan")
        if not plan or plan["plan_hash"] != args.get("plan_hash") or plan["generation"] != state["generation"]:
            raise WorkflowError("stale_plan", "Create and approve the exact rollback plan")
        if self._source_bases(state) != plan["sources"]:
            raise WorkflowError("source_stale", "Source changed after rollback planning")
        if self._asset_bases(state) != plan["assets"]:
            raise WorkflowError("source_stale", "Assets changed after rollback planning")
        current = state["editions"].get(state["current_edition"])
        if current and any(current["sources"][p]["sha256"] != sha for p, sha in plan["sources"].items()):
            raise WorkflowError("source_stale", "External edits must be resolved before restore")
        if current and plan["assets"] != current.get("assets", {}):
            raise WorkflowError("source_stale", "External asset/config edits must be resolved before restore")
        target = state["editions"][plan["edition_id"]]
        selection = target["selection"]
        for key in ("stages", "approved_refs", "reuse_attestations", "cursor"):
            state[key] = deepcopy(selection[key])
        state["dependency_evidence"] = deepcopy(selection.get("dependency_evidence", {}))
        if state.get("contract_set") == "specialization-v1":
            state["quality_acceptances"] = deepcopy(selection.get("quality_acceptances", {}))
            state["registrations"] = deepcopy(selection.get("registrations", {}))
        for stage in ("intent", "design"):
            restored_ids = []
            for old_id in selection["stages"][stage]["tasks"]:
                old = selection["tasks"][old_id]
                restored = self._task(state, stage, old["dependencies"], old["scene_ref"], phase=old.get("phase"))
                restored.update(state=old["state"], proposed=deepcopy(old["proposed"]), reused_from_task=old_id)
                restored_ids.append(restored["task_id"])
            state["stages"][stage]["tasks"] = restored_ids
            state["stages"][stage]["status"] = selection["stages"][stage]["status"]
        # Preserve all historical task/attempt identities; restore into fresh tasks.
        state["stages"]["production"]["tasks"] = []
        case_id = f"rollback-{len(state['cases']) + 1}"
        case = {"case_id": case_id, "state": "WORKING", "feedback": [], "plans": [], "route": None,
                "task_ids": [], "outcome": None, "base_edition": state["current_edition"],
                "restores_edition_id": plan["edition_id"]}
        for old in selection["tasks"].values():
            if old["task_id"] not in selection["stages"]["production"]["tasks"]:
                continue
            task = self._task(state, "production", old["dependencies"], old["scene_ref"])
            for key in ("scene_ids", "coupled_scene_refs"):
                if key in old:
                    task[key] = deepcopy(old[key])
            task["case_id"] = case_id
            scene = self.repo(state).get(old["scene_ref"])["payload"]
            saved = target["sources"].get(scene["source_path"])
            if saved is None:
                raise WorkflowError("restore_unavailable", "Edition has no restore bytes")
            base = self.adapter(state).source(scene["target"])
            if base["sha256"] == saved["sha256"] and old["state"] == "APPROVED":
                for key in ("state", "proposed", "production"):
                    task[key] = deepcopy(old[key])
            else:
                candidate = {"scene_id": scene["scene_id"], "target": scene["target"],
                    "source_path": scene["source_path"], "base_checksum": base["sha256"],
                    "source_text": saved["text"], "summary": f"Restore {plan['edition_id']}",
                    "acceptance_checks": deepcopy(scene["acceptance_checks"]), "unresolved_questions": []}
                self._import(state, task, {"outcome": "proposal", "proposal": candidate, "context_requests": []}, actor="user")
            case["task_ids"].append(task["task_id"])
        state["cases"][case_id] = case
        for path, sha in target.get("assets", {}).items():
            raw = read_project_file(Path(state["project_root"]), path, 100 * 1024**2)
            before = hashlib.sha256(raw).hexdigest()
            self.store.content(sha)
            if before != sha:
                effect_id = "restore-asset-" + digest([case_id, path])[:20]
                state["effects"][effect_id] = {"effect_id": effect_id, "kind": "restore-asset", "status": "prepared",
                    "task_id": case["task_ids"][0], "command_id": args["rollback_command_id"],
                    "path": path, "base_checksum": before, "result_checksum": sha}
        state["cursor"] = "production"
        state["stages"]["production"]["status"] = "REVIEW_REQUIRED"
        state["rollback_plan"] = None
        record_event(state, "rollback.prepared", actor="user", case_id=case_id, restores_edition_id=plan["edition_id"])

    def _delivery_guard(self, state, effect_id=None):
        if any(c["state"] not in CLOSED and (c["task_ids"] or any(
                f["severity"] == "blocking" for f in c["feedback"])) for c in state["cases"].values()):
            raise WorkflowError("revision_unresolved", "Resolve blocking or active revision cases")
        if any(s["status"] != "APPROVED" for s in state["stages"].values()):
            raise WorkflowError("dependency_stale", "All selected stages must be approved")
        if self._unknown_dependencies(state):
            raise WorkflowError("dependency_unknown", "Confirm declared local code dependencies before delivery")
        if self._active_attempts(state) or any(e["status"] not in {"applied", "abandoned"}
                and e["effect_id"] != effect_id for e in state["effects"].values()):
            raise WorkflowError("effect_uncertain", "Resolve pending work before delivery")
        edition = state["editions"].get(state["current_edition"])
        if not edition or any(source_snapshot(state["project_root"], p)["sha256"] != s["sha256"]
                              for p, s in edition["sources"].items()):
            raise WorkflowError("source_stale", "Canonical sources do not match selected edition")
        if state["approved_refs"] != edition["selection"]["approved_refs"]:
            raise WorkflowError("stale_edition", "Approval selection differs from the published edition")
        if state["dependency_evidence"] != edition["selection"].get("dependency_evidence", {}):
            raise WorkflowError("dependency_stale", "Dependency evidence changed; review a new revision")
        if self._asset_bases(state) != edition.get("assets", {}):
            raise WorkflowError("source_stale", "Assets differ from selected edition")
        for tid in state["stages"]["production"]["tasks"]:
            task = state["tasks"][tid]
            for item in ((task.get("production") or {}).get("preview") or {}).get("files", []):
                path = Path(item["path"])
                if not path.is_file():
                    raise WorkflowError("stale_approval", "Approved preview is missing or changed")
                with path.open("rb") as stream:
                    if hashlib.file_digest(stream, "sha256").hexdigest() != item["sha256"]:
                        raise WorkflowError("stale_approval", "Approved preview is missing or changed")
        for ref in state["approved_refs"].values():
            self._view(state).require(ref)
        return edition

    def delivery_manifest(self, workflow_id, effect_id=None):
        state = self.store.load(workflow_id)
        edition = self._delivery_guard(state, effect_id)
        return {"workflow_id": workflow_id, "edition_id": edition["edition_id"],
                "edition_hash": edition["content_hash"], "generation": state["generation"],
                "refs": deepcopy(state["approved_refs"]), "assets": deepcopy(edition.get("assets", {})), "sources": {
                    p: s["sha256"] for p, s in edition["sources"].items()}}
