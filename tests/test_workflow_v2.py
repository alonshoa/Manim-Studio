from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from manim_studio.agents import RunHandle
from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.workflow_v2.artifacts import ApprovalView, ArtifactRepository
from manim_studio.workflow_v2.context import ContextBuilder, ContextSelection, source_snapshot
from manim_studio.workflow_v2.contracts import WorkflowError, payload_schema, validate, validate_output
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.role_skills import binding


def check():
    return {"id": "c1", "criterion": "The changed state is visible", "evidence": [], "status": "not_checked"}


def beat():
    return {"beat_id": "intro", "purpose": "Show state change", "screen_state": "A dot", "action": "Move dot right",
            "timing": "one second", "voice_text": "Observe", "implementation_notes": "Use Manim Dot",
            "acceptance_check": "Dot ends on right"}


def brief():
    return {"scene_intent": "Show a state change", "director_assumptions": ["Synthetic integration fixture"],
            "visual_language": "One white dot", "beat_script": [beat()], "narration_and_text": "No labels",
            "manim_studio_handoff": "demo/smoke; FixtureScene; Manim", "acceptance_criteria": ["Dot moves right"]}


def intent():
    return {"audience": "Beginners", "prior_knowledge": "None", "message": "Position can change",
            "scope": "One dot", "objectives": [{"id": "o1", "description": "Recognize position change"}],
            "outline": ["Show dot", "Move dot"], "constraints": ["One second"], "brief": brief(),
            "acceptance_checks": [check()], "unresolved_questions": []}


def style():
    return {"language": "en", "colors": ["WHITE"], "typography": "No text", "rtl": False,
            "notation": "No math", "layout": "Centered", "assets": [], "code_references": ["manim.Dot"]}


def scene():
    return {"scene_id": "smoke", "target": "demo/smoke", "class_name": "FixtureScene",
            "source_path": "scenes/smoke.py", "objective_ids": ["o1"], "beats": [beat()], "assets": [],
            "code_references": ["manim.Dot"], "edit_scope": "construct method",
            "continuity": {"entry": "Dot at origin", "exit": "Dot on right", "depends_on_scenes": []},
            "acceptance_checks": [check()], "unresolved_questions": []}


def design():
    return {"brief": brief(), "style": style(), "scenes": [scene()],
            "acceptance_checks": [check()], "unresolved_questions": []}


def project(root):
    return {"name": "Fixture", "language": "en", "format": "manim", "root": str(root),
            "catalog_path": "catalog/scenes.yaml", "mode": "guided", "request": "Show a moving dot",
            "constraints": ["Use existing target"], "targets": ["demo/smoke"]}


BASE = "from manim import Scene\n\nclass FixtureScene(Scene):\n    def construct(self):\n        self.wait(0.1)\n"
SOURCE = "from manim import Scene, Dot, RIGHT\n\nclass FixtureScene(Scene):\n    def construct(self):\n        dot = Dot()\n        self.add(dot)\n        self.play(dot.animate.shift(RIGHT), run_time=1)\n"


def candidate(root):
    return {"scene_id": "smoke", "target": "demo/smoke", "source_path": "scenes/smoke.py",
            "base_checksum": hashlib.sha256((root / "scenes/smoke.py").read_bytes()).hexdigest(),
            "source_text": SOURCE, "summary": "Move dot right", "acceptance_checks": [check()],
            "unresolved_questions": []}


