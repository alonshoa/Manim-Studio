"""Deterministic packaged specialization profiles; never consult the user home."""
import hashlib
import json

from manim_studio.agents.store import digest
from .contracts import WorkflowError, output_schema, role_contract

PROFILES = {
    ("director", "intent"): [("specialization-director", ["intent-model", "interaction-policy", "directorial-brief"])],
    ("designer", "didactic"): [("specialization-didactics", ["didactic-brief"])],
    ("designer", "visual"): [("specialization-visual", ["visual-brief", "handoff"])],
    ("creator", "production"): [("specialization-creator", ["implementation"])],
}
INSTRUCTIONS = {
    ("director", "intent"): "Establish what, why, audience and high-level journey. Preserve sourced decisions. Return compact Intent, without beats, layout or code.",
    ("designer", "didactic"): "Develop the causal learning route and evaluate all five quality gates before visual storyboarding. Return only didactic_plan.",
    ("designer", "visual"): "Develop the approved intent and accepted didactic plan into logical scenes, beats, style and walkthrough. Do not require preregistered targets or write code.",
    ("creator", "production"): "Implement only the approved resolved scene. Preserve data, identifiers and continuity. Return Python source with the supplied base checksum; escalate upstream changes.",
}


def binding(role, mode, *, phase, project_kind, didactic_scope, root):
    role_contract(role, "specialization-v1", phase)
    if mode not in {"guided", "flexible"} or project_kind not in {"educational", "creative"}:
        raise WorkflowError("invalid_role_policy", "Specialization requires explicit mode and project_kind")
    if didactic_scope not in {"lesson", "demo", "not_applicable"} or (
            project_kind == "creative" and didactic_scope != "not_applicable") or (
            project_kind == "educational" and didactic_scope == "not_applicable"):
        raise WorkflowError("invalid_role_policy", "Inconsistent project kind and didactic scope")
    if phase == "didactic" and didactic_scope != "lesson":
        raise WorkflowError("invalid_role_policy", "Full didactic phase applies only to educational lessons")
    profiles = [(name, list(refs)) for name, refs in PROFILES[role, phase]]
    if phase == "visual" and didactic_scope == "lesson":
        profiles.append(("specialization-didactics", ["gates"]))
    if role == "creator":
        profiles[0][1].append(mode)
    try:
        provenance = json.loads((root / "specialization-provenance.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkflowError("skill_missing", "Install a complete Manim Studio distribution: missing specialization-provenance.json") from exc
    if not isinstance(provenance, dict):
        raise WorkflowError("skill_missing", "Invalid packaged skill provenance; reinstall Manim Studio")
    documents, skills = [], []
    for name, refs in profiles:
        entry = provenance.get(name)
        if not isinstance(entry, dict) or not all(k in entry for k in ("source_version", "adapter_version", "source_documents")):
            raise WorkflowError("skill_missing", f"No packaged provenance for {name}; reinstall Manim Studio")
        if not isinstance(entry["source_documents"], list) or not entry["source_documents"]:
            raise WorkflowError("skill_missing", f"Missing source inventory for {name}; reinstall Manim Studio")
        for source in entry["source_documents"]:
            if not isinstance(source, dict) or not isinstance(source.get("path"), str) or not isinstance(source.get("sha256"), str):
                raise WorkflowError("skill_missing", f"Invalid source inventory for {name}; reinstall Manim Studio")
            source_path = (root / source["path"]).resolve()
            if not source_path.is_relative_to(root.resolve()) or not source_path.is_file():
                raise WorkflowError("skill_missing", f"Missing packaged source for {name}: {source['path']}; reinstall resources")
            if hashlib.sha256(source_path.read_bytes()).hexdigest() != source["sha256"]:
                raise WorkflowError("skill_changed", f"Source checksum changed for {name}: {source['path']}")
        files = (["SKILL.md"] if not (phase == "visual" and name == "specialization-didactics") else [])
        files += [f"references/{ref}.md" for ref in refs]
        for file in files:
            path = root / name / file
            if not path.is_file():
                raise WorkflowError("skill_missing", f"{role}/{phase}: missing {name}/{file}; reinstall Manim Studio resources")
            raw = path.read_bytes()
            documents.append({"path": f"{name}/{file}", "sha256": hashlib.sha256(raw).hexdigest(),
                              "text": raw.decode("utf-8")})
        skills.append({"name": name, **entry})
    manifest = {"role": role, "phase": phase, "mode": mode, "contract_set": "specialization-v1",
                "project_kind": project_kind, "didactic_scope": didactic_scope,
                "adapter_version": 1, "skills": skills,
                "output_schema_hash": digest(output_schema(role, contract_set="specialization-v1", phase=phase)),
                "documents": [{k: d[k] for k in ("path", "sha256")} for d in documents]}
    return {"manifest": manifest, "fingerprint": digest(manifest), "documents": documents,
            "instructions": INSTRUCTIONS[role, phase] + " Return exactly one JSON outcome matching the schema. "
            "Use needs_context for consequential missing information; use needs_revision for upstream conflicts. "
            "The operator and Python services own user interaction, approvals, research and all tool execution. "
            "You have no shell, filesystem inspection, render or apply tools. Supplied setup decisions remain in force. "
            "Report visual criteria as unchecked unless supplied evidence supports them; asset descriptions are not visual inspection."}
