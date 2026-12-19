"""Specialization payloads. Legacy schemas remain unchanged in contracts.py."""
from .contracts import (TEXT, ID, REF, STYLE, SCENE, PROJECT, CHECK,
                        QUESTION, WorkflowError, arr, obj, unique)

CONTRACT_SET = "specialization-v1"
PHASES = {("director", "intent"): ("intent", 2),
          ("designer", "didactic"): ("didactic_plan", 1),
          ("designer", "visual"): ("design", 2),
          ("creator", "production"): ("production_candidate", 1)}
SCOPE = obj({"includes": arr(TEXT), "excludes": arr(TEXT)})
OBJECTIVE = obj({"id": ID, "description": TEXT, "success_evidence": TEXT})
DECISION = obj({"id": ID, "dimension": TEXT, "value": TEXT,
                "source": {"enum": ["user_stated", "assistant_inferred", "assistant_proposed"]},
                "status": {"enum": ["established", "tentative", "accepted", "rejected", "delegated", "deferred", "superseded"]},
                "strength": {"enum": ["hard", "preference", "open", "unknown"]},
                "evidence": arr(TEXT), "supersedes": arr(ID)})
INTENT = obj({"audience": TEXT, "prior_knowledge": TEXT, "use_context": TEXT,
              "problem": TEXT, "motivation": TEXT, "message": TEXT,
              "objectives": arr(OBJECTIVE), "scope": SCOPE, "audience_journey": arr(TEXT),
              "decisions": arr(DECISION),
              "alternatives": arr(obj({"id": ID, "description": TEXT, "tradeoff": TEXT,
                                         "status": {"enum": ["proposed", "accepted", "rejected", "deferred"]}})),
              "critical_review": arr(TEXT), "constraints": arr(TEXT),
              "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
PROJECT_V2 = obj({**PROJECT["properties"], "project_kind": {"enum": ["educational", "creative"]},
                  "didactic_scope": {"enum": ["lesson", "demo", "not_applicable"]},
                  "registration_policy": obj({"deck_id": ID, "source_directory": TEXT,
                                               "allow_new_scenes": {"type": "boolean"}})})
GATES = ("purpose", "causal_links", "student_route", "conditions_transfer", "classroom_feasibility")
GATE_CHECK = obj({"passed": {"type": "boolean"}, "evidence": arr(TEXT), "broken_link": {"type": ["string", "null"]}})
STAGE = obj({"id": ID, "objective_ids": arr(ID), "incoming": TEXT, "student_move": TEXT,
             "understanding_evidence": TEXT, "reveal": TEXT, "misconception": TEXT,
             "teacher_response": TEXT, "exit_finding": TEXT,
             "next_stage_id": {"anyOf": [ID, {"type": "null"}]},
             "medium": {"enum": ["teacher", "student", "board", "animation"]}})
DIDACTIC = obj({"starting_point": TEXT, "purpose": TEXT, "student_route": arr(TEXT),
                "stages": arr(STAGE),
                "transfer": arr(obj({"objective_ids": arr(ID), "prompt": TEXT, "changed_case": TEXT,
                                     "success_evidence": TEXT, "near_miss": TEXT})),
                "sources": arr(obj({"reference": TEXT, "contribution": TEXT})),
                "gate": obj({"status": {"enum": ["READY", "NOT_READY"]},
                             "checks": obj({name: GATE_CHECK for name in GATES})}),
                "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
LOGICAL_SCENE = obj({k: v for k, v in SCENE["properties"].items()
                     if k not in {"target", "class_name", "source_path"}} |
                    {"didactic_stage_ids": arr(ID),
                     "registration_hint": obj({"existing_target": {"type": ["string", "null"]},
                                                "base_scene_type": TEXT,
                                                "renderer": {"enum": ["manim", "manim-slides"]}})})
DESIGN = obj({"narrative": TEXT, "style": STYLE, "scenes": arr(LOGICAL_SCENE),
              "didactic_ref": {"anyOf": [REF, {"type": "null"}]},
              "didactic_exemption": {"type": ["string", "null"]},
              "objectives_coverage": arr(obj({"objective_id": ID, "scene_ids": arr(ID), "assessment": TEXT})),
              "walkthrough": arr(obj({"scene_id": ID, "beat_id": ID, "sees": TEXT,
                                      "does": TEXT, "teacher_explains": TEXT, "learns": TEXT, "next_reason": TEXT})),
              "acceptance_checks": arr(CHECK), "unresolved_questions": arr(QUESTION)})
RESOLVED_SCENE = obj({**SCENE["properties"], "logical_scene_id": ID,
                      "design_ref": REF, "registration_effect_id": ID,
                      "base_checksum": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                      "didactic_stage_ids": arr(ID)})
SCHEMAS = {("project", 2): PROJECT_V2, ("intent", 2): INTENT,
           ("didactic_plan", 1): DIDACTIC, ("design", 2): DESIGN,
           ("scene_task", 2): RESOLVED_SCENE}


def schema(kind, version):
    if type(version) is not int or (kind, version) not in SCHEMAS:
        raise WorkflowError("unsupported_version", f"Unsupported payload: {kind}/{version}")
    return SCHEMAS[kind, version]


def role_contract(role, phase):
    try:
        return PHASES[role, phase]
    except KeyError:
        raise WorkflowError("invalid_role_policy", f"Unknown specialization role/phase: {role}/{phase}") from None


def nonempty(value, label):
    if not value:
        raise WorkflowError("invalid_contract", f"{label} must not be empty")


def semantic(kind, payload, version):
    for key in ("acceptance_checks", "unresolved_questions"):
        if key in payload:
            unique([x["id"] for x in payload[key]], key)
    if kind == "project":
        if (payload["project_kind"] == "creative") != (payload["didactic_scope"] == "not_applicable"):
            raise WorkflowError("invalid_contract", "Project kind and didactic scope are inconsistent")
    if kind == "intent":
        nonempty(payload["objectives"], "Objectives")
        nonempty(payload["audience_journey"], "Audience journey")
        for key in ("objectives", "decisions", "alternatives"):
            unique([x["id"] for x in payload[key]], key)
        decisions = {d["id"] for d in payload["decisions"]}
        for d in payload["decisions"]:
            if d["id"] in d["supersedes"] or not set(d["supersedes"]) <= decisions:
                raise WorkflowError("invalid_contract", "Decision supersedes must reference other decisions")
            if d["status"] in {"established", "accepted", "delegated"} and not d["evidence"]:
                raise WorkflowError("invalid_contract", "Settled decisions require evidence")
            if d["status"] == "established" and d["source"] != "user_stated":
                raise WorkflowError("invalid_contract", "Only explicit user statements can be established decisions")
        edges = {d["id"]: set(d["supersedes"]) for d in payload["decisions"]}
        def visit(key, visiting, done):
            if key in visiting:
                raise WorkflowError("invalid_contract", "Decision supersedes contains a cycle")
            if key not in done:
                for prior in edges[key]:
                    visit(prior, visiting | {key}, done)
                done.add(key)
        done = set()
        for key in edges:
            visit(key, set(), done)
    if kind == "didactic_plan":
        nonempty(payload["stages"], "Didactic stages")
        unique([s["id"] for s in payload["stages"]], "didactic stage IDs")
        for i, stage in enumerate(payload["stages"]):
            expected = payload["stages"][i+1]["id"] if i+1 < len(payload["stages"]) else None
            if stage["next_stage_id"] != expected:
                raise WorkflowError("invalid_contract", "Didactic chain must link to the next stage")
            nonempty(stage["objective_ids"], "Stage objectives")
        checks = payload["gate"]["checks"].values()
        if payload["gate"]["status"] == "READY":
            if not all(c["passed"] and c["evidence"] and c["broken_link"] is None for c in checks):
                raise WorkflowError("invalid_contract", "READY requires evidence for all five gates and no broken links")
            nonempty(payload["student_route"], "Student route")
            objectives = {o for s in payload["stages"] for o in s["objective_ids"]}
            assessed = {o for t in payload["transfer"] for o in t["objective_ids"]}
            if not objectives <= assessed:
                raise WorkflowError("invalid_contract", "Transfer must assess all didactic objectives; missing: " + ", ".join(sorted(objectives - assessed)))
        elif not any(not c["passed"] and c["broken_link"] for c in checks):
            raise WorkflowError("invalid_contract", "NOT_READY requires a failed check with an exact broken link")
    if kind in {"design", "scene_task"}:
        scenes = payload["scenes"] if kind == "design" else [payload]
        nonempty(scenes, "Scenes")
        unique([s["scene_id"] for s in scenes], "scene IDs")
        seen = set()
        for s in scenes:
            for key in ("beats", "objective_ids", "acceptance_checks"):
                nonempty(s[key], key)
            unique([b["beat_id"] for b in s["beats"]], "beat IDs")
            for key in ("objective_ids", "didactic_stage_ids"):
                unique(s[key], key)
            for key in ("acceptance_checks", "unresolved_questions"):
                unique([c["id"] for c in s[key]], key)
            if kind == "design" and not set(s["continuity"]["depends_on_scenes"]) <= seen:
                raise WorkflowError("invalid_contract", "Continuity must refer to earlier scenes")
            seen.add(s["scene_id"])
        if kind == "design":
            if (payload["didactic_ref"] is None) == (payload["didactic_exemption"] is None):
                raise WorkflowError("invalid_contract", "Supply exactly one didactic ref or exemption")
            if payload["didactic_exemption"] == "":
                raise WorkflowError("invalid_contract", "Didactic exemption needs a reason")
            covered = set()
            for item in payload["walkthrough"]:
                scene = next((s for s in scenes if s["scene_id"] == item["scene_id"]), None)
                if not scene or item["beat_id"] not in {b["beat_id"] for b in scene["beats"]}:
                    raise WorkflowError("invalid_contract", "Walkthrough references an unknown scene/beat")
                covered.add(item["scene_id"])
            if covered != seen:
                raise WorkflowError("invalid_contract", "Walkthrough must cover every scene")
            unique([c["objective_id"] for c in payload["objectives_coverage"]], "coverage objectives")
            for coverage in payload["objectives_coverage"]:
                nonempty(coverage["scene_ids"], "Coverage scenes")
                if not set(coverage["scene_ids"]) <= seen:
                    raise WorkflowError("invalid_contract", "Coverage references an unknown scene")
                if any(coverage["objective_id"] not in s["objective_ids"] for s in scenes
                       if s["scene_id"] in coverage["scene_ids"]):
                    raise WorkflowError("invalid_contract", "Coverage objective is absent from the referenced scene")
            if {o for s in scenes for o in s["objective_ids"]} != {c["objective_id"] for c in payload["objectives_coverage"]}:
                raise WorkflowError("invalid_contract", "Coverage must assess every scene objective")
        elif payload["logical_scene_id"] != payload["scene_id"]:
            raise WorkflowError("invalid_contract", "Resolved scene must preserve logical identity")