class ScriptedRunner:
    """Test-only protocol double; runtime roles always use the packaged skills."""
    def __init__(self, root):
        self.root, self.records, self.requests = root, {}, {}
        self.calls = []
        self.fail_next = False
        self.context_next = False
        self.lose_handle = False
        self.pending = False

    def start(self, request):
        return self.submit(request, None)

    def resume(self, request, thread_ref):
        return self.submit(request, thread_ref)

    def lookup(self, request_id):
        return self.requests.get(request_id)

    def submit(self, request, thread):
        if request.request_id in self.requests:
            return self.requests[request.request_id]
        self.calls.append((request, thread))
        n = str(len(self.calls))
        directory = self.root / "runs" / n
        handle = RunHandle(n, directory)
        self.requests[request.request_id] = handle
        payload = {"director": intent, "designer": design, "creator": lambda: candidate(self.root)}[request.role]()
        result = {"outcome": "proposal", "proposal": payload, "context_requests": []}
        if self.context_next:
            result = {"outcome": "needs_context", "proposal": None,
                      "context_requests": [{"id": "q1", "reason": "Need audience", "scope": "intent",
                                            "information_type": "answer", "blocking": True}]}
            self.context_next = False
        write_json(directory / "result.json", result)
        self.records[n] = {"run_id": n, "thread_id": thread or "thread-" + n,
                           "status": "RUNNING" if self.pending else "FAILED" if self.fail_next else "SUCCEEDED",
                           "error": {"code": "fixture_failure"} if self.fail_next else None,
                           "result_hash": digest(result)}
        self.fail_next = False
        if self.lose_handle:
            self.lose_handle = False
            raise OSError("Simulated process failure after registration")
        return handle

    def status(self, run_id):
        return deepcopy(self.records[run_id])

    def cancel(self, run_id):
        self.records[run_id]["status"] = "CANCELLED"
        return self.status(run_id)


class ProductionDouble:
    def __init__(self, root):
        self.root = root
        self.applies = 0
        self.crash_after_write = False

    def entry(self, target):
        assert target == "demo/smoke"
        return SimpleNamespace(source_path="scenes/smoke.py", class_name="FixtureScene")

    def source(self, target):
        return source_snapshot(self.root, "scenes/smoke.py")

    def prepare(self, payload, effect_id):
        self.payload = payload
        return {"proposal_id": "p1", "effect_id": effect_id, "target": payload["target"],
                "base_checksum": payload["base_checksum"], "result_checksum": hashlib.sha256(SOURCE.encode()).hexdigest(),
                "preview": None}

    def preview(self, proposal):
        return {**proposal, "preview": {"build_id": "b1", "result_checksum": proposal["result_checksum"],
                                        "artifacts": ["fixture.mp4"]}}

    def apply(self, proposal):
        self.applies += 1
        current = self.source(proposal["target"])["sha256"]
        if current == proposal["result_checksum"]:
            return {"status": "applied", "reconciled": True}
        if current != proposal["base_checksum"]:
            raise WorkflowError("effect_uncertain", "External edit")
        (self.root / "scenes/smoke.py").write_text(SOURCE, encoding="utf-8", newline="\n")
        if self.crash_after_write:
            self.crash_after_write = False
            raise OSError("Crashed after source write")
        return {"status": "applied"}


@pytest.fixture
def harness(tmp_path):
    (tmp_path / "scenes").mkdir()
    (tmp_path / "scenes/smoke.py").write_text(BASE, encoding="utf-8", newline="\n")
    runner, production = ScriptedRunner(tmp_path), ProductionDouble(tmp_path)
    controller = WorkflowController(tmp_path / ".manim-studio/workflow-v2", runner=runner, production=production)
    state = controller.start(project(tmp_path), model="fixture-model", command_id="start")
    return controller, runner, production, state["workflow_id"]


def command(h, action, **args):
    controller, runner, production, wid = h
    state = controller.status(wid)
    return controller.command(wid, action, command_id="cmd-" + str(state["generation"]),
                              expected_generation=state["generation"], **args)


def approve(h):
    status = h[0].status(h[3])
    task = status["current_task"]
    args = {"refs": task["proposed"]}
    if task["production"]:
        args["preview_hash"] = digest(task["production"]["preview"])
    return command(h, "approve", **args)


def test_designer_receives_verified_registration_without_scene_source(harness):
    c, runner, _, _ = harness
    command(harness, "advance")
    approve(harness)
    command(harness, "advance")
    packet = json.loads(runner.calls[-1][0].input_packet)
    assert packet["role"] == "designer"
    registration = next(a for a in packet["local_working"]["answers"] if a["id"] == "registered-targets")
    assert json.loads(registration["answer"]) == [{"target": "demo/smoke", "class_name": "FixtureScene", "source_path": "scenes/smoke.py"}]
    assert packet["local_working"]["sources"] == []


