"""Opt-in project references. Only controller-approved source snapshots are reusable."""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path
import re
from uuid import UUID

from manim_studio.agents.contracts import RunnerError
from manim_studio.agents.store import RunStore, digest, now, read_json, write_json
from .contracts import WorkflowError
from .context import source_snapshot
from .registration import project_path


def _policy(state):
    root = Path(state["project_root"]).resolve()
    path = root / ".manim-studio" / "creator-references.json"
    if not path.exists():
        return {}
    try:
        if path.resolve() != path or path.stat().st_size > 65536:
            raise ValueError
        policy = read_json(path)
        instance = str(UUID(policy["instance"]))
        rules = policy["rules"]
        if not isinstance(rules, dict) or len(rules) > 64:
            raise ValueError
        result = {}
        for key, rule in rules.items():
            if (not isinstance(rule, dict) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,80}", key)
                    or set(rule) - {"scope"} != {"path", "selector", "targets", "version"}
                    or rule.get("scope", "project") not in ("workflow", "project")
                    or not isinstance(rule["targets"], list) or not rule["targets"]
                    or not all(isinstance(t, str) and t for t in rule["targets"])
                    or not all(isinstance(rule[k], str) and rule[k] for k in ("path", "selector", "version"))):
                raise ValueError
            result[key] = {**rule, "id": key, "instance": instance, "root": str(root),
                           "role": "creator", "project_id": state["project_id"],
                           "workflow": state["workflow_id"] if rule.get("scope") == "workflow" else None,
                           "policy": digest([state["policy_version"], state["policy"], policy])}
        return result
    except (AttributeError, KeyError, OSError, ValueError, TypeError) as exc:
        raise WorkflowError("invalid_contract", "Invalid creator-references.json") from exc


def _snapshot(rule):
    root, path = Path(rule["root"]), Path(rule["path"])
    if (not path.parts or path.parts[0] != "shared" or len(path.parts) < 2
            or any(p.startswith(".") for p in path.parts)
            or "\\" in rule["path"] or ":" in rule["path"] or project_path(root, path) != root / path):
        raise WorkflowError("source_forbidden", "Use a dedicated file under shared/")
    if rule["selector"] == "asset":
        # Keep only the descriptor in the packet, never the asset bytes.
        if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".svg", ".mp4", ".wav"}:
            raise WorkflowError("source_forbidden", "Unsupported shared asset")
        with (root / path).open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        snap = {"path": path.as_posix(), "sha256": checksum, "text": "Asset metadata only"}
    else:
        snap = source_snapshot(root, rule["path"])
    text = snap["text"]
    if path.suffix == ".py":
        try:
            functions = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)
                         and n.name == rule["selector"]]
        except SyntaxError as exc:
            raise WorkflowError("source_stale", "Cannot parse helper") from exc
        if len(functions) != 1 or functions[0].decorator_list:
            raise WorkflowError("source_stale", "Select one undecorated top-level helper")
        text = ast.get_source_segment(text, functions[0])
    elif rule["selector"] != "asset" and (rule["selector"] != "document"
                                         or path.suffix not in {".md", ".txt", ".json"}):
        raise WorkflowError("source_forbidden", "Use a short dedicated reference document")
    if not text or len(text.encode()) > 4096:
        raise WorkflowError("context_budget_exceeded", "Select a smaller shared reference")
    return {**snap, "text": text, "id": rule["id"], "selector": rule["selector"],
            "version": rule["version"], "policy": rule["policy"], "scope_hash": digest(rule)}


def _index(store, rule):
    return store.root / "creator-references" / digest(rule)


def _committed(store, path):
    if not path.is_file():
        return None
    try:
        record = read_json(path)
        origin = store.directory(record["workflow_id"]) / "state.json"
        command = read_json(origin)["commands"][record["command_id"]]
        if digest(record) in command.get("published_refs", []):
            return record
    except (AttributeError, KeyError, TypeError, ValueError, FileNotFoundError, RunnerError):
        # Missing or corrupt approval evidence never authorizes a read.
        return None
    return None


def prepare(store, state, task, targets, shares, command_id):
    """Stage immutable metadata only. A record becomes visible at the state CAS."""
    if task["role"] != "creator" or not isinstance(shares, list) or not shares:
        raise WorkflowError("invalid_contract", "Only Creator requests may share references")
    rules = _policy(state)
    questions = {q["id"]: q for q in task["context_requests"]}
    prepared = {}
    for item in shares:
        if not isinstance(item, dict) or set(item) != {"id", "sha256"} or not isinstance(item["id"], str):
            raise WorkflowError("invalid_contract", "Expected request id and approved source sha256")
        question = questions.get(item["id"])
        rule = rules.get(question["scope"]) if question else None
        if (not rule or question["information_type"] != "shared_helper"
                or not targets or not targets <= set(rule["targets"])):
            raise WorkflowError("role_access_denied", "Request does not match an authorized capability")
        if rule["id"] in prepared:
            if prepared[rule["id"]]["sha256"] != item["sha256"]:
                raise WorkflowError("source_stale", rule["id"])
            continue
        snap = _snapshot(rule)
        if snap["sha256"] != item["sha256"]:
            raise WorkflowError("source_stale", rule["id"])
        prepared[rule["id"]] = {
            "rule": rule, "sha256": snap["sha256"], "excerpt_hash": digest(snap["text"]),
            "actor": "user", "at": now(), "command_id": command_id,
            "workflow_id": state["workflow_id"], "task_id": task["task_id"], "request_id": item["id"]}
    return list(prepared.values())


def publish(store, state, records, command_id):
    # Serialize writers across workflows. Readers ignore a pointer if the
    # originating command did not commit (including after a crash).
    with RunStore(store.root / "creator-references").lock():
        rules = _policy(state)
        hashes = []
        for record in records:
            rule = record["rule"]
            if rules.get(rule["id"]) != rule or _snapshot(rule)["sha256"] != record["sha256"]:
                raise WorkflowError("source_stale", rule["id"])
            path = _index(store, rule) / (record["sha256"] + ".json")
            if not _committed(store, path):
                write_json(path, record)
                hashes.append(digest(record))
        state["commands"][command_id]["published_refs"] = hashes
        store.save(state)


def resolve(store, state, targets):
    references = []
    for _, rule in sorted(_policy(state).items()):
        if not targets or not targets <= set(rule["targets"]):
            continue
        index = _index(store, rule)
        if not index.is_dir():
            continue
        try:
            snap = _snapshot(rule)
            record = _committed(store, index / (snap["sha256"] + ".json"))
        except (WorkflowError, OSError, ValueError):
            continue
        if (record and record["rule"] == rule and record["sha256"] == snap["sha256"]
                and record["excerpt_hash"] == digest(snap["text"])):
            references.append(snap)
    return references
