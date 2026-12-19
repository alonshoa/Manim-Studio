"""Shared contract/binding foundation; no real model or workflow phase dispatch."""
import json
from pathlib import Path
import shutil

import pytest
from jsonschema import Draft202012Validator

from manim_studio.agents.store import digest
from manim_studio.workflow_v2 import role_skills
from manim_studio.workflow_v2.artifacts import ArtifactRepository, ApprovalView
from manim_studio.workflow_v2.context import ContextBuilder, ContextSelection
from manim_studio.workflow_v2.contracts import (
    WorkflowError, envelope_schema, output_schema, payload_schema, semantic, validate_output)
from manim_studio.workflow_v2.specialization_contracts import SCHEMAS, GATES
from tests.test_workflow_v2 import project, intent, style, scene, check


def project2(root):
    return {**project(root), "targets": [], "project_kind": "educational", "didactic_scope": "lesson",
            "registration_policy": {"deck_id": "demo", "source_directory": "scenes", "allow_new_scenes": True}}


def intent2():
    return {"audience": "Beginners", "prior_knowledge": "Arrays", "use_context": "Classroom",
            "problem": "Choose a search", "motivation": "Reduce repeated work", "message": "Use order",
            "objectives": [{"id": "o1", "description": "Explain elimination", "success_evidence": "Justify a discarded range"}],
            "scope": {"includes": ["Sorted arrays"], "excludes": ["Full Java implementation"]},
            "audience_journey": ["Need", "Comparison", "Transfer"], "decisions": [], "alternatives": [],
            "critical_review": ["Sortedness must be explicit"], "constraints": [],
            "acceptance_checks": [check()], "unresolved_questions": []}


def didactic():
    return {"starting_point": "Arrays and linear search", "purpose": "Choose a search method",
            "student_route": ["What does order let us infer?"],
            "stages": [{"id": "compare", "objective_ids": ["o1"], "incoming": "What can we discard?",
                        "student_move": "Predict", "understanding_evidence": "Justify exclusion",
                        "reveal": "Discard the proven range", "misconception": "Discard either side",
                        "teacher_response": "Compare with the sorted invariant", "exit_finding": "Order proves exclusion",
                        "next_stage_id": None, "medium": "student"}],
            "transfer": [{"objective_ids": ["o1"], "prompt": "Choose for a changed array", "changed_case": "Unsorted input",
                          "success_evidence": "Reject invalid elimination", "near_miss": "Always choose midpoint"}],
            "sources": [], "gate": {"status": "READY", "checks": {name: {"passed": True,
                       "evidence": ["Concrete fixture evidence"], "broken_link": None} for name in GATES}},
            "acceptance_checks": [check()], "unresolved_questions": []}


def design2(didactic_ref):
    s = {k: v for k, v in scene().items() if k not in {"target", "source_path", "class_name"}}
    s.update(didactic_stage_ids=["compare"], registration_hint={"existing_target": None,
             "base_scene_type": "StudioSlide", "renderer": "manim-slides"})
    return {"narrative": "Prediction then proof", "style": style(), "scenes": [s],
            "didactic_ref": didactic_ref, "didactic_exemption": None,
            "objectives_coverage": [{"objective_id": "o1", "scene_ids": ["smoke"], "assessment": "Justify exclusion"}],
            "walkthrough": [{"scene_id": "smoke", "beat_id": "intro", "sees": "Sorted array", "does": "Predict",
                             "teacher_explains": "Invariant", "learns": "Valid elimination", "next_reason": "Try changed input"}],
            "acceptance_checks": [check()], "unresolved_questions": []}


def publish(repo, name, kind, payload, deps=(), version=1):
    return repo.publish(name, kind, payload, list(deps), actor="user", role="fixture", task_id="fixture",
                        payload_version=version)