def reach_creator(h):
    command(h, "advance")
    approve(h)
    command(h, "advance")
    approve(h)
    return command(h, "advance")


def test_three_skill_roles_end_to_end_and_explicit_finish(harness):
    c, runner, production, wid = harness
    reach_creator(harness)
    with pytest.raises(WorkflowError, match="preview"):
        approve(harness)
    command(harness, "preview")
    approve(harness)
    result = command(harness, "finish")
    assert result["lifecycle"] == "COMPLETED"
    assert production.applies == 1
    assert (production.root / "scenes/smoke.py").read_text() == SOURCE
    for request, _ in runner.calls:
        packet = json.loads(request.input_packet)
        assert packet["global"]["fingerprint"] == binding(request.role, "guided")["fingerprint"]
        assert packet["global"]["documents"]
        assert "SKILL.md" in packet["global"]["documents"][0]["path"]
    assert [r.role for r, _ in runner.calls] == ["director", "designer", "creator"]
    assert not c.store.load(wid)["research"]["enabled_by_workflow"]


def test_revision_uses_only_same_task_thread_and_stale_approval_rejected(harness):
    c, runner, _, wid = harness
    state = command(harness, "advance")
    old_ref = state["current_task"]["proposed"][0]
    feedback = {"id": "f1", "actor": "user", "artifact": old_ref, "scope": "intent",
                "observation": "Needs focus", "requested_change": "Clarify takeaway", "severity": "normal",
                "acceptance_criterion": "Clear takeaway"}
    command(harness, "revise", feedback=feedback)
    state = command(harness, "advance")
    assert runner.calls[1][1] == "thread-1"
    with pytest.raises(WorkflowError) as exc:
        command(harness, "approve", refs=[old_ref])
    assert exc.value.code == "stale_approval"
    approve(harness)
    command(harness, "advance")
    assert runner.calls[-1][1] is None


def test_context_request_failure_resume_and_pause(harness):
    c, runner, _, wid = harness
    runner.context_next = True
    assert command(harness, "advance")["next_action"] == "supply-context"
    with pytest.raises(WorkflowError):
        command(harness, "supply-context", answers=[])
    command(harness, "supply-context", answers=[{"id": "q1", "answer": "Beginners"}])
    command(harness, "pause")
    with pytest.raises(WorkflowError):
        command(harness, "advance")
    command(harness, "resume")
    assert len(runner.calls) == 1
    runner.fail_next = True
    assert command(harness, "advance")["current_task"]["state"] == "FAILED"
    command(harness, "continue-task")
    command(harness, "advance")
    assert runner.calls[-1][1] == "thread-1"


def test_lost_handle_recovered_without_new_turn_and_duplicate_command(harness):
    c, runner, production, wid = harness
    runner.lose_handle = True
    state = c.status(wid)
    result = c.command(wid, "advance", command_id="lost", expected_generation=state["generation"])
    assert result["current_task"]["state"] == "REVIEW_REQUIRED"
    assert len(runner.calls) == 1
    restarted = WorkflowController(c.store.root, runner=runner, production=production)
    assert restarted.status(wid)["current_task"]["state"] == "REVIEW_REQUIRED"
    restarted.command(wid, "advance", command_id="lost", expected_generation=state["generation"])
    assert len(runner.calls) == 1
    with pytest.raises(WorkflowError) as exc:
        restarted.command(wid, "cancel", command_id="lost", expected_generation=state["generation"])
    assert exc.value.code == "command_conflict"


def test_cancel_running_does_not_import_or_approve_late_result(harness):
    c, runner, _, wid = harness
    runner.pending = True
    command(harness, "advance")
    assert command(harness, "cancel")["lifecycle"] == "CANCELLED"
    runner.records["1"]["status"] = "SUCCEEDED"
    status = c.status(wid)
    assert status["current_task"]["proposed"] == []
    assert status["lifecycle"] == "CANCELLED"


