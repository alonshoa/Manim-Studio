"""Director controller integration with deterministic responses; no model quality claim."""
from copy import deepcopy
import json

import pytest

from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.context import ContextBuilder, ContextSelection
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.store import WorkflowStore
from tests.test_workflow_v2 import ScriptedRunner, command, approve, project
from tests.test_workflow_specialization import project2, intent2


class DirectorRunner(ScriptedRunner):
    def __init__(self, root):
        super().__init__(root)
        self.proposal = intent2()

    def submit(self, request, thread):
        handle = super().submit(request, thread)
        result = read_json(handle.directory / "result.json")
        if result["outcome"] == "proposal":
            result["proposal"] = deepcopy(self.proposal)
            write_json(handle.directory / "result.json", result)
            self.records[handle.run_id]["result_hash"] = digest(result)
        return handle


@pytest.fixture
def director(tmp_path):
    runner = DirectorRunner(tmp_path)
    controller = WorkflowController(tmp_path / "store", runner=runner)
    p = project2(tmp_path)
    p.update(constraints=["Use the exact supplied example"], request="Explain sorted-array search")
    runner.proposal["constraints"] = p["constraints"]
    s = controller.start(p, model="fixture-model", command_id="start", contract_set="specialization-v1")
    return controller, runner, None, s["workflow_id"]


def feedback(ref):
    return {"id": "f1", "actor": "user", "artifact": ref, "scope": "intent", "observation": "Narrow scope",
            "requested_change": "Keep only conceptual objectives", "severity": "normal", "acceptance_criterion": "No Java implementation"}


def test_director_approval_creates_independent_handoff_and_no_production(director):
    c, r, _, wid = director
    proposed = command(director, "advance")
    assert proposed["current_task"]["state"] == "REVIEW_REQUIRED"
    request = r.calls[0][0]
    packet = json.loads(request.input_packet)
    assert packet["phase"] == "intent"
    assert packet["global"]["manifest"]["skills"][0]["source_version"] == "0.1"
    assert "brief" not in request.output_schema["properties"]["proposal"]["anyOf"][0]["properties"]
    ref = proposed["current_task"]["proposed"][0]
    artifact = c.repo(c.store.load(wid)).get(ref)
    assert artifact["payload_version"] == 2
    assert artifact["provenance"]["run_id"] == "1"
    s = approve(director)
    assert s["cursor"] == "design" and s["stages"]["intent"]["status"] == "APPROVED"
    assert "capability_blocker" not in s and s["current_task"]["phase"] == "didactic"
    assert not s["stages"]["production"]["tasks"] and len(r.calls) == 1
    state = c.store.load(wid)
    assert state["schema_version"] == 3
    task = s["current_task"]
    built = ContextBuilder(c.repo(state), state["project_root"]).build(
        ContextSelection(task["task_id"], task["role"], state["mode"], task["dependencies"], **c._profile(state, task)), c._view(state))
    assert [a["kind"] for a in built["packet"]["task"]] == ["intent"]
    assert "local_working" not in built["packet"]["task"][0]["payload"]
    assert len(r.calls) == 1


def test_discovery_context_answers_resume_same_thread_after_restart(director):
    c, r, _, wid = director
    r.context_next = True
    s = command(director, "advance")
    assert s["current_task"]["state"] == "WAITING_CONTEXT"
    with pytest.raises(WorkflowError, match="blocking"):
        command(director, "supply-context", answers=[])
    with pytest.raises(WorkflowError, match="uniquely"):
        command(director, "supply-context", answers=[{"id": "other", "answer": "irrelevant"}])
    c2 = WorkflowController(c.store.root, runner=r)
    h = c2, r, None, wid
    command(h, "supply-context", answers=[{"id": "q1", "answer": "Students know arrays"}])
    command(h, "advance")
    assert r.calls[1][1] == "thread-1"
    packet = json.loads(r.calls[1][0].input_packet)
    assert packet["local_working"]["answers"] == [{"id": "q1", "answer": "Students know arrays"}]
    assert len(r.calls) == 2


def test_local_intent_revision_preserves_history_and_resumes_thread(director):
    c, r, _, wid = director
    r.proposal["decisions"] = [{"id": "d1", "dimension": "scope", "value": "No Java implementation",
        "source": "user_stated", "status": "established", "strength": "hard", "evidence": ["Explicit fixture request"], "supersedes": []}]
    s = command(director, "advance")
    ref = s["current_task"]["proposed"][0]
    command(director, "revise", feedback=feedback(ref))
    r.proposal["decisions"] = []
    failed = command(director, "advance")
    assert failed["current_task"]["state"] == "FAILED"
    assert "decision history" in failed["current_task"]["error"]["message"]
    packet = json.loads(r.calls[1][0].input_packet)
    assert packet["local_working"]["previous_proposal"]["decisions"][0]["id"] == "d1"
    assert r.calls[1][1] == "thread-1"
    assert c.repo(c.store.load(wid)).get(ref)["payload"]["decisions"][0]["id"] == "d1"


