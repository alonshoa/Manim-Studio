"""Versioned local JSON contracts; schemas are also used as runner output schemas."""
from __future__ import annotations

from copy import deepcopy
from jsonschema import Draft202012Validator


class WorkflowError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def obj(properties, required=None):
    return {"type": "object", "properties": properties,
            "required": list(properties) if required is None else required,
            "additionalProperties": False}


def arr(items):
    return {"type": "array", "items": items}


TEXT = {"type": "string", "minLength": 1}
ID = {"type": "string", "pattern": "^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"}
HASH = {"type": "string", "pattern": "^[0-9a-f]{64}$"}
REF = obj({"artifact_id": ID, "revision": {"type": "integer", "minimum": 1}, "payload_hash": HASH})
QUESTION = obj({"id": ID, "question": TEXT, "blocking": {"type": "boolean"}})
CHECK = obj({"id": ID, "criterion": TEXT, "evidence": arr(TEXT),
             "status": {"enum": ["not_checked", "reported_pass", "reported_fail"]}})
ASSET = obj({"id": ID, "path": TEXT, "sha256": HASH, "description": TEXT})
BEAT = obj({"beat_id": ID, "purpose": TEXT, "screen_state": TEXT, "action": TEXT,
            "timing": TEXT, "voice_text": TEXT, "implementation_notes": TEXT, "acceptance_check": TEXT})
BRIEF = obj({"scene_intent": TEXT, "director_assumptions": arr(TEXT), "visual_language": TEXT,
             "beat_script": arr(BEAT), "narration_and_text": TEXT,
             "manim_studio_handoff": TEXT, "acceptance_criteria": arr(TEXT)})
STYLE = obj({"language": TEXT, "colors": arr(TEXT), "typography": TEXT, "rtl": {"type": "boolean"},
             "notation": TEXT, "layout": TEXT, "assets": arr(ASSET), "code_references": arr(TEXT)})
SCENE = obj({"scene_id": ID, "target": TEXT, "class_name": ID, "source_path": TEXT,
             "objective_ids": arr(ID), "beats": arr(BEAT), "assets": arr(ASSET),
             "code_references": arr(TEXT), "edit_scope": TEXT,
             "continuity": obj({"entry": TEXT, "exit": TEXT, "depends_on_scenes": arr(ID)}),
             "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
PROJECT = obj({"name": TEXT, "language": TEXT, "format": TEXT, "root": TEXT, "catalog_path": TEXT,
               "mode": {"enum": ["guided", "flexible"]}, "request": TEXT,
               "constraints": arr(TEXT), "targets": arr(TEXT)})
INTENT = obj({"audience": TEXT, "prior_knowledge": TEXT, "message": TEXT, "scope": TEXT,
              "objectives": arr(obj({"id": ID, "description": TEXT})), "outline": arr(TEXT),
              "constraints": arr(TEXT), "brief": BRIEF,
              "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
DESIGN = obj({"brief": BRIEF, "style": STYLE, "scenes": arr(SCENE),
              "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
CANDIDATE = obj({"scene_id": ID, "target": TEXT, "source_path": TEXT, "base_checksum": HASH,
                 "source_text": TEXT, "summary": TEXT, "acceptance_checks": arr(CHECK),
                 "unresolved_questions": arr(QUESTION)})
FEEDBACK = obj({"id": ID, "actor": {"enum": ["user"]}, "artifact": REF,
                "scope": TEXT, "observation": TEXT, "requested_change": TEXT,
                "severity": {"enum": ["blocking", "normal"]}, "acceptance_criterion": TEXT})
CONTEXT_REQUEST = obj({"id": ID, "reason": TEXT, "scope": TEXT,
                       "information_type": TEXT, "blocking": {"type": "boolean"}})
PAYLOADS = {"project": PROJECT, "intent": INTENT, "style": STYLE, "design": DESIGN,
            "scene_task": SCENE, "production_candidate": CANDIDATE}
ROLE_KIND = {"director": "intent", "designer": "design", "creator": "production_candidate"}
PROVENANCE = obj({"actor": {"enum": ["user", "agent"]}, "role": TEXT,
                  "task_id": TEXT, "run_id": {"type": ["string", "null"]},
                  "thread_id": {"type": ["string", "null"]}, "packet_hash": {"type": ["string", "null"]},
                  "schema_hash": HASH, "created_at": TEXT})


def validate(schema: dict, value, code="invalid_contract"):
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(list(e.path)))
    if errors:
        error = errors[0]
        raise WorkflowError(code, f"{'/'.join(map(str, error.path)) or '$'}: {error.message}")
    return value


def payload_schema(kind: str):
    if kind not in PAYLOADS:
        raise WorkflowError("unsupported_version", f"Unknown artifact kind: {kind}")
    return deepcopy(PAYLOADS[kind])


def envelope_schema(kind):
    return obj({"schema_version": {"const": 1}, "kind": {"const": kind},
                "payload_version": {"const": 1}, "project_id": ID, "workflow_id": ID,
                "artifact_id": ID, "revision": {"type": "integer", "minimum": 1},
                "payload": payload_schema(kind), "dependencies": arr(REF),
                "provenance": PROVENANCE, "payload_hash": HASH})


def output_schema(role: str):
    if role not in ROLE_KIND:
        raise WorkflowError("invalid_role", role)
    # All properties required, nullable proposal: compatible with strict provider schemas.
    return obj({"outcome": {"enum": ["proposal", "needs_context"]},
                "proposal": {"anyOf": [payload_schema(ROLE_KIND[role]), {"type": "null"}]},
                "context_requests": arr(CONTEXT_REQUEST)})


def validate_output(role, result):
    validate(output_schema(role), result)
    if result["outcome"] == "proposal":
        if result["proposal"] is None or result["context_requests"]:
            raise WorkflowError("invalid_contract", "Proposal must contain content and no context requests")
        semantic(ROLE_KIND[role], result["proposal"])
    elif result["proposal"] is not None or not result["context_requests"]:
        raise WorkflowError("invalid_contract", "needs_context must contain requests only")
    return result


def unique(values, label):
    if len(values) != len(set(values)):
        raise WorkflowError("invalid_contract", f"Duplicate {label}")


def semantic(kind, payload):
    validate(payload_schema(kind), payload)
    for key in ("acceptance_checks", "unresolved_questions"):
        if key in payload:
            unique([x["id"] for x in payload[key]], key)
    if kind == "intent":
        if not payload["objectives"] or not payload["outline"]:
            raise WorkflowError("invalid_contract", "Intent needs objectives and outline")
        unique([x["id"] for x in payload["objectives"]], "objective IDs")
    if kind == "design":
        scenes = payload["scenes"]
        if not scenes:
            raise WorkflowError("invalid_contract", "Design needs scenes")
        unique([x["scene_id"] for x in scenes], "scene IDs")
        unique([x["target"] for x in scenes], "scene targets")
        seen = set()
        for scene in scenes:
            semantic("scene_task", scene)
            if not set(scene["continuity"]["depends_on_scenes"]) <= seen:
                raise WorkflowError("invalid_contract", "Continuity must refer to earlier scenes")
            seen.add(scene["scene_id"])
    if kind == "scene_task":
        if not payload["beats"] or not payload["objective_ids"] or not payload["acceptance_checks"]:
            raise WorkflowError("invalid_contract", "Scene needs objectives, beats and checks")
        unique([x["beat_id"] for x in payload["beats"]], "beat IDs")


def has_blockers(payload):
    return any(q["blocking"] for q in payload.get("unresolved_questions", [])) or any(
        has_blockers(s) for s in payload.get("scenes", []))
