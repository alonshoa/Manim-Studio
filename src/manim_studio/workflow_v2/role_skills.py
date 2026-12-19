"""Pinned project-local skill snapshots. No dependency on the developer's home."""
from __future__ import annotations

import hashlib
from pathlib import Path

from manim_studio.agents.store import digest
from .contracts import BRIEF, WorkflowError, output_schema

ROOT = Path(__file__).with_name("resources")
BRIEF_SECTIONS = tuple(BRIEF["properties"])
ROLE_INSTRUCTIONS = {
    "director": "Establish audience, message, objectives, scope and outline. Visual details are provisional. "
                "Return the seven-section planning brief mapped to the intent schema. Do not write code.",
    "designer": "Develop the approved intent into the seven-section visual brief, beat scripts, shared style "
                "and scene tasks. Use only registered targets from project context. Preserve objective IDs. "
                "Specify continuity. Do not write code or patches.",
    "creator": "Implement only this approved scene task. Return the complete proposed Python source, "
               "with the exact supplied source path and base SHA256. Preserve identifiers and beat conventions. "
               "No direct writes. Python services will validate, render and apply after user approval. "
               "If the approved design or intent must change, return needs_revision with null proposal "
               "and blocking context_requests explaining the target stage and reason. Never change upstream contracts in code.",
}


def binding(role, mode, *, contract_set="legacy-v1", phase=None,
            project_kind=None, didactic_scope=None):
    if contract_set == "specialization-v1":
        from .specialization_skills import binding as specialized
        return specialized(role, mode, phase=phase, project_kind=project_kind,
                           didactic_scope=didactic_scope, root=ROOT)
    if contract_set != "legacy-v1" or phase is not None or project_kind is not None or didactic_scope is not None:
        raise WorkflowError("invalid_role_policy", "Unknown or mixed legacy skill profile")
    if role not in ROLE_INSTRUCTIONS or mode not in {"guided", "flexible"}:
        raise WorkflowError("invalid_role_policy", "Explicit role and mode required")
    name = "manim-studio-creator" if role == "creator" else "scene-planner"
    refs = ([f"references/{mode}.md"] if role == "creator" else
            ["references/director-interview.md", "references/scene-brief-template.md",
             "references/manim-studio-handoff.md"])
    documents = []
    for file in ["SKILL.md", *refs]:
        path = ROOT / name / file
        if not path.is_file():
            raise WorkflowError("skill_missing", f"Missing pinned skill resource {name}/{file}")
        raw = path.read_bytes()
        documents.append({"path": f"{name}/{file}", "sha256": hashlib.sha256(raw).hexdigest(),
                          "text": raw.decode("utf-8")})
    manifest = {"role": role, "skill": name, "adapter_version": 2, "mode": mode,
                "source": "project-snapshot:2026-12-13", "output_schema_hash": digest(output_schema(role)),
                "documents": [{k: d[k] for k in ("path", "sha256")} for d in documents]}
    return {"manifest": manifest, "fingerprint": digest(manifest), "documents": documents,
            "instructions": ROLE_INSTRUCTIONS[role] + " Return only JSON matching the output schema. "
            "Keep all seven brief sections and all beat columns. Use needs_context for missing information. "
            "The controller owns user questions, approvals, mode and research lifecycle. Its supplied answers "
            "and approval references apply to this task; do not ask again in each thread. "
            "Inspection/render/apply tools are unavailable to you; use supplied context and report unchecked "
            "criteria honestly. Text asset descriptions do not imply visual inspection. "
            "effective_mode is the current explicit operator selection; project.mode records initialization."}