def test_dropped_project_constraint_is_rejected(director):
    _, r, _, _ = director
    r.proposal["constraints"] = []
    s = command(director, "advance")
    assert s["current_task"]["state"] == "FAILED"
    assert "explicit project constraints" in s["current_task"]["error"]["message"]
    assert s["stages"]["intent"]["approved"] == []


def test_valid_revision_accepts_new_version_without_storyboard(director):
    c, r, _, wid = director
    s = command(director, "advance")
    old = s["current_task"]["proposed"][0]
    command(director, "revise", feedback=feedback(old))
    r.proposal["message"] = "Use ordering to justify elimination"
    s = command(director, "advance")
    new = s["current_task"]["proposed"][0]
    assert new["revision"] > old["revision"] and r.calls[1][1] == "thread-1"
    assert "brief" not in c.repo(c.store.load(wid)).get(new)["payload"]
    approve(director)


def test_mode_change_resets_thread_and_repins_all_profiles(director):
    c, r, _, wid = director
    r.context_next = True
    command(director, "advance")
    old = deepcopy(c.store.load(wid)["skill_bindings"])
    command(director, "set-mode", mode="flexible")
    command(director, "supply-context", answers=[{"id": "q1", "answer": "Arrays"}])
    command(director, "advance")
    assert r.calls[1][1] is None
    assert c.store.load(wid)["skill_bindings"] != old
    assert json.loads(r.calls[1][0].input_packet)["effective_mode"] == "flexible"


def test_legacy_workflow_remains_legacy_and_start_identity_is_pinned(tmp_path):
    c = WorkflowController(tmp_path / "store", runner=DirectorRunner(tmp_path))
    p = project(tmp_path)
    s = c.start(p, model="fixture-model", command_id="start")
    state = c.store.load(s["workflow_id"])
    assert state["schema_version"] == 2 and "contract_set" not in state
    assert "phase" not in next(iter(state["tasks"].values()))
    new = project2(tmp_path)
    with pytest.raises(WorkflowError, match="reused"):
        c.start(new, model="fixture-model", command_id="start", contract_set="specialization-v1")


def test_invalid_specialization_state_does_not_fall_back(director):
    c, _, _, wid = director
    path = c.store.directory(wid) / "state.json"
    state = read_json(path)
    state["tasks"]["intent-1"]["phase"] = "visual"
    write_json(path, state)
    with pytest.raises(WorkflowError, match="pinned role"):
        WorkflowStore(c.store.root).load(wid)


def test_cli_start_selects_director_contracts_explicitly(tmp_path, capsys):
    from manim_studio.cli import main
    request = tmp_path / "request.json"
    request.write_text(json.dumps(project2(tmp_path)), encoding="utf-8")
    assert main(["workflow", "start", "--project", str(tmp_path), "--store", str(tmp_path / "store"),
                 "--request-file", str(request), "--mode", "guided", "--model", "fixture-model",
                 "--contract-set", "specialization-v1", "--command-id", "cli-start", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)["data"]
    assert result["contract_set"] == "specialization-v1"
    assert result["current_task"]["phase"] == "intent"
    assert result["current_task"]["attempts"] == []
    assert result["research"]["enabled_by_workflow"] is False


def test_changed_director_profile_cannot_resume_pinned_thread(director, monkeypatch):
    import manim_studio.workflow_v2.controller as module
    _, r, _, _ = director
    r.context_next = True
    command(director, "advance")
    command(director, "supply-context", answers=[{"id": "q1", "answer": "Arrays"}])
    original = module.binding
    def changed(*args, **kwargs):
        result = original(*args, **kwargs)
        result["fingerprint"] = "0" * 64
        return result
    monkeypatch.setattr(module, "binding", changed)
    with pytest.raises(WorkflowError, match="Pinned role skill changed"):
        command(director, "advance")
    assert len(r.calls) == 1


def test_approved_intent_can_be_reopened_without_discarding_old_artifact(director):
    c, r, _, wid = director
    old = command(director, "advance")["current_task"]["proposed"][0]
    approve(director)
    command(director, "revise", task_id="intent-1", feedback=feedback(old))
    r.proposal["scope"]["excludes"].append("Complexity proof")
    s = command(director, "advance")
    assert s["cursor"] == "intent" and r.calls[-1][1] == "thread-1"
    state = c.store.load(wid)
    assert state["stages"]["design"]["tasks"] == []
    assert state["stages"]["design"]["status"] == "STALE"
    assert c.repo(state).get(old)["payload_version"] == 2
    assert c.repo(state).get(old)["payload"]["scope"]["excludes"] == ["Full Java implementation"]
