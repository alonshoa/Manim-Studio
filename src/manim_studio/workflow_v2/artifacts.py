"""Immutable, checksum-verified artifacts. Approval is a separate controller view."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from manim_studio.agents.store import RunStore, digest, now, read_json, safe_id, write_json
from .contracts import REF, WorkflowError, envelope_schema, semantic, validate


def ref_of(artifact):
    return {key: artifact[key] for key in ("artifact_id", "revision", "payload_hash")}


class ArtifactRepository:
    def __init__(self, root, project_id, workflow_id):
        self.root = Path(root).resolve()
        self.project_id, self.workflow_id = safe_id(project_id), safe_id(workflow_id)
        self.root.mkdir(parents=True, exist_ok=True)
        self.locks = RunStore(self.root / ".metadata")

    def path(self, ref):
        validate(REF, ref)
        return self.root / safe_id(ref["artifact_id"]) / str(ref["revision"]) / "artifact.json"

    def get(self, ref, _stack=None, _memo=None):
        validate(REF, ref)
        stack = set() if _stack is None else _stack
        memo = {} if _memo is None else _memo
        key = (ref["artifact_id"], ref["revision"])
        if key in stack:
            raise WorkflowError("dependency_cycle", "Artifact dependency cycle")
        if key in memo:
            if ref_of(memo[key]) != ref:
                raise WorkflowError("artifact_mismatch", "Conflicting dependency references")
            return memo[key]
        try:
            artifact = read_json(self.path(ref))
        except (FileNotFoundError, ValueError) as exc:
            raise WorkflowError("artifact_missing", str(ref)) from exc
        version = artifact.get("payload_version", 1)
        schema = envelope_schema(artifact.get("kind"), version)
        validate(schema, artifact)
        if artifact["provenance"]["schema_hash"] != digest(schema):
            raise WorkflowError("unsupported_version", "Artifact schema fingerprint differs from the installed schema")
        if (artifact["project_id"] != self.project_id or artifact["workflow_id"] != self.workflow_id
                or ref_of(artifact) != ref or digest(artifact["payload"]) != ref["payload_hash"]):
            raise WorkflowError("artifact_mismatch", "Artifact ownership, identity or checksum changed")
        semantic(artifact["kind"], artifact["payload"], version)
        for dependency in artifact["dependencies"]:
            self.get(dependency, stack | {key}, memo)
        self._specialization_dependencies(artifact["kind"], version, artifact["payload"], artifact["dependencies"], memo)
        memo[key] = artifact
        return artifact

    def _specialization_dependencies(self, kind, version, payload, dependencies, resolved):
        if kind == "design" and version == 2 and payload["didactic_ref"] is not None:
            ref = payload["didactic_ref"]
            if ref not in dependencies:
                raise WorkflowError("invalid_dependency", "Design requires its exact didactic plan dependency")
            plan = resolved[ref["artifact_id"], ref["revision"]]
            if plan["kind"] != "didactic_plan":
                raise WorkflowError("invalid_dependency", "Design requires a didactic plan dependency")
            if plan["payload"]["gate"]["status"] != "READY":
                raise WorkflowError("invalid_dependency", "Design requires a READY didactic plan")
        if kind == "scene_task" and version == 2:
            ref = payload["design_ref"]
            if ref not in dependencies:
                raise WorkflowError("invalid_dependency", "Resolved scene requires its exact design dependency")
            design = resolved[ref["artifact_id"], ref["revision"]]
            if design["kind"] != "design" or design["payload_version"] != 2 or payload["scene_id"] not in {
                    s["scene_id"] for s in design["payload"]["scenes"]}:
                raise WorkflowError("invalid_dependency", "Resolved scene must belong to a versioned logical design")

    def publish(self, artifact_id, kind, payload, dependencies, *, actor, role, task_id,
                run_id=None, thread_id=None, packet_hash=None, payload_version=1):
        safe_id(artifact_id)
        semantic(kind, payload, payload_version)
        validate({"type": "array", "items": REF}, dependencies)
        kinds = set()
        resolved = {}
        for dep in dependencies:
            artifact = self.get(dep)
            resolved[dep["artifact_id"], dep["revision"]] = artifact
            kinds.add(artifact["kind"])
            if artifact["artifact_id"] == artifact_id:
                raise WorkflowError("dependency_cycle", "An artifact cannot depend on its own revision")
        required = {"project": set(), "intent": {"project"}, "style": {"project"},
                    "design": {"intent", "style"}, "scene_task": {"design", "style"},
                    "production_candidate": {"scene_task", "design", "style"},
                    "didactic_plan": {"project", "intent"}}[kind]
        self._specialization_dependencies(kind, payload_version, payload, dependencies, resolved)
        if not required <= kinds or (kind == "project" and dependencies):
            raise WorkflowError("invalid_dependency", f"{kind} requires dependency kinds {sorted(required)}")
        with self.locks.lock():
            parent = self.root / artifact_id
            parent.mkdir(exist_ok=True)
            revision = 1 + max((int(p.name) for p in parent.iterdir() if p.name.isdigit()), default=0)
            artifact = {"schema_version": 1, "kind": kind, "payload_version": payload_version,
                        "project_id": self.project_id, "workflow_id": self.workflow_id,
                        "artifact_id": artifact_id, "revision": revision, "payload": payload,
                        "dependencies": dependencies, "payload_hash": digest(payload),
                        "provenance": {"actor": actor, "role": role, "task_id": task_id,
                                       "run_id": run_id, "thread_id": thread_id, "packet_hash": packet_hash,
                                       "schema_hash": digest(envelope_schema(kind, payload_version)), "created_at": now()}}
            validate(envelope_schema(kind, payload_version), artifact)
            temporary = Path(tempfile.mkdtemp(prefix=".publish-", dir=parent))
            try:
                write_json(temporary / "artifact.json", artifact)
                os.replace(temporary, parent / str(revision))
            finally:
                if temporary.exists():
                    shutil.rmtree(temporary)
        return ref_of(artifact)


class ApprovalView:
    def __init__(self, repository, approved_refs, attestations=None, quality_acceptances=None):
        self.repository, self.approved = repository, approved_refs
        self.attestations = attestations or {}
        self.quality_acceptances = quality_acceptances

    def require(self, ref):
        artifact = self.repository.get(ref)
        if self.approved.get(ref["artifact_id"]) != ref:
            raise WorkflowError("dependency_stale", f"Not currently approved: {ref['artifact_id']}")
        if artifact["kind"] == "didactic_plan" and self.quality_acceptances is not None:
            receipt = self.quality_acceptances.get(digest(ref), {})
            if (receipt.get("ref") != ref or receipt.get("kind") != "didactic_quality" or
                    receipt.get("actor") != "orchestrator" or
                    receipt.get("dependencies") != artifact["dependencies"] or
                    receipt.get("proof_hash") != digest({k: v for k, v in receipt.items() if k != "proof_hash"}) or
                    artifact["payload"]["gate"]["status"] != "READY"):
                raise WorkflowError("quality_gate_failed", "Missing or invalid didactic quality acceptance")
        attestation = self.attestations.get(digest(ref))
        dependencies = artifact["dependencies"]
        if attestation:
            if attestation.get("schema_version") != 1 or attestation.get("proof_hash") != digest(
                    {k: v for k, v in attestation.items() if k != "proof_hash"}):
                raise WorkflowError("dependency_stale", "Reuse proof is missing or changed; review dependencies")
            if attestation["ref"] != ref or attestation["payload_hash"] != artifact["payload_hash"]:
                raise WorkflowError("dependency_stale", "Reuse attestation does not match artifact")
            dependencies = attestation["dependencies"]
        for dep in dependencies:
            self.require(dep)
        return artifact

    def fingerprint(self, refs):
        for ref in refs:
            self.require(ref)
        return digest(refs)
