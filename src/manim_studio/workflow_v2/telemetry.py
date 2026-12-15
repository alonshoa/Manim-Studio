"""Parent-side bridge. Research never drives workflow transitions or model work."""
from __future__ import annotations

from pathlib import Path
from copy import deepcopy
import hashlib

from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.research_workflow import WorkflowResearch, usage_record, operator_coverage
from manim_studio.research_workflow_coverage import control_manifest
from .contracts import WorkflowError
from .context import source_snapshot


def service(state):
    return WorkflowResearch(state["research"]["binding"]["root"]) if state["research"].get("binding") else None


def permit(state):
    research = service(state)
    if not research:
        return None
    return research.permit(state["research"]["binding"]["binding_id"])


def sync(controller, state):
    research = service(state)
    if not research:
        return None
    binding = state["research"]["binding"]
    for event in state["events"]:
        seal_id = state["research"].get("seals", {}).get(event["id"])
        if seal_id:
            research.deliver_sealed(binding["binding_id"], seal_id, event)
    try:
        binding = research.activate(binding)
    except Exception as exc:
        if getattr(exc, "code", None) == "research_epoch_closed":
            return research.status(binding["binding_id"])
        raise
    current = research.permit(binding["binding_id"])
    if not current:
        return research.status(binding["binding_id"])
    pending = []
    def retain(identity, kind, raw, *, name=None, links=None, expected=None):
        result = research.content(binding, identity, kind, raw, name=name, links=links, expected_epoch=expected)
        if result is None or result.get("content", {}).get("status") != "retained":
            pending.append(identity)
        return result
    for event in state["events"]:
        capture = event.get("capture")
        if event["sequence"] < binding["first_sequence"] or not capture or capture["binding_id"] != binding["binding_id"]:
            continue
        if research.lookup(binding["binding_id"], event["id"]):
            continue
        if capture["epoch"] != current["epoch"]:
            pending.append(event["id"])
            continue
        # Each event has immutable identity and payload; delivery retries are aliases.
        research.observe(binding["binding_id"], event["id"], "transition", event,
                         content=__import__('json').dumps(event, ensure_ascii=False).encode("utf-8"),
                         name=event["id"] + ".json", permit=capture)
    repo = controller.repo(state)
    refs = list(state["approved_refs"].values())
    refs += [r for t in state["tasks"].values() for r in t["proposed"]]
    refs += [r for event in state["events"] if event["kind"] == "artifact.proposed"
             for r in event["payload"]["refs"]]
    refs = list({digest(r): r for r in refs}.values())
    for ref in refs:
        prior = research.lookup(binding["binding_id"], "artifact:" + digest(ref))
        if prior:
            if prior.get("content", {}).get("status") != "retained":
                if prior.get("content", {}).get("status") == "purged" or prior["epoch"] != current["epoch"]:
                    pending.append("artifact:" + digest(ref))
                    continue
        allowed = state["research"].get("captured_refs", {}).get(digest(ref)) == current["epoch"]
        baseline = ref in binding.get("baseline_refs", []) and current["epoch"] == binding["epoch"]
        if not allowed and not baseline and not prior:
            pending.append("uncaptured-ref:" + digest(ref))
            continue
        artifact = repo.get(ref)
        if not prior or prior.get("content", {}).get("status") != "retained":
            retain("artifact:" + digest(ref), "artifact-content", repo.path(ref).read_bytes(),
                   name=ref["artifact_id"] + ".json", links={"ref": ref})
        if artifact["kind"] == "production_candidate":
            payload = artifact["payload"]
            selected = next((t for t in state["tasks"].values() if ref in t["proposed"] and t["state"] == "APPROVED"), None)
            if selected and (state["research"].get("applied_refs", {}).get(digest(ref)) == current["epoch"] or baseline):
                path = Path(state["project_root"]) / payload["source_path"]
                expected = (selected.get("production") or {}).get("result_checksum")
                raw = path.read_bytes()
                sha = hashlib.sha256(raw).hexdigest()
                if expected and sha == expected:
                    retain("source:" + digest([ref, payload["source_path"], sha]), "source", raw,
                           name=path.name, links={"ref": ref, "source_checksum": sha})
        for asset in artifact["payload"].get("assets", []):
            path = (Path(state["project_root"]) / asset["path"]).resolve()
            if not path.is_relative_to(Path(state["project_root"]).resolve()) or not path.is_file():
                pending.append("asset:" + asset["path"])
                continue
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != asset["sha256"]:
                pending.append("asset:" + asset["path"])
                continue
            retain("asset:" + digest([ref, asset["id"], asset["path"], asset["sha256"]]), "asset", raw,
                   name=path.name, links={"ref": ref, "asset_id": asset["id"], "source_checksum": asset["sha256"]})
    for eid, edition in state["editions"].items():
        # Editions published during this binding, or current baseline explicitly selected at bind.
        allowed = state["research"].get("captured_editions", {}).get(eid) == current["epoch"]
        baseline = eid == binding.get("baseline_edition") and current["epoch"] == binding["epoch"]
        if not allowed and not baseline:
            continue
        exported = {k: deepcopy(edition[k]) for k in ("edition_id", "parent", "created_at", "content_hash")}
        exported["assembly_hash"] = digest(edition["assembly"])
        exported["refs"] = deepcopy(edition["selection"]["approved_refs"])
        retain("edition:" + eid, "edition", __import__('json').dumps(exported, ensure_ascii=False).encode("utf-8"),
               name=eid + ".json", links={"edition_id": eid})
        for path, sha in edition.get("assets", {}).items():
            retain("edition-asset:" + digest([eid, path, sha]), "asset", controller.store.content(sha), name=Path(path).name,
                   links={"edition_id": eid, "source_path": path, "source_checksum": sha})
    for task in state["tasks"].values():
        for attempt in task["attempts"]:
            effect = state["effects"][attempt["effect_id"]]
            if effect.get("capture_epoch") != current["epoch"] or effect.get("binding_id") != binding["binding_id"]:
                continue
            request = effect["request"]
            retain("request:" + attempt["effect_id"], "input-packet", __import__('json').dumps(request, ensure_ascii=False).encode("utf-8"),
                   name="request.json", links={"request_id": attempt["effect_id"], "task_id": task["task_id"]})
            if attempt.get("consumed") and attempt.get("run_id"):
                usage_permit = research.permit(binding["binding_id"], effect["capture_epoch"])
                record = attempt.get("record", {})
                if (record.get("research_capture") or {}).get("error"):
                    pending.append("run-evidence:" + attempt["run_id"])
                if usage_permit:
                    research.observe(binding["binding_id"], attempt["run_id"] + ":usage", "usage",
                        usage_record({**record, "run_id": attempt["run_id"], "task_id": task["task_id"], "role": task["role"]},
                            {**effect, "request_id": attempt["effect_id"]},
                            (record.get("research_capture") or {}).get("error")), permit=usage_permit)
                # Test doubles and interrupted workers may have no stream observer.
                for name in ("result.json", "candidate-output.json"):
                    path = Path(attempt["directory"]) / name
                    if path.is_file():
                        retain(f"{attempt['run_id']}:{name}", "run-content", path.read_bytes(), name=name,
                               links={"run_id": attempt["run_id"]}, expected=effect["capture_epoch"])
        proposal = task.get("production") or {}
        if not any(state["research"].get("captured_refs", {}).get(digest(r)) == current["epoch"]
                   or (r in binding.get("baseline_refs", []) and current["epoch"] == binding["epoch"])
                   for r in task["proposed"]):
            continue
        preview = proposal.get("preview") or {}
        for item in preview.get("files", []):
            path = Path(item["path"]).resolve()
            # Only verified preview refs produced by this controller's adapter.
            if not path.is_relative_to(Path(state["project_root"]).resolve()) or not path.is_file():
                pending.append("preview:" + item["sha256"])
                continue
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != item["sha256"]:
                pending.append("preview:" + item["sha256"])
                continue
            retain("preview:" + digest([preview["build_id"], task["task_id"], item["sha256"]]), "media", raw, name=path.name,
                   links={"build_id": preview["build_id"], "task_id": task["task_id"]})
    checkpoint = control_manifest(state, binding)
    checkpoint["operator"] = (operator_coverage(binding["root"], binding["session_id"], binding["operator_thread_id"])
                              if binding.get("operator_thread_id") else {"verified": False, "in_scope": False})
    checkpoint["pending_events"] = sorted(set(pending))
    checkpoint["ack_sequence"] = binding["first_sequence"] - 1
    for event in state["events"]:
        if event["sequence"] < binding["first_sequence"]:
            continue
        capture = event.get("capture") or {}
        if capture.get("binding_id") == binding["binding_id"] and not research.lookup(binding["binding_id"], event["id"]):
            break
        checkpoint["ack_sequence"] = event["sequence"]
    p = research.permit(binding["binding_id"])
    if p:
        research.observe(binding["binding_id"], "checkpoint:" + digest(checkpoint), "checkpoint", checkpoint, permit=p)
    result = research.status(binding["binding_id"])
    result["pending"] = sorted(set(pending))
    result["archive_errors"] = list(state["research"].get("archive_errors", []))
    result["content_ready"] = result["content_ready"] and not pending and not result["archive_errors"]
    return result


