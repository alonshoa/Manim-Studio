"""Designer phase/controller integration; fixtures are not teaching-quality evidence."""
from copy import deepcopy
import json

import pytest
from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.contracts import WorkflowError
from tests.test_workflow_director import DirectorRunner, feedback
from tests.test_workflow_specialization import project2, didactic, design2
from tests.test_workflow_v2 import command, approve


class DesignerRunner(DirectorRunner):
    def __init__(self, root):
        super().__init__(root)
        self.plan = didactic()
        self.visual = None
        self.escalate_next = False

    def submit(self, request, thread):
        handle = super().submit(request, thread)
        result = read_json(handle.directory / "result.json")
        packet = json.loads(request.input_packet)
        if result["outcome"] == "proposal" and request.role == "designer":
            if packet["phase"] == "didactic":
                result["proposal"] = deepcopy(self.plan)
            else:
                ref = next((a["ref"] for a in packet["task"] if a["kind"] == "didactic_plan"), None)
                result["proposal"] = deepcopy(self.visual) if self.visual else design2(ref)
                if ref is None:
                    result["proposal"]["didactic_exemption"] = "Standalone scoped demonstration"
                    result["proposal"]["scenes"][0]["didactic_stage_ids"] = []
            write_json(handle.directory / "result.json", result)
            self.records[handle.run_id]["result_hash"] = digest(result)
        if self.escalate_next and request.role == "designer":
            result = {"outcome": "needs_revision", "proposal": None,
                      "context_requests": [{"id": "audience", "scope": "intent", "reason": "Audience prerequisite must change",
                                            "information_type": "revision", "blocking": True}]}
            write_json(handle.directory / "result.json", result)
            self.records[handle.run_id]["result_hash"] = digest(result)
            self.escalate_next = False
        return handle


def harness(root, mode="guided", scope="lesson"):
    r = DesignerRunner(root)
    c = WorkflowController(root / "store", runner=r)
    p = project2(root)
    p.update(mode=mode, constraints=[], didactic_scope=scope)
    if scope == "not_applicable":
        p["project_kind"] = "creative"
    s = c.start(p, model="fixture", command_id="start", contract_set="specialization-v1")
    h = c, r, None, s["workflow_id"]
    command(h, "advance")
    approve(h)
    return h


@pytest.mark.parametrize("mode", ["guided", "flexible"])
def test_two_phase_design_walkthrough_and_human_approval(tmp_path, mode):
    h = harness(tmp_path, mode)
    c, r, _, wid = h
    s = command(h, "advance")
    if mode == "guided":
        assert s["current_task"]["phase"] == "didactic"
        assert s["current_task"]["state"] == "REVIEW_REQUIRED"
        s = approve(h)
    assert s["current_task"]["phase"] == "visual"
    state = c.store.load(wid)
    receipts = list(state["quality_acceptances"].values())
    assert len(receipts) == 1 and receipts[0]["actor"] == "orchestrator"
    human = [a for a in state["approvals"] if receipts[0]["ref"] in a["refs"]]
    assert bool(human) == (mode == "guided")
    s = command(h, "advance")
    assert s["current_task"]["state"] == "REVIEW_REQUIRED" and s["current_task"]["phase"] == "visual"
    assert r.calls[2][1] is None  # independent visual thread
    packet = json.loads(r.calls[2][0].input_packet)
    assert packet["local_working"]["previous_proposal"] is None
    assert {a["kind"] for a in packet["task"]} == {"intent", "didactic_plan"}
    assert len(packet["global"]["manifest"]["skills"]) == 2
    s = approve(h)
    assert s["cursor"] == "production" and s["capability_blocker"]["phase"] == "production"
    assert s["next_action"] == "plan-registration"
    state = c.store.load(wid)
    assert not state["stages"]["production"]["tasks"]
    assert not list(tmp_path.glob("scenes/*.py"))
    designs = [c.repo(state).get(ref) for ref in state["stages"]["design"]["approved"]]
    design = next(a for a in designs if a["kind"] == "design")
    assert design["payload"]["walkthrough"] and "source_path" not in design["payload"]["scenes"][0]
    assert state["editions"][state["current_edition"]]["assembly"]["graph"]["scenes"]
    with pytest.raises(WorkflowError, match="rollback awaits"):
        command(h, "rollback-plan", edition_id=state["current_edition"])