@pytest.fixture
def repository(tmp_path):
    repo = ArtifactRepository(tmp_path / "artifacts", "p1", "w1")
    p = publish(repo, "project", "project", project2(tmp_path), version=2)
    i = publish(repo, "intent", "intent", intent2(), [p], 2)
    d = publish(repo, "didactic", "didactic_plan", didactic(), [p, i])
    st = publish(repo, "style", "style", style(), [p])
    ds = publish(repo, "design", "design", design2(d), [i, st, d], 2)
    return repo, {"project": p, "intent": i, "didactic": d, "style": st, "design": ds}


def selection(role, phase, refs, **kwargs):
    return ContextSelection("task1", role, "guided", refs, contract_set="specialization-v1",
                            phase=phase, project_kind="educational", didactic_scope="lesson", **kwargs)


def test_schemas_are_closed_and_versioned():
    for (kind, version), schema in SCHEMAS.items():
        Draft202012Validator.check_schema(schema)
        assert schema["additionalProperties"] is False
        assert payload_schema(kind, version) == schema
    for kind, version in [("intent", 3), ("missing", 1), ("project", True), ("intent", "2")]:
        with pytest.raises(WorkflowError):
            payload_schema(kind, version)
    assert "brief" in payload_schema("intent")["properties"]
    assert "brief" not in payload_schema("intent", 2)["properties"]


def test_artifact_versions_roundtrip_without_rewriting_legacy(repository, tmp_path):
    repo, refs = repository
    p = publish(repo, "old-project", "project", project(tmp_path))
    i = publish(repo, "old-intent", "intent", intent(), [p])
    before = repo.path(i).read_bytes()
    for ref in refs.values():
        artifact = repo.get(ref)
        assert artifact["provenance"]["schema_hash"] == digest(envelope_schema(artifact["kind"], artifact["payload_version"]))
    assert repo.get(i)["payload_version"] == 1
    assert repo.path(i).read_bytes() == before
    # A schema hash from another payload version must not authenticate this envelope.
    artifact = repo.get(refs["intent"])
    artifact["provenance"]["schema_hash"] = digest(envelope_schema("intent"))
    repo.path(refs["intent"]).write_text(json.dumps(artifact), encoding="utf-8")
    with pytest.raises(WorkflowError, match="fingerprint"):
        repo.get(refs["intent"])


@pytest.mark.parametrize("role,phase,proposal", [("director", "intent", intent2), ("designer", "didactic", didactic)])
def test_one_outcome_only(role, phase, proposal):
    options = dict(contract_set="specialization-v1", phase=phase)
    request = {"id": "q", "reason": "Missing prerequisite", "scope": "intent", "information_type": "answer", "blocking": True}
    for outcome in ("needs_context", "needs_revision"):
        validate_output(role, {"outcome": outcome, "proposal": None, "context_requests": [request]}, **options)
        with pytest.raises(WorkflowError):
            validate_output(role, {"outcome": outcome, "proposal": proposal(), "context_requests": [request]}, **options)
    validate_output(role, {"outcome": "proposal", "proposal": proposal(), "context_requests": []}, **options)
    with pytest.raises(WorkflowError):
        validate_output(role, {"outcome": "proposal", "proposal": proposal(), "context_requests": [request]}, **options)


def test_didactic_gate_and_references_are_semantic(repository):
    repo, refs = repository
    bad = didactic()
    bad["gate"]["checks"]["causal_links"].update(passed=False, broken_link="No incoming need")
    with pytest.raises(WorkflowError, match="READY"):
        semantic("didactic_plan", bad)
    bad["gate"]["status"] = "NOT_READY"
    semantic("didactic_plan", bad)
    bad["stages"][0]["next_stage_id"] = "missing"
    with pytest.raises(WorkflowError, match="next stage"):
        semantic("didactic_plan", bad)
    invalid = design2(refs["intent"])
    with pytest.raises(WorkflowError, match="didactic plan"):
        publish(repo, "bad-design", "design", invalid, [refs["intent"], refs["style"]], 2)
    invalid = design2(refs["didactic"])
    invalid["walkthrough"][0]["beat_id"] = "missing"
    with pytest.raises(WorkflowError, match="Walkthrough"):
        semantic("design", invalid, 2)


