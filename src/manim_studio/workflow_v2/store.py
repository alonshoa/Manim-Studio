from __future__ import annotations

from pathlib import Path
from manim_studio.agents.store import RunStore, read_json, safe_id, write_json
from .contracts import ID, REF, WorkflowError, arr, obj, validate

STATE_SCHEMA = obj({
    "schema_version": {"const": 1}, "workflow_id": ID, "project_id": ID,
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
})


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
        if state.get("schema_version") != 1 or state.get("workflow_id") != workflow_id:
            raise WorkflowError("unsupported_version", "Invalid workflow snapshot")
        validate(STATE_SCHEMA, state, "invalid_state")
        for key, task in state["tasks"].items():
            if task.get("task_id") != key or task.get("role") not in {"director", "designer", "creator"}:
                raise WorkflowError("invalid_state", "Task identity or role mismatch")
            if task.get("state") not in {"READY", "DISPATCH_PENDING", "RUNNING", "WAITING_CONTEXT",
                                         "REVIEW_REQUIRED", "APPROVED", "FAILED", "INTERRUPTED", "CANCELLED",
                                         "SUPERSEDED", "BLOCKED", "APPLY_PENDING"}:
                raise WorkflowError("invalid_state", "Unknown task state")
        return state

    def save(self, state):
        validate(STATE_SCHEMA, state, "invalid_state")
        write_json(self.directory(state["workflow_id"]) / "state.json", state)