def test_apply_crash_reconciles_without_overwriting_external_edit(harness):
    c, runner, production, wid = harness
    reach_creator(harness)
    command(harness, "preview")
    production.crash_after_write = True
    result = approve(harness)
    assert result["last_error"]
    effect_id = next(k for k, e in result["effects"].items() if e["kind"] == "apply")
    assert result["current_task"]["state"] == "APPLY_PENDING"
    result = command(harness, "recover-effect", effect_id=effect_id)
    assert result["current_task"]["state"] == "APPROVED"
    assert production.applies == 2  # second call reconciles expected bytes; it does not rewrite


def test_generation_and_unapproved_design_guards(harness):
    c, runner, _, wid = harness
    command(harness, "advance")
    with pytest.raises(WorkflowError) as exc:
        c.command(wid, "pause", command_id="stale", expected_generation=0)
    assert exc.value.code == "stale_generation"
    assert c.status(wid)["stages"]["production"]["tasks"] == []
    with pytest.raises(WorkflowError):
        command(harness, "advance")


def test_artifact_roundtrip_ownership_hash_versions_and_draft_separation(tmp_path):
    repo = ArtifactRepository(tmp_path, "p1", "w1")
    project_ref = repo.publish("project", "project", project(tmp_path), [], actor="user", role="operator", task_id="start")
    ref = repo.publish("intent", "intent", intent(), [project_ref], actor="user", role="director", task_id="t1")
    assert repo.get(ref)["payload"] == intent()
    with pytest.raises(WorkflowError):
        ApprovalView(repo, {}).require(ref)
    with pytest.raises(WorkflowError):
        ArtifactRepository(tmp_path, "foreign", "w1").get(ref)
    artifact = read_json(repo.path(ref))
    artifact["schema_version"] = 2
    write_json(repo.path(ref), artifact)
    with pytest.raises(WorkflowError):
        repo.get(ref)
    artifact["schema_version"] = 1
    artifact["payload"]["audience"] = "Tampered"
    write_json(repo.path(ref), artifact)
    with pytest.raises(WorkflowError) as exc:
        repo.get(ref)
    assert exc.value.code == "artifact_mismatch"


def test_context_is_bounded_deterministic_and_role_limited(harness):
    c, runner, production, wid = harness
    state = c.store.load(wid)
    repo = c.repo(state)
    view = ApprovalView(repo, state["approved_refs"])
    selection = ContextSelection("test", "director", "guided", [state["project_ref"]],
                                 optional=[{"id": "large", "text": "x" * 100_001}])
    builder = ContextBuilder(repo, production.root)
    packet = builder.build(selection, view)
    assert packet == builder.build(selection, view)
    assert packet["manifest"]["bytes_utf8"] == len(packet["text"].encode("utf-8"))
    assert packet["manifest"]["omitted"] == ["large"]
    assert packet["manifest"]["token_estimate"] is None
    with pytest.raises(WorkflowError) as exc:
        ContextBuilder(repo, production.root, budget_bytes=10).build(selection, view)
    assert exc.value.code == "context_budget_exceeded"
    style_ref = repo.publish("style", "style", style(), [state["project_ref"]], actor="user", role="designer", task_id="t1")
    view.approved["style"] = style_ref
    with pytest.raises(WorkflowError) as exc:
        builder.build(ContextSelection("test", "director", "guided", [style_ref]), view)
    assert exc.value.code == "role_access_denied"
    for path in ("../outside.txt", ".codex/auth.json", ".env", str(production.root / "scenes/smoke.py")):
        with pytest.raises(WorkflowError):
            source_snapshot(production.root, path)


def test_schema_rejects_unknown_missing_fields_and_semantic_continuity():
    for kind, payload in (("intent", intent()), ("design", design()), ("style", style()), ("scene_task", scene())):
        validate(payload_schema(kind), json.loads(json.dumps(payload, ensure_ascii=False)))
        malformed = deepcopy(payload)
        malformed["extra"] = "bad"
        with pytest.raises(WorkflowError):
            validate(payload_schema(kind), malformed)
    bad = design()
    bad["scenes"][0]["continuity"]["depends_on_scenes"] = ["smoke"]
    with pytest.raises(WorkflowError):
        validate_output("designer", {"outcome": "proposal", "proposal": bad, "context_requests": []})


