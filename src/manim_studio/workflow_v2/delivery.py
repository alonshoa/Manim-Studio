"""Explicit workflow ownership and delivery guards shared by existing services."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict
from functools import wraps
from pathlib import Path
import json
import subprocess
import time
import hashlib
from uuid import uuid4

from manim_studio.agents.store import RunStore, digest, read_json, write_json
from .contracts import WorkflowError

CONTEXT = ContextVar("workflow_delivery_context", default=None)


def registry(root):
    return Path(root) / ".manim-studio" / "workflow-v2" / "managed-targets.json"


def register(state, store, release=False):
    path = registry(state["project_root"])
    with RunStore(path.parent / "ownership").lock():
        owners = read_json(path) if path.exists() else {}
        project = read_json(Path(store) / "workflows" / state["workflow_id"] / "artifacts" / "project" / "1" / "artifact.json")["payload"]
        owner = {"workflow_id": state["workflow_id"], "store": str(Path(store).resolve())}
        targets = set(project["targets"])
        for record in state.get("registrations", {}).values():
            targets.update(r["target"] for r in record["registrations"])
        for effect in state["effects"].values():
            if effect["kind"] == "register-scenes":
                targets.update(r["target"] for r in effect["plan"]["registrations"])
        for target in sorted(targets):
            if release:
                if owners.get(target) == owner:
                    owners.pop(target, None)
            elif target in owners and owners[target] != owner:
                raise WorkflowError("workflow_ownership_conflict", target)
            else:
                owners[target] = owner
        write_json(path, owners)


def guard(root, target):
    path = registry(root)
    if not path.exists():
        return
    owner = read_json(path).get(target)
    if not owner:
        return
    context = CONTEXT.get()
    if not context or context["workflow_id"] != owner["workflow_id"] or context["store"] != owner["store"]:
        raise WorkflowError("workflow_context_required", "Managed target requires explicit workflow delivery or release-management")
    # Staged preview has its own source/approval gates; final delivery validates edition.
    if context.get("kind") == "preview":
        return
    from .controller import WorkflowController
    current = WorkflowController(owner["store"]).delivery_manifest(owner["workflow_id"], context.get("effect_id"))
    if current != context["manifest"]:
        raise WorkflowError("stale_edition", "Selected edition changed during delivery")


@contextmanager
def scope(controller, state, *, kind="preview", manifest=None, effect_id=None):
    token = CONTEXT.set({"workflow_id": state["workflow_id"], "store": str(controller.store.root),
                         "root": state["project_root"], "kind": kind, "manifest": manifest,
                         "controller": controller, "binding": state["research"].get("binding"), "effect_id": effect_id})
    try:
        yield CONTEXT.get()
    finally:
        CONTEXT.reset(token)


def observe_delivery(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        root = kwargs.get("repo_root", args[0] if args else None)
        entry = kwargs.get("entry", args[1] if len(args) > 1 else None)
        if function.__name__ == "render_scene":
            from manim_studio.catalog import entry_target
            guard(root, entry_target(entry))
        else:
            entries = kwargs.get("entries", args[2] if len(args) > 2 else [])
            from manim_studio.catalog import entry_target
            for item in entries:
                guard(root, entry_target(item))
        context = CONTEXT.get()
        profile = kwargs.get("profile", args[2] if function.__name__ == "render_scene" and len(args) > 2 else
                             args[3] if len(args) > 3 else None)
        target = entry_target(entry) if function.__name__ == "render_scene" else str(entry)
        observation_id = "render-" + uuid4().hex
        started = time.monotonic()
        research = None
        permit = None
        def collect(function, *values, required=False, **options):
            try:
                return function(*values, **options)
            except Exception as exc:
                if context:
                    context.setdefault("archive_errors", []).append(getattr(exc, "code", "archive_failed"))
                if required and context["binding"].get("required"):
                    raise WorkflowError("content_not_ready", "Research evidence checkpoint failed before render") from exc
                return None
        if context and context.get("binding"):
            from manim_studio.research_workflow import WorkflowResearch
            research = WorkflowResearch(context["binding"]["root"])
            permit = collect(research.permit, context["binding"]["binding_id"], required=True)
            if permit:
                collect(research.observe, context["binding"]["binding_id"], observation_id + ":start", "render",
                    {"phase": "start", "render_id": observation_id, "operation": function.__name__,
                     "reason": context["kind"], "profile": getattr(profile, "name", None), "target": target}, permit=permit, required=True)
        try:
            result = function(*args, **kwargs)
            status, error = result.status, None
        except Exception as exc:
            status, error = "failed", getattr(exc, "code", type(exc).__name__)
            raise
        finally:
            if research and permit:
                finished_permit = collect(research.permit, context["binding"]["binding_id"], permit["epoch"])
                if finished_permit:
                    collect(research.observe, context["binding"]["binding_id"], observation_id + ":finish", "render",
                        {"phase": "finish", "render_id": observation_id, "operation": function.__name__,
                         "reason": context["kind"], "status": status, "error_code": error,
                         "profile": getattr(profile, "name", None), "target": target,
                         "wall_ms": round((time.monotonic() - started) * 1000)}, permit=finished_permit)
        if research and permit:
            build_root = Path(result.build_dir)
            for path in build_root.rglob("*"):
                if path.is_file() and (path.suffix in {".json", ".log", ".mp4", ".png", ".pptx", ".html"}):
                    if not path.resolve().is_relative_to(build_root.resolve()):
                        context.setdefault("archive_errors", []).append("unsafe_build_artifact")
                        continue
                    role = "media" if path.suffix in {".mp4", ".png", ".pptx"} else "render-content"
                    collect(research.file, context["binding"], observation_id + ":" + path.relative_to(build_root).as_posix(),
                        role, path, links={"build_id": result.build_id}, expected_epoch=permit["epoch"])
        return result
    return wrapped


def perform(controller, state, effect):
    from manim_studio.builds import render_scene, build_deck, export_deck
    from manim_studio.catalog import validate_catalog
    from manim_studio.profiles import get_profile
    manifest = controller.delivery_manifest(state["workflow_id"], effect["effect_id"])
    if manifest["edition_id"] != effect["edition_id"] or manifest["edition_hash"] != effect["edition_hash"]:
        raise WorkflowError("stale_edition", "Delivery effect targets a different edition")
    catalog = validate_catalog(state["project_root"], state["catalog_path"])
    if not catalog.ok:
        raise WorkflowError("target_setup_required", "; ".join(catalog.errors))
    specs = {r["payload"]["target"]: r["payload"] for r in
             (controller.repo(state).get(ref) for ref in state["stages"]["design"]["approved"])
             if r["kind"] == "scene_task"}
    selected = set(specs)
    entries = [e for e in catalog.entries if f"{e.deck_id}/{e.scene_id}" in selected]
    for entry in entries:
        spec = specs[f"{entry.deck_id}/{entry.scene_id}"]
        if entry.source_path != spec["source_path"] or entry.class_name != spec["class_name"]:
            raise WorkflowError("source_stale", "Catalog target differs from the approved scene contract")
    profile = get_profile(effect.get("profile", "final"))
    adapter = controller.adapter(state)
    runner = getattr(adapter, "render_runner", subprocess.run)
    with scope(controller, state, kind=effect["operation"], manifest=manifest, effect_id=effect["effect_id"]) as capture:
        if effect["operation"] == "render":
            from manim_studio.catalog import entry_target
            entry = next((e for e in entries if entry_target(e) == effect.get("target")), None)
            if entry is None:
                raise WorkflowError("invalid_scope", "Select a target in this edition")
            result = render_scene(state["project_root"], entry, profile, runner=runner)
        else:
            deck = effect.get("deck")
            deck_entries = [e for e in entries if e.deck_id == deck]
            if not deck_entries or any(e.deck_id == deck and e not in deck_entries for e in catalog.entries):
                raise WorkflowError("invalid_scope", "Selected edition must contain the entire delivery deck")
            if effect["operation"] == "export":
                result = export_deck(state["project_root"], deck, deck_entries, profile,
                                     format=effect.get("format", "pptx"), runner=runner)
            else:
                result = build_deck(state["project_root"], deck, deck_entries, profile, runner=runner)
    if controller.delivery_manifest(state["workflow_id"], effect["effect_id"]) != manifest:
        raise WorkflowError("stale_edition", "Delivery sources changed during generation")
    result_dict = asdict(result)
    result_dict["build_dir"] = str(result_dict["build_dir"])
    artifacts = {}
    build_root = Path(result.build_dir).resolve()
    for path in build_root.rglob("*"):
        if path.is_file() and path.suffix in {".mp4", ".png", ".pptx", ".html"}:
            if not path.resolve().is_relative_to(build_root):
                raise WorkflowError("source_forbidden", "Delivery artifact escapes its build")
            with path.open("rb") as stream:
                artifacts[path.relative_to(build_root).as_posix()] = hashlib.file_digest(stream, "sha256").hexdigest()
    delivered = {**manifest, "effect_id": effect["effect_id"], "build_id": result.build_id, "status": result.status, "output_hashes": artifacts}
    write_json(build_root / "workflow-delivery.json", delivered)
    result_value = {"manifest": delivered, "build": result_dict, "archive_errors": capture.get("archive_errors", [])}
    write_json(receipt_path(controller, state, effect), {"schema_version": 1, "result": result_value,
                                                        "checksum": digest(result_value)})
    return result_value


def receipt_path(controller, state, effect):
    from manim_studio.agents.store import safe_id
    return controller.store.directory(state["workflow_id"]) / "delivery-receipts" / (safe_id(effect["effect_id"]) + ".json")


def recover(controller, state, effect):
    """Verify the one exact receipt; never scan for builds or invoke services."""
    path = receipt_path(controller, state, effect)
    if not path.is_file():
        raise WorkflowError("effect_uncertain", "Delivery has no durable receipt; inspect before abandoning")
    receipt = read_json(path)
    result = receipt.get("result", {})
    if receipt.get("schema_version") != 1 or receipt.get("checksum") != digest(result):
        raise WorkflowError("effect_uncertain", "Delivery receipt is corrupt")
    manifest = result["manifest"]
    current = controller.delivery_manifest(state["workflow_id"], effect["effect_id"])
    if (manifest.get("effect_id") != effect["effect_id"] or manifest.get("edition_id") != effect["edition_id"]
            or any(manifest.get(k) != v for k, v in current.items() if k != "generation")):
        raise WorkflowError("stale_edition", "Delivery receipt no longer matches the selected sources")
    root = Path(result["build"]["build_dir"]).resolve()
    if not root.is_relative_to(Path(state["project_root"]).resolve()) or read_json(root / "workflow-delivery.json") != manifest:
        raise WorkflowError("effect_uncertain", "Delivery build identity is invalid")
    if result["build"]["build_id"] != manifest["build_id"] or result["build"]["status"] != manifest["status"]:
        raise WorkflowError("effect_uncertain", "Delivery build status disagrees with its receipt")
    for relative, sha in manifest["output_hashes"].items():
        output = (root / relative).resolve()
        if not output.is_relative_to(root) or not output.is_file():
            raise WorkflowError("effect_uncertain", "Delivery output is missing")
        with output.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
                raise WorkflowError("effect_uncertain", "Delivery output changed")
    return result