def before_dispatch(controller, state, effect):
    research = service(state)
    if not research:
        return None
    binding = state["research"]["binding"]
    p = research.permit(binding["binding_id"])
    if not p:
        # Paused collection does not pause authoring and must not backfill it later.
        return None
    status = sync(controller, state)
    if binding["required"] and not status["content_ready"]:
        raise WorkflowError("content_not_ready", "Research content/source checkpoint is incomplete; inspect research status")
    result = research.content(binding, "request:" + effect["effect_id"], "input-packet",
        __import__('json').dumps(effect["request"], ensure_ascii=False).encode("utf-8"), name="request.json",
        links={"request_id": effect["effect_id"], "task_id": effect["task_id"]}, expected_epoch=p["epoch"])
    if binding["required"] and (not result or result["content"]["status"] != "retained"):
        raise WorkflowError("content_not_ready", "Input packet was not archived")
    research.observe(binding["binding_id"], "expected:" + effect["effect_id"], "expected-request",
        {"request_id": effect["effect_id"], "run_id": None, "phase": "prepared", "role": effect["request"]["role"],
         "task_id": effect["task_id"], "stage": effect.get("stage"), "scene_id": effect.get("scene_id"),
         "case_id": effect.get("case_id")}, permit=p)
    context = {"root": binding["root"], "binding": binding, "epoch": p["epoch"],
               "case_id": effect.get("case_id"), "scene_id": effect.get("scene_id"),
               "stage": effect.get("stage"), "request_id": effect["effect_id"], "request_hash": digest(effect["request"])}
    write_json(controller.store.root / "research-requests" / (effect["effect_id"] + ".json"), context)
    return p["epoch"]