@pytest.mark.parametrize("mode", ["guided", "flexible"])
@pytest.mark.parametrize("role,phase,expected", [
    ("director", "intent", ["specialization-director"]),
    ("designer", "didactic", ["specialization-didactics"]),
    ("designer", "visual", ["specialization-visual", "specialization-didactics"]),
    ("creator", "production", ["specialization-creator"])])
def test_actual_role_documents_and_fingerprints(mode, role, phase, expected):
    options = dict(contract_set="specialization-v1", phase=phase, project_kind="educational", didactic_scope="lesson")
    b = role_skills.binding(role, mode, **options)
    assert b == role_skills.binding(role, mode, **options)
    assert [s["name"] for s in b["manifest"]["skills"]] == expected
    paths = [d["path"] for d in b["documents"]]
    for d in b["documents"]:
        assert d["text"] == (role_skills.ROOT / d["path"]).read_bytes().decode("utf-8")
    assert not any("source-" in p for p in paths)
    text = "\n".join(d["text"] for d in b["documents"])
    assert "exactly these top-level sections" not in text
    if role == "director":
        assert b["manifest"]["skills"][0]["source_version"] == "0.1"
        assert "WHAT, WHY, WHO" in text and "status" in text
        assert not any("scene-planner" in p for p in paths)
    if role == "creator":
        assert f"specialization-creator/references/{mode}.md" in paths


def test_nonlesson_binding_does_not_inject_classroom_template():
    options = dict(contract_set="specialization-v1", phase="visual", project_kind="creative", didactic_scope="not_applicable")
    b = role_skills.binding("designer", "flexible", **options)
    assert len(b["manifest"]["skills"]) == 1
    with pytest.raises(WorkflowError):
        role_skills.binding("designer", "flexible", **{**options, "phase": "didactic"})
    with pytest.raises(WorkflowError):
        role_skills.binding("director", "guided", contract_set="unknown")


def test_missing_or_changed_mandatory_documents_fail(tmp_path, monkeypatch):
    root = tmp_path / "resources"
    shutil.copytree(role_skills.ROOT, root)
    monkeypatch.setattr(role_skills, "ROOT", root)
    options = dict(contract_set="specialization-v1", phase="intent", project_kind="educational", didactic_scope="lesson")
    before = role_skills.binding("director", "guided", **options)
    path = root / "specialization-director/references/intent-model.md"
    original = path.read_bytes()
    path.write_bytes(original + b"\nChanged adaptation\n")
    assert role_skills.binding("director", "guided", **options)["fingerprint"] != before["fingerprint"]
    path.unlink()
    with pytest.raises(WorkflowError, match="reinstall"):
        role_skills.binding("director", "guided", **options)
    path.write_bytes(original)
    source_path = root / "source-director-v01/SKILL.md"
    source_path.unlink()
    with pytest.raises(WorkflowError, match="Missing packaged source"):
        role_skills.binding("director", "guided", **options)
    (root / "specialization-provenance.json").write_text("[]", encoding="utf-8")
    with pytest.raises(WorkflowError, match="provenance"):
        role_skills.binding("director", "guided", **options)


def test_packets_use_approved_versioned_inputs_and_phase_skills(repository, tmp_path):
    repo, refs = repository
    view = ApprovalView(repo, {r["artifact_id"]: r for r in refs.values()})
    builder = ContextBuilder(repo, tmp_path)
    for role, phase, names in [("director", "intent", ["project"]),
                               ("designer", "didactic", ["project", "intent"]),
                               ("designer", "visual", ["project", "intent", "didactic"])]:
        selected = selection(role, phase, [refs[n] for n in names])
        result = builder.build(selected, view)
        assert result == builder.build(selected, view)
        assert result["packet"]["phase"] == phase
        assert result["packet"]["global"]["manifest"]["contract_set"] == "specialization-v1"
        assert "seven-section planning brief" not in result["text"]
    with pytest.raises(WorkflowError, match="Missing required"):
        builder.build(selection("designer", "visual", [refs["project"], refs["intent"]]), view)
    with pytest.raises(WorkflowError, match="Didactic phase"):
        builder.build(selection("designer", "didactic", [refs["project"], refs["intent"], refs["design"]]), view)
    legacy = publish(repo, "old", "project", project(tmp_path))
    old_view = ApprovalView(repo, {legacy["artifact_id"]: legacy})
    with pytest.raises(WorkflowError, match="migration"):
        builder.build(selection("director", "intent", [legacy]), old_view)