def test_flexible_mode_and_import_are_explicit(harness):
    c, runner, _, wid = harness
    command(harness, "set-mode", mode="flexible")
    state = command(harness, "import", payload=intent())
    assert state["current_task"]["state"] == "REVIEW_REQUIRED"
    assert state["stages"]["intent"]["approved"] == []
    approve(harness)
    command(harness, "advance")
    assert json.loads(runner.calls[-1][0].input_packet)["global"]["manifest"]["mode"] == "flexible"


@pytest.mark.parametrize('source_newline', ['\n', '\r\n'])
def test_actual_staged_adapter_requires_fresh_preview_and_handles_windows_newlines(tmp_path, source_newline):
    from manim_studio.workflow_v2.production import ProductionAdapter
    from tests.test_staged_edits import FakeRunner
    (tmp_path / "scenes").mkdir()
    (tmp_path / "catalog").mkdir()
    (tmp_path / "scenes/smoke.py").write_text(BASE, encoding="utf-8", newline=source_newline)
    (tmp_path / "catalog/scenes.yaml").write_text(
        "version: 1\nscenes:\n  - deck_id: demo\n    scene_id: smoke\n    source_path: scenes/smoke.py\n"
        "    class_name: FixtureScene\n    base_scene_type: Scene\n    renderer: manim\n    language: en\n",
        encoding="utf-8")
    private = tmp_path / ".manim-studio/workflow-v2/runs/private"
    private.mkdir(parents=True)
    (private / "input.txt").write_text("PRIVATE_SENTINEL")
    adapter = ProductionAdapter(tmp_path, render_runner=FakeRunner(returncode=0), check_executables=False)
    proposal = adapter.prepare(candidate(tmp_path), "test-effect")
    assert (tmp_path / "scenes/smoke.py").read_text() == BASE
    from manim_studio import staged_edits
    workspace = staged_edits.proposal_workspace_path(tmp_path, "builds", proposal["proposal_id"])
    assert not (workspace / ".manim-studio/workflow-v2").exists()
    with pytest.raises(WorkflowError):
        adapter.apply(proposal)
    proposal = adapter.preview(proposal)
    result = adapter.apply(proposal)
    assert result["status"] == "applied"
    assert (tmp_path / "scenes/smoke.py").read_text() == SOURCE
    assert adapter.apply(proposal)["reconciled"]
    staged = staged_edits.proposal_source_path(tmp_path, "builds", proposal["proposal_id"])
    staged.write_text(SOURCE + "\n# external staged edit\n")
    with pytest.raises(WorkflowError) as exc:
        adapter.apply(proposal)
    assert exc.value.code == "stale_approval"


def test_upstream_revision_invalidates_descendants_preserves_history(harness):
    c, runner, _, wid = harness
    reach_creator(harness)
    before = c.store.load(wid)
    old_design = before["stages"]["design"]["approved"]
    intent_task_id = before["stages"]["intent"]["tasks"][0]
    intent_ref = before["tasks"][intent_task_id]["proposed"][0]
    feedback = {"id": "f-upstream", "actor": "user", "artifact": intent_ref, "scope": "intent",
                "observation": "Scope changed", "requested_change": "Narrow intent", "severity": "blocking",
                "acceptance_criterion": "One objective"}
    command(harness, "revise", task_id=intent_task_id, feedback=feedback)
    after = c.store.load(wid)
    assert after["stages"]["design"]["status"] == "STALE"
    assert after["stages"]["production"]["tasks"] == []
    for ref in old_design:
        assert c.repo(after).get(ref)
        with pytest.raises(WorkflowError):
            c._view(after).require(ref)
    command(harness, "advance")
    approve(harness)
    command(harness, "advance")
    assert runner.calls[-1][1] is None


