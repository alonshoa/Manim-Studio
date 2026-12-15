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
            if key != other and (scene["source_path"] == peer["source_path"] or shared_code or shared_assets):
                edges[key].add(other)
    nodes, typed_edges = {}, []
    def node(identity, kind, value, confidence="declared"):
        nodes[identity] = {"node_id": identity, "kind": kind, "fingerprint": digest(value), "confidence": confidence}
    node("shared:style", "style", design["style"], "verified")
    node("shared:narrative", "narrative", design["brief"], "verified")
    for sid, scene in scenes.items():
        node("scene:" + sid, "scene", scene, "verified")
        for objective in scene["objective_ids"]:
            node("objective:" + objective, "objective", objective)
            typed_edges.append({"consumer": "scene:" + sid, "dependency": "objective:" + objective, "kind": "objective", "confidence": "declared"})
        for asset in scene["assets"]:
            aid = "asset:" + digest([asset["id"], asset["path"]])
            node(aid, "asset", asset, "verified")
            typed_edges.append({"consumer": "scene:" + sid, "dependency": aid, "kind": "asset", "confidence": "verified"})
        for path in set([scene["source_path"], *scene["code_references"]]):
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


def assembly(state, repo):
    return {"schema_version": 2, "refs": deepcopy(state["stages"]["design"]["approved"]),
            "graph": graph(design_payload(state, repo)) if design_payload(state, repo) else None}


def consumption(artifacts, sources):
    """Selectors describe only the data actually injected, never declarations
    supplied by a model. Selector names are versioned, fixed schema projections.
    """
    result = []
    for item in artifacts:
        kind, payload = item["kind"], item["payload"]
        selector = ("objectives-and-message" if kind == "intent" and set(payload) == {"objectives", "message"}
                    else "scene-order" if kind == "design" and set(payload) == {"scene_order"}
                    else "continuity" if kind == "continuity" else "whole")
        result.append({"ref": deepcopy(item["ref"]), "kind": kind, "selector": selector,
                       "fingerprint": digest(payload), "confidence": "verified"})
    for item in result:
        validate(CONSUMED_SELECTOR, item)
    return {"schema_version": 1, "artifacts": result,
            "sources": [{"path": s["path"], "sha256": s["sha256"]} for s in sources],
            "visibility": "injected-only", "filesystem_isolation": False}


def project_payload(role, kind, payload):
    if role == "creator" and kind == "intent":
        return {"objectives": payload["objectives"], "message": payload["message"]}
    if role == "creator" and kind == "design":
        return {"scene_order": [s["scene_id"] for s in payload["scenes"]]}
    return payload


def reuse_consumption(repo, task, deps, effects):
    """Compare actual injected upstream projections. Legacy/import-only tasks
    have no historical packet; their reuse remains explicitly conservative.
    Canonical output source hashes are checked separately by edition guards.
    """
    previous = next((effects[a["effect_id"]].get("consumption") for a in reversed(task["attempts"])
                     if effects[a["effect_id"]].get("consumption")), None)
    if not previous:
        return {"confidence": "declared", "reason": "legacy_or_import_without_packet"}
    artifacts = []
    for ref in deps:
        artifact = repo.get(ref)
        artifacts.append({"ref": ref, "kind": artifact["kind"],
                          "payload": project_payload("creator", artifact["kind"], artifact["payload"])})
        if artifact["kind"] == "scene_task":
            for dependency in artifact["dependencies"]:
                prior = repo.get(dependency)
                if prior["kind"] == "scene_task":
                    artifacts.append({"ref": dependency, "kind": "continuity", "payload": {
                        "scene_id": prior["payload"]["scene_id"], "continuity": prior["payload"]["continuity"]}})
    current = consumption(artifacts, [])
    signature = lambda manifest: sorted((a["kind"], a["selector"], a["fingerprint"]) for a in manifest["artifacts"])
    return {"confidence": "verified" if signature(previous) == signature(current) else "unknown",
            "before_fingerprint": digest(signature(previous)), "after_fingerprint": digest(signature(current))}


def validate_consumption(manifest, artifacts, sources):
    if manifest != consumption(artifacts, sources):
        raise WorkflowError("consumption_mismatch", "Consumption selectors do not match the injected packet")
    return manifest