def test_not_ready_blocks_visual_then_local_repair_resumes(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    r.plan["gate"]["status"] = "NOT_READY"
    r.plan["gate"]["checks"]["purpose"].update(passed=False, broken_link="No need to learn this", evidence=[])
    s = command(h, "advance")
    assert s["current_task"]["phase"] == "didactic" and "approve" not in s["allowed_actions"]
    with pytest.raises(WorkflowError):
        approve(h)
    ref = s["current_task"]["proposed"][0]
    command(h, "revise", feedback=feedback(ref))
    r.plan = didactic()
    s = command(h, "advance")
    assert r.calls[-1][1] == "thread-2"
    assert s["current_task"]["phase"] == "visual"
    assert c.repo(c.store.load(wid)).get(ref)["payload"]["gate"]["status"] == "NOT_READY"


@pytest.mark.parametrize("scope", ["demo", "not_applicable"])
def test_nonlesson_skips_full_didactics(tmp_path, scope):
    h = harness(tmp_path, scope=scope)
    assert h[0].status(h[3])["current_task"]["phase"] == "visual"
    s = command(h, "advance")
    assert s["current_task"]["state"] == "REVIEW_REQUIRED"
    assert len(json.loads(h[1].calls[-1][0].input_packet)["global"]["manifest"]["skills"]) == 1
    approve(h)


def test_visual_revision_retains_accepted_didactics(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    command(h, "advance")
    s = command(h, "advance")
    ref = s["current_task"]["proposed"][0]
    before = deepcopy(c.store.load(wid)["quality_acceptances"])
    command(h, "revise", feedback=feedback(ref))
    s = command(h, "advance")
    assert s["current_task"]["state"] == "REVIEW_REQUIRED"
    assert r.calls[-1][1] == "thread-3"
    assert c.store.load(wid)["quality_acceptances"] == before
    approve(h)


def test_tampered_quality_receipt_cannot_authorize_visual(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    command(h, "advance")
    state = c.store.load(wid)
    state["quality_acceptances"] = {}
    c.store.save(state)
    with pytest.raises(WorkflowError, match="quality acceptance"):
        command(h, "advance")
    assert len(r.calls) == 2


def test_unknown_objectives_fail_before_visual(tmp_path):
    h = harness(tmp_path, "flexible")
    h[1].plan["stages"][0]["objective_ids"] = ["invented"]
    h[1].plan["transfer"][0]["objective_ids"] = ["invented"]
    s = command(h, "advance")
    assert s["current_task"]["state"] == "FAILED"
    assert "approved objectives" in s["current_task"]["error"]["message"]


def test_multiple_logical_scenes_and_walkthrough_need_no_registered_targets(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    s = command(h, "advance")
    state = c.store.load(wid)
    ref = next(ref for ref in s["current_task"]["dependencies"] if c.repo(state).get(ref)["kind"] == "didactic_plan")
    d = design2(ref)
    second = deepcopy(d["scenes"][0])
    second.update(scene_id="transfer")
    second["continuity"]["depends_on_scenes"] = ["smoke"]
    d["scenes"].append(second)
    d["objectives_coverage"][0]["scene_ids"].append("transfer")
    d["walkthrough"].append({**d["walkthrough"][0], "scene_id": "transfer"})
    r.visual = d
    s = command(h, "advance")
    assert s["current_task"]["state"] == "REVIEW_REQUIRED"
    approve(h)
    state = c.store.load(wid)
    graph = state["editions"][state["current_edition"]]["assembly"]["graph"]
    assert graph["consumers"]["transfer"] == ["smoke"]
    assert graph["consumers"]["smoke"] == []  # missing paths must not couple all scenes
    assert not state["stages"]["production"]["tasks"]


def test_guided_mode_requires_human_review_of_previously_automatic_plan(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    command(h, "advance")
    s = command(h, "set-mode", mode="guided")
    assert s["current_task"]["phase"] == "didactic" and s["current_task"]["state"] == "REVIEW_REQUIRED"
    assert len(r.calls) == 2
    s = approve(h)
    assert s["current_task"]["phase"] == "visual"
    command(h, "advance")
    assert r.calls[-1][1] is None


def test_designer_context_request_resumes_its_own_thread_after_restart(tmp_path):
    h = harness(tmp_path)
    c, r, _, wid = h
    r.context_next = True
    s = command(h, "advance")
    assert s["current_task"]["state"] == "WAITING_CONTEXT"
    h = WorkflowController(c.store.root, runner=r), r, None, wid
    command(h, "supply-context", answers=[{"id": "q1", "answer": "The supplied prior lesson establishes arrays"}])
    command(h, "advance")
    assert r.calls[-1][1] == "thread-2"
    assert json.loads(r.calls[-1][0].input_packet)["phase"] == "didactic"


def test_didactic_revision_after_visual_approval_invalidates_downstream(tmp_path):
    h = harness(tmp_path, "flexible")
    c, r, _, wid = h
    command(h, "advance")
    command(h, "advance")
    approve(h)
    state = c.store.load(wid)
    task = next(t for t in state["tasks"].values() if t.get("phase") == "didactic")
    old_ref = task["proposed"][0]
    command(h, "revise", task_id=task["task_id"], feedback=feedback(old_ref))
    r.plan["purpose"] = "Clarify the opening need before any reveal"
    s = command(h, "advance")
    assert s["cursor"] == "design" and s["current_task"]["phase"] == "visual"
    assert s["current_task"]["thread_ref"] is None
    assert c.store.load(wid)["approved_refs"].get(old_ref["artifact_id"]) != old_ref


def test_designer_escalates_intent_change_without_mutating_approved_intent(tmp_path):
    h = harness(tmp_path)
    c, r, _, wid = h
    original = deepcopy(c.store.load(wid)["stages"]["intent"]["approved"])
    r.escalate_next = True
    s = command(h, "advance")
    assert s["current_task"]["state"] == "BLOCKED"
    assert any(case["state"] == "ROUTE_REQUIRED" for case in s["cases"].values())
    assert c.store.load(wid)["stages"]["intent"]["approved"] == original
    assert all(t.get("phase") != "visual" for t in c.store.load(wid)["tasks"].values())


def test_failed_didactic_output_resumes_with_service_diagnostic(tmp_path):
    h=harness(tmp_path,'flexible')
    c,r,_,wid=h
    r.plan['transfer']=[]
    s=command(h,'advance')
    assert s['current_task']['state']=='FAILED'
    thread=s['current_task']['thread_ref']
    assert 'missing: o1' in s['current_task']['error']['message']
    r.plan=didactic()
    command(h,'continue-task')
    s=command(h,'advance')
    assert s['current_task']['phase']=='visual'
    assert r.calls[-1][1]==thread
    packet=json.loads(r.calls[-1][0].input_packet)
    assert packet['local_working']['diagnostics'][-1]['criterion_id']=='invalid_contract'
    assert 'missing: o1' in packet['local_working']['diagnostics'][-1]['message']
    assert packet['local_working']['feedback']==[]
