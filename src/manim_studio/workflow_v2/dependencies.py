"""Deterministic consumption graph and conservative scene impact analysis."""
from __future__ import annotations

from copy import deepcopy
from manim_studio.agents.store import digest
from .contracts import WorkflowError, DEPENDENCY_NODE, DEPENDENCY_EDGE, CONSUMED_SELECTOR, validate


def graph(design):
    scenes = {s["scene_id"]: deepcopy(s) for s in design["scenes"]}
    edges = {key: set(value["continuity"]["depends_on_scenes"]) for key, value in scenes.items()}
    for key, scene in scenes.items():
        for other, peer in scenes.items():
            shared_code = {p for p in scene["code_references"] if p.endswith(".py")} & set(peer["code_references"])
            shared_assets = {a["path"] for a in scene["assets"]} & {a["path"] for a in peer["assets"]}
            if key != other and ((scene.get("source_path") and scene.get("source_path") == peer.get("source_path")) or shared_code or shared_assets):
                edges[key].add(other)
    nodes, typed_edges = {}, []
    def node(identity, kind, value, confidence="declared"):
        nodes[identity] = {"node_id": identity, "kind": kind, "fingerprint": digest(value), "confidence": confidence}
    node("shared:style", "style", design["style"], "verified")
    node("shared:narrative", "narrative", design["brief"] if "brief" in design else design["narrative"], "verified")
    for sid, scene in scenes.items():
        node("scene:" + sid, "scene", scene, "verified")
        for objective in scene["objective_ids"]:
            node("objective:" + objective, "objective", objective)
            typed_edges.append({"consumer": "scene:" + sid, "dependency": "objective:" + objective, "kind": "objective", "confidence": "declared"})
        for asset in scene["assets"]:
            aid = "asset:" + digest([asset["id"], asset["path"]])
            node(aid, "asset", asset, "verified")
            typed_edges.append({"consumer": "scene:" + sid, "dependency": aid, "kind": "asset", "confidence": "verified"})
        for path in set(([scene["source_path"]] if "source_path" in scene else []) + scene["code_references"]):
            nid = "source:" + digest(path)
            node(nid, "source", path, "unknown")
            typed_edges.append({"consumer": "scene:" + sid, "dependency": nid, "kind": "source", "confidence": "unknown"})
        for dependency in ["shared:style", "shared:narrative", *["scene:" + d for d in edges[sid]]]:
            typed_edges.append({"consumer": "scene:" + sid, "dependency": dependency, "kind": "consumption", "confidence": "verified"})
    for value in nodes.values():
        validate(DEPENDENCY_NODE, value)
    for value in typed_edges:
        validate(DEPENDENCY_EDGE, value)
    return {"schema_version": 2, "nodes": list(nodes.values()), "edges": typed_edges,
            "scenes": scenes, "consumers": {k: sorted(v) for k, v in edges.items()},
            "shared_hash": digest({k: v for k, v in design.items() if k != "scenes"})}


def closure(design, seeds):
    data = graph(design)
    affected = set(seeds)
    if not affected <= data["scenes"].keys():
        raise WorkflowError("invalid_scope", "Unknown scene in revision scope")
    while True:
        expanded = affected | {k for k, deps in data["consumers"].items() if set(deps) & affected}
        if expanded == affected:
            return sorted(affected)
        affected = expanded


def compare(before, after):
    old, new = graph(before), graph(after)
    changed = {k for k in old["scenes"].keys() | new["scenes"].keys()
               if old["scenes"].get(k) != new["scenes"].get(k)}
    shared = (old["shared_hash"] != new["shared_hash"] or
              list(old["scenes"]) != list(new["scenes"]))
    affected = set(old["scenes"]) | set(new["scenes"]) if shared else set(changed)
    for design in (before, after):
        affected.update(closure(design, affected & {s["scene_id"] for s in design["scenes"]}))
    return {"changed": sorted(changed), "affected": sorted(affected), "shared_changed": shared,
            "unaffected": sorted(new["scenes"].keys() - affected),
            "before_hash": digest(before), "after_hash": digest(after)}


def design_payload(state, repo):
    refs = state["stages"]["design"]["approved"]
    return next((repo.get(r)["payload"] for r in refs if repo.get(r)["kind"] == "design"), None)


def impact_design(state, repo):
    design = design_payload(state, repo)
    if design and state.get("registrations"):
        design = deepcopy(design)
        design_ref = next(r for r in state["stages"]["design"]["approved"] if repo.get(r)["kind"] == "design")
        registration = state["registrations"].get(digest(design_ref))
        if registration:
            paths = {r["logical_scene_id"]: r["source_path"] for r in registration["registrations"]}
            for scene in design["scenes"]:
                scene["source_path"] = paths[scene["scene_id"]]
    return design