def test_legacy_binding_and_schema_fingerprints_are_frozen():
    fixture = json.loads((Path(__file__).parent / "fixtures/workflow_legacy_fingerprints.json").read_text())
    for kind, expected in fixture["envelopes"].items():
        assert digest(envelope_schema(kind)) == expected
    for role, expected in fixture["guided_bindings"].items():
        assert role_skills.binding(role, "guided")["fingerprint"] == expected


def test_settled_decisions_require_actual_evidence():
    p = intent2()
    p["decisions"] = [{"id": "d1", "dimension": "scope", "value": "Keep demonstration short",
                       "source": "assistant_inferred", "status": "established", "strength": "preference",
                       "evidence": ["An inference, not a user decision"], "supersedes": []}]
    with pytest.raises(WorkflowError, match="explicit user"):
        semantic("intent", p, 2)
    p["decisions"][0].update(source="assistant_proposed", status="accepted", evidence=[])
    with pytest.raises(WorkflowError, match="evidence"):
        semantic("intent", p, 2)


def test_visual_packet_rejects_not_ready_didactics(repository, tmp_path):
    repo, refs = repository
    payload = didactic()
    payload["gate"]["status"] = "NOT_READY"
    payload["gate"]["checks"]["purpose"].update(passed=False, evidence=[], broken_link="Opening purpose missing")
    draft = publish(repo, "not-ready", "didactic_plan", payload, [refs["project"], refs["intent"]])
    with pytest.raises(WorkflowError, match="READY"):
        publish(repo, "premature-design", "design", design2(draft), [refs["intent"], refs["style"], draft], 2)
    view = ApprovalView(repo, {r["artifact_id"]: r for r in [*refs.values(), draft]})
    with pytest.raises(WorkflowError, match="READY"):
        ContextBuilder(repo, tmp_path).build(selection("designer", "visual", [refs["project"], refs["intent"], draft]), view)


def test_creator_specialized_packet_has_only_selected_source(repository, tmp_path):
    repo, refs = repository
    source = tmp_path / "scenes/smoke.py"
    source.parent.mkdir()
    source.write_text("class FixtureScene: pass\n", encoding="utf-8")
    from manim_studio.workflow_v2.context import source_snapshot
    snapshot = source_snapshot(tmp_path, "scenes/smoke.py")
    resolved = {**scene(), "logical_scene_id": "smoke", "design_ref": refs["design"],
                "registration_effect_id": "registration1", "base_checksum": snapshot["sha256"],
                "didactic_stage_ids": ["compare"]}
    ref = publish(repo, "scene-smoke", "scene_task", resolved, [refs["design"], refs["style"]], 2)
    view = ApprovalView(repo, {r["artifact_id"]: r for r in [*refs.values(), ref]})
    selected = selection("creator", "production", [refs[n] for n in ["project", "intent", "design", "style"]] + [ref],
                         sources=[{"path": snapshot["path"], "sha256": snapshot["sha256"]}])
    built = ContextBuilder(repo, tmp_path).build(selected, view)
    assert built["manifest"]["consumption"]["schema_version"] == 2
    assert built["manifest"]["builder_version"] == 3
    packet = built["packet"]
    assert packet["local_working"]["sources"] == [snapshot]
    assert {a["kind"] for a in packet["task"]} == {"intent", "design", "style", "scene_task"}