def test_asset_hash_and_missing_creator_context_are_enforced(harness):
    c, runner, production, wid = harness
    reach_creator(harness)
    state = c.store.load(wid)
    task = state["tasks"][state["stages"]["production"]["tasks"][0]]
    view = c._view(state)
    builder = ContextBuilder(c.repo(state), production.root)
    with pytest.raises(WorkflowError) as exc:
        builder.build(ContextSelection("t", "creator", "guided", task["dependencies"]), view)
    assert exc.value.code == "context_required"
    image = production.root / "asset.png"
    image.write_bytes(b"fixture image")
    styled = style()
    styled["assets"] = [{"id": "image", "path": "asset.png", "sha256": "0" * 64, "description": "A dot"}]
    style_ref = c.repo(state).publish("style", "style", styled, [state["project_ref"]], actor="user", role="operator", task_id="t")
    view.approved["style"] = style_ref
    refs = [r for r in task["dependencies"] if r["artifact_id"] != "style"] + [style_ref]
    with pytest.raises(WorkflowError):
        builder.build(ContextSelection("t", "creator", "guided", refs,
                      sources=[{"path": "scenes/smoke.py", "sha256": candidate(production.root)["base_checksum"]}]), view)


def test_skill_change_is_not_silently_resumed(harness, monkeypatch):
    import manim_studio.workflow_v2.role_skills as skills
    c, runner, _, wid = harness
    monkeypatch.setattr(skills, "ROOT", Path("missing-skills"))
    with pytest.raises(WorkflowError) as exc:
        command(harness, "advance")
    assert exc.value.code == "skill_missing"
    assert not runner.calls


def test_public_cli_dispatch_and_research_start_json(tmp_path, capsys):
    from manim_studio.cli import main
    assert main(["research", "start", "--repo-root", str(tmp_path), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ACTION_REQUIRED"
    assert main(["workflow", "status", "missing", "--store", str(tmp_path / "store"), "--json"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["error"]["code"] == "workflow_missing"


@pytest.mark.parametrize("stage", ["intent", "design", "production"])
def test_rejection_and_revision_in_each_loop_use_the_bound_skill(harness, stage):
    c, runner, _, wid = harness
    if stage == "production":
        state = reach_creator(harness)
    else:
        state = command(harness, "advance")
        if stage == "design":
            approve(harness)
            state = command(harness, "advance")
    task = state["current_task"]
    thread = runner.records[task["attempts"][-1]["run_id"]]["thread_id"]
    feedback = {"id": "f-reject", "actor": "user", "artifact": task["proposed"][0],
                "scope": stage, "observation": "Needs a clearer transition", "requested_change": "Clarify transition",
                "severity": "normal", "acceptance_criterion": "Visible start and end"}
    assert command(harness, "reject", feedback=feedback)["current_task"]["state"] == "BLOCKED"
    state = command(harness, "advance")
    assert state["current_task"]["state"] == "REVIEW_REQUIRED"
    request, resumed = runner.calls[-1]
    assert resumed == thread
    packet = json.loads(request.input_packet)
    assert packet["global"]["manifest"]["role"] == task["role"]
    assert packet["local_working"]["feedback"][-1] == feedback


def test_cancel_after_dispatcher_dies_before_runner_registration(harness):
    c, runner, _, wid = harness
    # Simulate a durable DISPATCH_PENDING snapshot at the exact pre-start boundary.
    status = c.status(wid)
    request_hash = digest({"action": "advance", "args": {}, "expected_generation": status["generation"]})
    c._commit_command(wid, "advance", "crash", status["generation"], {}, request_hash)
    state = c.store.load(wid)
    effect = next(iter(state["effects"].values()))
    effect["calling"] = True
    c.store.save(state)
    result = command(harness, "cancel")
    assert result["lifecycle"] == "CANCELLED"
    assert not runner.calls


def test_local_context_cannot_override_sources_or_include_transcript(harness):
    c, _, production, wid = harness
    state = c.store.load(wid)
    for local in ({"sources": [{"text": "SECRET"}]}, {"upstream_transcript": "SECRET"}):
        with pytest.raises(WorkflowError) as exc:
            ContextBuilder(c.repo(state), production.root).build(
                ContextSelection("t", "director", "guided", [state["project_ref"]], local_working=local), c._view(state))
        assert exc.value.code == "role_access_denied"