def assembly(state, repo):
    design = impact_design(state, repo)
    return {"schema_version": 2, "refs": deepcopy(state["stages"]["design"]["approved"]),
            "graph": graph(design) if design else None}


def reference_proof(references):
    return {"runtime": digest(references["runtime"]),
            "project": [{**{k: r[k] for k in ("id", "path", "selector", "version", "sha256", "policy")},
                         "fingerprint": digest(r)} for r in references["project"]]}


def consumption(artifacts, sources, references=None):
    """Selectors describe only the data actually injected, never declarations
    supplied by a model. Selector names are versioned, fixed schema projections.
    """
    result = []
    for item in artifacts:
        kind, payload = item["kind"], item["payload"]
        selector = ("objectives-and-message" if kind == "intent" and set(payload) == {"objectives", "message"}
                    else "scene-order" if kind == "design" and set(payload) == {"scene_order"}
                    else "creator-project" if kind == "project" and set(payload) == {"language", "format", "constraints"}
                    else "creator-intent" if kind == "intent" and set(payload) == {"objectives", "message", "constraints"}
                    else "creator-design" if kind == "design" and set(payload) == {"selected_scene_ids"}
                    else "continuity" if kind == "continuity" else "whole")
        result.append({"ref": deepcopy(item["ref"]), "kind": kind, "selector": selector,
                       "fingerprint": digest(payload), "confidence": "verified"})
    for item in result:
        validate(CONSUMED_SELECTOR, item)
    manifest = {
        "schema_version": 2 if any(r["selector"].startswith("creator-") for r in result) else 1,
        "artifacts": result,
        "sources": [{"path": s["path"], "sha256": s["sha256"]} for s in sources],
        "visibility": "injected-only", "filesystem_isolation": False,
    }

    if references is not None:
        manifest.update(schema_version=3, references=reference_proof(references))
    return manifest


def project_payload(role, kind, payload, scoped_scenes=None):
    if role == "creator" and scoped_scenes is not None:
        if kind == "project":
            return {k: payload[k] for k in ("language", "format", "constraints")}
        if kind == "intent":
            objectives = {o for s in scoped_scenes for o in s["objective_ids"]}
            return {"objectives": [o for o in payload["objectives"] if o["id"] in objectives],
                    "message": payload["message"], "constraints": payload["constraints"]}
        if kind == "design":
            return {"selected_scene_ids": [s["scene_id"] for s in scoped_scenes]}
    if role == "creator" and kind == "intent":
        return {"objectives": payload["objectives"], "message": payload["message"]}
    if role == "creator" and kind == "design":
        return {"scene_order": [s["scene_id"] for s in payload["scenes"]]}
    return payload


def reuse_consumption(repo, task, deps, effects, references=None):
    """Compare actual injected upstream projections. Legacy/import-only tasks
    have no historical packet; their reuse remains explicitly conservative.
    Canonical output source hashes are checked separately by edition guards.
    """
    previous = next((effects[a["effect_id"]].get("consumption") for a in reversed(task["attempts"])
                     if effects[a["effect_id"]].get("consumption")), None)
    if not previous:
        return {"confidence": "declared", "reason": "legacy_or_import_without_packet"}
    artifacts = []
    scoped = [repo.get(r)["payload"] for r in deps if repo.get(r)["kind"] == "scene_task"] if task.get("phase") == "production" else None
    for ref in deps:
        artifact = repo.get(ref)
        artifacts.append({"ref": ref, "kind": artifact["kind"],
                          "payload": project_payload("creator", artifact["kind"], artifact["payload"], scoped)})
        if artifact["kind"] == "scene_task":
            for dependency in artifact["dependencies"]:
                prior = repo.get(dependency)
                if prior["kind"] == "scene_task":
                    artifacts.append({"ref": dependency, "kind": "continuity", "payload": {
                        "scene_id": prior["payload"]["scene_id"], "continuity": prior["payload"]["continuity"]}})
    current = consumption(artifacts, [], references)
    if previous.get("references") != current.get("references"):
        return {"confidence": "unknown", "reason": "creator_references_changed"}
    def fingerprint(manifest):
        selectors = sorted((a["kind"], a["selector"], a["fingerprint"]) for a in manifest["artifacts"])
        return digest([selectors, manifest.get("references")])

    before, after = fingerprint(previous), fingerprint(current)
    return {"confidence": "verified" if before == after else "unknown",
            "before_fingerprint": before, "after_fingerprint": after}


def validate_consumption(manifest, artifacts, sources, references=None):
    if manifest != consumption(artifacts, sources, references):
        raise WorkflowError("consumption_mismatch", "Consumption selectors do not match the injected packet")
    return manifest
