"""Bridge to existing staged edits; models never mutate canonical source."""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import os
import tempfile
from pathlib import Path

from manim_studio import staged_edits
from manim_studio.agents.store import RunStore, digest
from manim_studio.catalog import entry_target, validate_catalog
from manim_studio.profiles import get_profile
from .context import source_snapshot
from .contracts import WorkflowError


def restore_asset(root, effect, raw):
    from manim_studio.research_files import read_project_file
    root = Path(root).resolve()
    path = root / effect["path"]
    lock = RunStore(root / ".manim-studio/workflow-v2/project-lock")
    with lock.lock():
        before = hashlib.sha256(read_project_file(root, effect["path"], 100 * 1024**2)).hexdigest()
        if before == effect["result_checksum"]:
            return {"checksum": before, "reconciled": True}
        if before != effect["base_checksum"] or hashlib.sha256(raw).hexdigest() != effect["result_checksum"]:
            raise WorkflowError("effect_uncertain", "Asset differs from both rollback base and result")
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".restore-")
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            if hashlib.sha256(read_project_file(root, effect["path"], 100 * 1024**2)).hexdigest() != before:
                raise WorkflowError("effect_uncertain", "Asset changed during staged restore")
            os.replace(temporary, path)
        finally:
            Path(temporary).unlink(missing_ok=True)
        return {"checksum": effect["result_checksum"], "reconciled": False}


