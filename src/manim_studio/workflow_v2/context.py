"""Bounded, deterministic injection; this is not a filesystem isolation boundary."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from manim_studio.agents.store import digest
from .artifacts import ApprovalView
from .contracts import FEEDBACK, WorkflowError, arr, obj, payload_schema, role_contract, validate
from .role_skills import binding
from .runtime_references import runtime_cards
from .dependencies import consumption, project_payload

ALLOWED = {"director": {"project", "intent"},
           "designer": {"project", "intent", "style", "design", "scene_task"},
           "creator": {"project", "intent", "style", "scene_task", "design"}}
BLOCKED_PARTS = {".git", ".codex", ".manim-studio", ".env", "node_modules", ".venv"}


def serialize(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def source_snapshot(root, path, expected_sha256=None):
    root = Path(root).resolve()
    relative = Path(path)
    if relative.is_absolute() or any(p.casefold() in BLOCKED_PARTS or p.startswith(".env") for p in relative.parts):
        raise WorkflowError("source_forbidden", path)
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise WorkflowError("source_forbidden", f"Not a file inside project: {path}")
    if any(p.casefold() in BLOCKED_PARTS or p.startswith(".env") for p in resolved.relative_to(root).parts):
        raise WorkflowError("source_forbidden", "Resolved source is in a private directory")
    if resolved.suffix.lower() not in {".py", ".md", ".yaml", ".yml", ".json", ".txt"}:
        raise WorkflowError("capability_missing", "Only selected textual source can be injected")
    raw = resolved.read_bytes()
    if len(raw) > 256_000:
        raise WorkflowError("context_budget_exceeded", "Selected source exceeds 256 KB")
    checksum = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and expected_sha256 != checksum:
        raise WorkflowError("source_stale", path)
    return {"path": relative.as_posix(), "sha256": checksum, "text": raw.decode("utf-8")}


@dataclass(frozen=True)
class ContextSelection:
    task_id: str
    role: str
    mode: str
    refs: list[dict]
    sources: list[dict] = field(default_factory=list)
    local_working: dict = field(default_factory=dict)
    optional: list[dict] = field(default_factory=list)
    contract_set: str = "legacy-v1"
    phase: str | None = None
    project_kind: str | None = None
    didactic_scope: str | None = None


class ContextBuilder:
    def __init__(self, repository, project_root, budget_bytes=100_000, *, references=None):
        self.references = references
        self.repository, self.project_root, self.budget_bytes = repository, Path(project_root), budget_bytes

    def build(self, selection: ContextSelection, approvals: ApprovalView):
        if selection.role not in ALLOWED:
            raise WorkflowError("invalid_role", selection.role)
        kind, version = role_contract(selection.role, selection.contract_set, selection.phase)
        specialized = selection.contract_set == "specialization-v1"
        local_schema = obj({"feedback": arr(FEEDBACK),
                            "answers": arr(obj({"id": {"type": "string"}, "answer": {"type": "string"}})),
                            "previous_proposal": {"anyOf": [payload_schema(kind, version), {"type": "null"}]},
                            "mode": {"const": selection.mode},
                            "diagnostics": arr(obj({"criterion_id": {"type": "string"},
                                                     "message": {"type": "string"},
                                                     "evidence_ref": {"type": "string"}}))}, required=[])
        validate(local_schema, selection.local_working, "role_access_denied")
        skill = binding(selection.role, selection.mode, contract_set=selection.contract_set,
                        phase=selection.phase, project_kind=selection.project_kind,
                        didactic_scope=selection.didactic_scope)
        artifacts = []
        scoped = [approvals.require(r)["payload"] for r in selection.refs if approvals.require(r)["kind"] == "scene_task"] if specialized and selection.role == "creator" else None
        for ref in selection.refs:
            artifact = approvals.require(ref)
            allowed = ALLOWED[selection.role] | ({"didactic_plan"} if specialized and selection.role == "designer" else set())
            if artifact["kind"] not in allowed:
                raise WorkflowError("role_access_denied", artifact["kind"])
            if specialized:
                expected = {"project": 2, "intent": 2, "design": 2, "scene_task": 2,
                            "style": 1, "didactic_plan": 1}[artifact["kind"]]
                if artifact["payload_version"] != expected:
                    raise WorkflowError("unsupported_version", "Explicit migration required for legacy specialization input")
                if artifact["kind"] == "project" and any(
                        artifact["payload"][key] != getattr(selection, key)
                        for key in ("project_kind", "didactic_scope")):
                    raise WorkflowError("invalid_role_policy", "Profile does not match the approved project")
                if selection.phase == "didactic" and artifact["kind"] not in {"project", "intent", "didactic_plan"}:
                    raise WorkflowError("role_access_denied", "Didactic phase cannot consume visual design")
                if artifact["kind"] == "didactic_plan" and selection.phase == "visual" and artifact["payload"]["gate"]["status"] != "READY":
                    raise WorkflowError("context_required", "Visual planning requires a READY didactic plan")
            content = project_payload(selection.role, artifact["kind"], artifact["payload"], scoped)
            artifacts.append({"ref": ref, "kind": artifact["kind"], "payload": content})
            if selection.role == "creator" and artifact["kind"] == "scene_task":
                for dependency in artifact["dependencies"]:
                    prior = approvals.require(dependency)
                    if prior["kind"] == "scene_task":
                        artifacts.append({"ref": dependency, "kind": "continuity",
                                          "payload": {"scene_id": prior["payload"]["scene_id"],
                                                      "continuity": prior["payload"]["continuity"]}})
        kinds = {a["kind"] for a in artifacts}
        required = {"director": {"project"}, "designer": {"project", "intent"},
                    "creator": {"project", "intent", "design", "style", "scene_task"}}[selection.role]
        if specialized and selection.phase == "visual" and selection.didactic_scope == "lesson":
            required = required | {"didactic_plan"}
        if not required <= kinds:
            raise WorkflowError("context_required", "Missing required role artifacts: " + str(sorted(required - kinds)))
        for artifact in artifacts:
            for asset in artifact["payload"].get("assets", []):
                relative = Path(asset["path"])
                resolved = (self.project_root / relative).resolve()
                if (relative.is_absolute() or not resolved.is_relative_to(self.project_root.resolve())
                        or any(p.casefold() in BLOCKED_PARTS or p.startswith(".env") for p in relative.parts)):
                    raise WorkflowError("source_forbidden", "Asset escapes the allowed workspace")
                if not resolved.is_file() or hashlib.sha256(resolved.read_bytes()).hexdigest() != asset["sha256"]:
                    raise WorkflowError("source_stale", "Asset is missing or changed: " + asset["path"])
        sources = []
        for source in selection.sources:
            if selection.role != "creator":
                raise WorkflowError("role_access_denied", "Only Creator receives selected Python sources")
            sources.append(source_snapshot(self.project_root, source["path"], source["sha256"]))
        if selection.role == "creator" and not sources:
            raise WorkflowError("context_required", "Creator needs the selected source and base checksum")
        project = [a for a in artifacts if a["kind"] == "project"]
        packet = {"schema_version": 1, "project_id": self.repository.project_id,
                  "workflow_id": self.repository.workflow_id, "task_id": selection.task_id,
                  "role": selection.role, "effective_mode": selection.mode, "global": skill,
                  "project": project, "task": [a for a in artifacts if a["kind"] != "project"],
                  "local_working": {"sources": sources, **selection.local_working}, "optional": []}
        references = None
        if selection.role == "creator":
            targets = {a["payload"]["target"] for a in artifacts if a["kind"] == "scene_task"}
            style = next(a["payload"] for a in artifacts if a["kind"] == "style")
            references = (self.references(targets, style) if self.references else
                          {"runtime": runtime_cards(dict.fromkeys(targets), style), "project": []})
            packet.update(schema_version=2, references=references)
        if specialized:
            packet.update(contract_set=selection.contract_set, phase=selection.phase)
        if len(serialize(packet).encode("utf-8")) > self.budget_bytes:
            raise WorkflowError("context_budget_exceeded", "Required context exceeds the role byte budget")
        omitted = []
        for item in selection.optional:
            packet["optional"].append(item)
            if len(serialize(packet).encode("utf-8")) > self.budget_bytes:
                packet["optional"].pop()
                omitted.append(item.get("id", digest(item)))
        text = serialize(packet)
        components = [{"kind": a["kind"], "ref": a["ref"], "bytes": len(serialize(a).encode("utf-8"))}
                      for a in artifacts]
        return {"text": text, "packet": packet, "manifest": {
            "builder_version": 4 if references else (3 if specialized else 2), "packet_hash": digest(text), "bytes_utf8": len(text.encode("utf-8")),
            "consumption": consumption(artifacts, sources, references),
            "layer_bytes": {k: len(serialize(packet[k]).encode("utf-8"))
                            for k in ("global", "project", "task", "local_working", "optional", "references") if k in packet},
            "components": components, "omitted": omitted, "source_count": len(sources),
            "skill_fingerprint": skill["fingerprint"], "token_estimate": None,
            "token_estimate_reason": "no_verified_tokenizer", "input_visibility": "partial",
            "filesystem_isolation": False}}
