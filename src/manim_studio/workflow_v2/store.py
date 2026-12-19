from __future__ import annotations

from pathlib import Path
from copy import deepcopy
import hashlib
import os
import tempfile
from manim_studio.agents.store import RunStore, digest, read_json, safe_id, write_json
from .contracts import ID, REF, CASE_SCHEMA, PLAN_SCHEMA, EDITION_SCHEMA, WorkflowError, arr, obj, validate

STATE_SCHEMA = obj({
    "schema_version": {"const": 2}, "workflow_id": ID, "project_id": ID,
    "start_hash": {"type": "string"}, "project_root": {"type": "string"},
    "catalog_path": {"type": "string"}, "mode": {"enum": ["guided", "flexible"]},
    "policy": {"type": "object"}, "policy_version": {"const": 1},
    "skill_bindings": obj({r: {"type": "string"} for r in ("director", "designer", "creator")}),
    "generation": {"type": "integer", "minimum": 0},
    "lifecycle": {"enum": ["ACTIVE", "PAUSED", "CANCELLING", "CANCELLED", "COMPLETED"]},
    "cursor": {"enum": ["intent", "design", "production"]}, "created_at": {"type": "string"},
    "stages": obj({s: obj({"status": {"enum": ["PENDING", "WORKING", "WAITING_CONTEXT", "REVIEW_REQUIRED",
                                               "APPROVED", "BLOCKED", "STALE"]},
                            "proposed": arr(REF), "approved": arr(REF), "tasks": arr(ID)})
                   for s in ("intent", "design", "production")}),
    "tasks": {"type": "object"}, "approved_refs": {"type": "object", "additionalProperties": REF},
    "approvals": {"type": "array"}, "commands": {"type": "object"}, "effects": {"type": "object"},
    "last_error": {"type": ["object", "null"]}, "research": {"type": "object"}, "project_ref": REF,
    "cases": {"type": "object", "additionalProperties": {**CASE_SCHEMA, "properties": {
        **CASE_SCHEMA["properties"], "plans": arr(PLAN_SCHEMA)}}},
    "editions": {"type": "object", "additionalProperties": EDITION_SCHEMA}, "events": {"type": "array"},
    "current_edition": {"type": ["string", "null"]}, "reuse_attestations": {"type": "object"},
    "rollback_plan": {"type": ["object", "null"]},
    "dependency_evidence": {"type": "object"},
})

SPECIALIZATION_STATE_SCHEMA = deepcopy(STATE_SCHEMA)
SPECIALIZATION_STATE_SCHEMA["properties"].update({
    "schema_version": {"const": 3}, "contract_set": {"const": "specialization-v1"},
    "project_kind": {"enum": ["educational", "creative"]},
    "didactic_scope": {"enum": ["lesson", "demo", "not_applicable"]},
    "quality_acceptances": {"type": "object"},
    "registration_plan": {"type": ["object", "null"]}, "registrations": {"type": "object"},
    "skill_bindings": {"type": "object", "propertyNames": {"enum": [
        "director/intent", "designer/didactic", "designer/visual", "creator/production"]},
        "required": ["director/intent", "designer/visual", "creator/production"],
        "additionalProperties": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}})
SPECIALIZATION_STATE_SCHEMA["required"].extend(["contract_set", "project_kind", "didactic_scope"])


def validate_state(state):
    version = state.get("schema_version")
    if version not in {2, 3}:
        raise WorkflowError("unsupported_version", "Invalid workflow snapshot version")
    validate(SPECIALIZATION_STATE_SCHEMA if version == 3 else STATE_SCHEMA, state, "invalid_state")
    if version == 3:
        expected = {"director/intent", "designer/visual", "creator/production"}
        if state["didactic_scope"] == "lesson":
            expected.add("designer/didactic")
        if set(state["skill_bindings"]) != expected:
            raise WorkflowError("invalid_state", "Incomplete or incompatible pinned specialization profiles")
        if (state["project_kind"] == "creative") != (state["didactic_scope"] == "not_applicable"):
            raise WorkflowError("invalid_state", "Project kind and didactic scope are inconsistent")
        for task in state["tasks"].values():
            if not isinstance(task, dict) or f"{task.get('role')}/{task.get('phase')}" not in expected:
                raise WorkflowError("invalid_state", "Task phase must have a pinned role profile")
            if task.get("role") != {"intent": "director", "design": "designer", "production": "creator"}.get(task.get("stage")):
                raise WorkflowError("invalid_state", "Task role must match its stage")


class WorkflowStore:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, workflow_id):
        return self.root / "workflows" / safe_id(workflow_id)

    def lock(self, workflow_id):
        return RunStore(self.directory(workflow_id)).lock()

    def load(self, workflow_id):
        try:
            state = read_json(self.directory(workflow_id) / "state.json")
        except (FileNotFoundError, ValueError) as exc:
            raise WorkflowError("workflow_missing", workflow_id) from exc
        if state.get("schema_version") == 1:
            state.update(schema_version=2, cases={}, editions={}, events=[], current_edition=None,
                         reuse_attestations={}, rollback_plan=None)
        state.setdefault("dependency_evidence", {})
        if state.get("schema_version") == 3:
            state.setdefault("quality_acceptances", {})
        if state.get("workflow_id") != workflow_id:
            raise WorkflowError("unsupported_version", "Invalid workflow snapshot")
        validate_state(state)
        for edition in state["editions"].values():
            content = {key: edition[key] for key in ("selection", "sources", "assembly")}
            if "assets" in edition:
                content["assets"] = edition["assets"]
            if digest(content) != edition["content_hash"]:
                raise WorkflowError("edition_corrupt", "Immutable edition checksum mismatch")
        for key, task in state["tasks"].items():
            if task.get("task_id") != key or task.get("role") not in {"director", "designer", "creator"}:
                raise WorkflowError("invalid_state", "Task identity or role mismatch")
            if task.get("state") not in {"READY", "DISPATCH_PENDING", "RUNNING", "WAITING_CONTEXT",
                                         "REVIEW_REQUIRED", "APPROVED", "FAILED", "INTERRUPTED", "CANCELLED",
                                         "SUPERSEDED", "BLOCKED", "APPLY_PENDING"}:
                raise WorkflowError("invalid_state", "Unknown task state")
        return state

    def save(self, state):
        validate_state(state)
        path = self.directory(state["workflow_id"]) / "state.json"
        if path.exists():
            original = read_json(path)
            backup = path.with_name("state-v1-backup.json")
            if original.get("schema_version") == 1 and not backup.exists():
                write_json(backup, original)
        write_json(path, state)

    def retain_content(self, raw):
        sha = hashlib.sha256(raw).hexdigest()
        target = self.root / "content" / sha
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            self.content(sha)
            return sha
        fd, temporary = tempfile.mkstemp(dir=target.parent, prefix=".content-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return sha

    def content(self, sha):
        if len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            raise WorkflowError("restore_unavailable", "Invalid content hash")
        raw = (self.root / "content" / sha).read_bytes()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise WorkflowError("restore_unavailable", "Operational restore content is corrupt")
        return raw
