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
CONFIDENCE = {"enum": ["declared", "verified", "unknown"]}
DEPENDENCY_NODE = obj({"node_id": TEXT, "kind": {"enum": ["scene", "objective", "style", "narrative", "asset", "source"]},
                       "fingerprint": HASH, "confidence": CONFIDENCE})
DEPENDENCY_EDGE = obj({"consumer": TEXT, "dependency": TEXT,
                       "kind": {"enum": ["objective", "asset", "source", "consumption"]}, "confidence": CONFIDENCE})
CONSUMED_SELECTOR = obj({"ref": REF, "kind": TEXT,
                        "selector": {"enum": ["whole", "objectives-and-message", "scene-order", "continuity", "creator-project", "creator-intent", "creator-design"]},
                        "fingerprint": HASH, "confidence": {"const": "verified"}})
# Entity payloads retain extension fields for additive migration, while identity,
# lifecycle, exact hashes and collections have explicit contracts.
CASE_SCHEMA = {"type": "object", "required": ["case_id", "state", "feedback", "plans", "task_ids", "route", "outcome", "base_edition"],
    "properties": {"case_id": ID, "state": {"enum": ["ROUTE_REQUIRED", "IMPACT_REVIEW", "APPROVED_TO_REVISE", "WORKING", "RESULT_REVIEW", "RESOLVED", "CANCELLED", "SUPERSEDED"]},
                   "feedback": {"type": "array"}, "plans": {"type": "array"}, "task_ids": arr(ID),
                   "route": {"type": ["object", "null"]}, "outcome": {"type": ["string", "null"]},
                   "base_edition": {"type": ["string", "null"]}}}
PLAN_SCHEMA = {"type": "object", "required": ["revision", "plan_hash", "generation", "approved", "affected", "unaffected", "unknown", "source_bases", "stage"],
    "properties": {"revision": {"type": "integer", "minimum": 1}, "plan_hash": HASH, "generation": {"type": "integer", "minimum": 0},
                   "approved": {"type": "boolean"}, "affected": arr(ID), "unaffected": arr(ID), "unknown": {"type": "array"},
                   "source_bases": {"type": "object", "additionalProperties": HASH}, "stage": {"enum": ["intent", "design", "production"]}}}
EDITION_SCHEMA = {"type": "object", "required": ["edition_id", "parent", "created_at", "content_hash", "selection", "sources", "assembly"],
    "properties": {"edition_id": ID, "parent": {"type": ["string", "null"]}, "created_at": TEXT, "content_hash": HASH,
                   "selection": {"type": "object"}, "sources": {"type": "object"}, "assembly": {"type": "object"},
                   "assets": {"type": "object", "additionalProperties": HASH}}}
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


def payload_schema(kind: str, version=1):
    if type(version) is not int:
        raise WorkflowError("unsupported_version", f"Invalid payload version: {version!r}")
    if version != 1 or kind == "didactic_plan":
        from .specialization_contracts import schema
        return deepcopy(schema(kind, version))
    if kind not in PAYLOADS:
        raise WorkflowError("unsupported_version", f"Unknown artifact kind: {kind}")
    return deepcopy(PAYLOADS[kind])


def envelope_schema(kind, version=1):
    return obj({"schema_version": {"const": 1}, "kind": {"const": kind},
                "payload_version": {"const": version}, "project_id": ID, "workflow_id": ID,
                "artifact_id": ID, "revision": {"type": "integer", "minimum": 1},
                "payload": payload_schema(kind, version), "dependencies": arr(REF),
                "provenance": PROVENANCE, "payload_hash": HASH})


def role_contract(role, contract_set="legacy-v1", phase=None):
    if contract_set == "legacy-v1" and phase is None and role in ROLE_KIND:
        return ROLE_KIND[role], 1
    if contract_set == "specialization-v1":
        from .specialization_contracts import role_contract as resolve
        return resolve(role, phase)
    raise WorkflowError("invalid_role_policy", f"Unsupported contract profile: {contract_set}/{role}/{phase}")


def output_schema(role: str, *, contract_set="legacy-v1", phase=None):
    if role not in ROLE_KIND:
        raise WorkflowError("invalid_role", role)
    kind, version = role_contract(role, contract_set, phase)
    # All properties required, nullable proposal: compatible with strict provider schemas.
    return obj({"outcome": {"enum": ["proposal", "needs_context", "needs_revision"]},
                "proposal": {"anyOf": [payload_schema(kind, version), {"type": "null"}]},
                "context_requests": arr(CONTEXT_REQUEST)})


def validate_output(role, result, *, contract_set="legacy-v1", phase=None):
    validate(output_schema(role, contract_set=contract_set, phase=phase), result)
    if result["outcome"] == "proposal":
        if result["proposal"] is None or result["context_requests"]:
            raise WorkflowError("invalid_contract", "Proposal must contain content and no context requests")
        kind, version = role_contract(role, contract_set, phase)
        semantic(kind, result["proposal"], version)
    elif result["proposal"] is not None or not result["context_requests"]:
        raise WorkflowError("invalid_contract", f"{result['outcome']} must contain requests only")
    return result


def unique(values, label):
    if len(values) != len(set(values)):
        raise WorkflowError("invalid_contract", f"Duplicate {label}")


def semantic(kind, payload, version=1):
    validate(payload_schema(kind, version), payload)
    if version != 1 or kind == "didactic_plan":
        from .specialization_contracts import semantic as specialized
        specialized(kind, payload, version)
        return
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