def file_hash(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class ProductionAdapter:
    def __init__(self, project_root, catalog_path="catalog/scenes.yaml", builds_root="builds", *,
                 render_runner=subprocess.run, check_executables=True):
        self.root = Path(project_root).resolve()
        self.catalog, self.builds = catalog_path, builds_root
        catalog_file = (self.root / catalog_path).resolve()
        if not catalog_file.is_relative_to(self.root):
            raise WorkflowError("source_forbidden", "Catalog must be inside the project")
        self.catalog = catalog_file.relative_to(self.root).as_posix()
        self.render_runner, self.check_executables = render_runner, check_executables
        self.lock_store = RunStore(self.root / ".manim-studio" / "workflow-v2" / "project-lock")

    def entry(self, target):
        source_snapshot(self.root, self.catalog)
        catalog = validate_catalog(self.root, self.catalog)
        if not catalog.ok:
            raise WorkflowError("target_setup_required", "; ".join(catalog.errors))
        found = next((e for e in catalog.entries if entry_target(e) == target), None)
        if found is None:
            raise WorkflowError("target_setup_required", f"Register target first: {target}")
        return found

    def source(self, target):
        entry = self.entry(target)
        return source_snapshot(self.root, entry.source_path)

    def prepare(self, candidate, effect_id):
        entry = self.entry(candidate["target"])
        if entry.source_path != candidate["source_path"]:
            raise WorkflowError("source_stale", "Candidate source path differs from catalog")
        base = source_snapshot(self.root, entry.source_path, candidate["base_checksum"])
        try:
            module = ast.parse(candidate["source_text"])
        except SyntaxError as exc:
            raise WorkflowError("invalid_python", str(exc)) from exc
        if not any(isinstance(n, ast.ClassDef) and n.name == entry.class_name for n in module.body):
            raise WorkflowError("invalid_python", "Registered class must be preserved")
        with self.lock_store.lock():
            source_snapshot(self.root, entry.source_path, base["sha256"])
            normalized_base = base["text"].replace("\r\n", "\n")
            lines = normalized_base.splitlines(keepends=True)
            if not lines:
                raise WorkflowError("invalid_python", "Empty base source")
            proposal = staged_edits.propose_scene_patch(
                self.root, self.catalog, self.builds, entry,
                [{"op": "replace", "start_line": 1, "end_line": len(lines),
                  "expected": normalized_base, "text": candidate["source_text"]}],
                rationale=f"workflow-v2 effect:{effect_id}; {candidate['summary']}")
            staged_path = staged_edits.proposal_source_path(self.root, self.builds, proposal["proposal_id"])
            if staged_path.read_text(encoding="utf-8") != candidate["source_text"].replace("\r\n", "\n"):
                raise WorkflowError("source_stale", "Staged content differs from the candidate")
            result_checksum = hashlib.sha256(staged_path.read_bytes()).hexdigest()
        return {"proposal_id": proposal["proposal_id"], "target": candidate["target"],
                "source_path": entry.source_path, "base_checksum": base["sha256"],
                "result_checksum": result_checksum,
                "effect_id": effect_id, "preview": None}

    def preview(self, proposal):
        if proposal.get("group_proposals"):
            primary = self.preview({k: v for k, v in proposal.items() if k != "group_proposals"})
            peers = [self.preview(p) for p in proposal["group_proposals"]]
            primary["group_proposals"] = peers
            primary["preview"]["files"] += [f for p in peers for f in p["preview"]["files"]]
            return primary
        path = staged_edits.proposal_source_path(self.root, self.builds, proposal["proposal_id"])
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if checksum != proposal["result_checksum"]:
            raise WorkflowError("stale_approval", "Staged source changed before preview")
        validation = staged_edits.validate_scene_patch(self.root, self.builds, proposal["proposal_id"],
                                                       get_profile("draft"), self.check_executables)
        if validation["validation"]["status"] != "success":
            raise WorkflowError("validation_failed", "Staged preflight failed: " + json.dumps(validation["validation"], ensure_ascii=False)[:6000])
        metadata, build = staged_edits.render_scene_patch(
            self.root, self.builds, proposal["proposal_id"], get_profile("draft"),
            self.render_runner, self.check_executables)
        if build.status != "success":
            logs = []
            for name in ("stderr.log", "stdout.log"):
                log = Path(build.build_dir) / name
                if log.is_file():
                    logs.append(name + ": " + log.read_text(encoding="utf-8", errors="replace")[-3000:])
            raise WorkflowError("render_failed", f"Draft render failed: {build.build_id}\n" + "\n".join(logs))
        if not metadata["draft_render"].get("artifacts"):
            raise WorkflowError("render_failed", "Render produced no review artifacts")
        build_root = Path(build.build_dir).resolve()
        files = []
        for artifact in metadata["draft_render"]["artifacts"]:
            path = (build_root / artifact["path"]).resolve()
            if not path.is_relative_to(build_root) or not path.is_file():
                raise WorkflowError("render_failed", "Invalid preview artifact path")
            files.append({"path": str(path), "sha256": file_hash(path)})
        return {**proposal, "preview": {"build_id": build.build_id,
                "result_checksum": checksum, "evidence_hash": digest(metadata["draft_render"]),
                "artifacts": metadata["draft_render"]["artifacts"], "files": files}}

    def verify(self, proposal):
        for peer in proposal.get("group_proposals", []):
            self.verify(peer)
        preview = proposal.get("preview")
        if not preview:
            raise WorkflowError("preview_required", "Preview required before approval")
        metadata = staged_edits.inspect_scene_patch(self.root, self.builds, proposal["proposal_id"])
        path = staged_edits.proposal_source_path(self.root, self.builds, proposal["proposal_id"])
        if (hashlib.sha256(path.read_bytes()).hexdigest() != proposal["result_checksum"]
                or preview["result_checksum"] != proposal["result_checksum"]
                or not metadata.get("draft_render")
                or digest(metadata["draft_render"]) != preview["evidence_hash"]
                or metadata["draft_render"]["status"] != "success"
                or not metadata.get("validation") or metadata["validation"]["status"] != "success"):
            raise WorkflowError("stale_approval", "Preview/source evidence changed")
        build_root = Path(metadata["draft_render"]["build_dir"]).resolve()
        peer_files = [f for p in proposal.get("group_proposals", []) for f in p["preview"]["files"]]
        for artifact in preview["files"]:
            if artifact in peer_files:
                continue  # independently verified against the peer build root above
            path = Path(artifact["path"]).resolve()
            if not path.is_relative_to(build_root) or not path.is_file() or file_hash(path) != artifact["sha256"]:
                raise WorkflowError("stale_approval", "Rendered preview artifact changed")
        return metadata

    def prepare_group(self, candidate, effect_id, targets):
        primary = self.prepare(candidate, effect_id)
        peers = []
        for target in targets:
            if target == candidate["target"]:
                continue
            entry = self.entry(target)
            if entry.source_path != candidate["source_path"]:
                raise WorkflowError("invalid_scope", "Coupled targets must share the implementation source")
            peer = {**candidate, "scene_id": target.split("/")[-1], "target": target}
            peers.append(self.prepare(peer, effect_id + "-" + digest(target)[:8]))
        primary["group_proposals"] = peers
        return primary

    def apply(self, proposal):
        with self.lock_store.lock():
            self.verify(proposal)
            current = self.source(proposal["target"])["sha256"]
            if current == proposal["result_checksum"]:
                return {"status": "applied", "reconciled": True, "checksum": current}
            if current != proposal["base_checksum"]:
                raise WorkflowError("effect_uncertain", "Canonical source differs from both base and result")
            staged_edits.apply_scene_patch(self.root, self.builds, proposal["proposal_id"],
                                           self.entry(proposal["target"]), confirm="apply")
            current = self.source(proposal["target"])["sha256"]
            if current != proposal["result_checksum"]:
                raise WorkflowError("effect_uncertain", "Canonical source differs after apply")
            return {"status": "applied", "reconciled": False, "checksum": current}
