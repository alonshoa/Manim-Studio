"""Behavioral checks for joint #41/#43 contracts and independent evidence."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import zipfile

import pytest

from tests.test_workflow_v2 import (BASE, SOURCE, ScriptedRunner, brief, candidate, check, design,
                              intent, project, scene)
from manim_studio.agents.store import digest, write_json
from manim_studio.workflow_v2.context import source_snapshot
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.dependencies import closure, compare
from manim_studio.research import ResearchLog
from manim_studio.research_sessions import ResearchSessions
from manim_studio.research_workflow import WorkflowResearch, summarize_workflow
from manim_studio.research_integrity import snapshot, check as integrity_check
from manim_studio.research_export import write_package, verify_export, restore_export


def multi_design():
    payload = design()
    other = deepcopy(scene())
    other.update(scene_id="other", target="demo/other", class_name="OtherScene", source_path="scenes/other.py")
    payload["scenes"].append(other)
    return payload


class MultiProduction:
    def __init__(self, root):
        self.root, self.applies, self.previews = root, [], []

    def entry(self, target):
        return SimpleNamespace(source_path=f"scenes/{target.split('/')[-1]}.py",
                               class_name="FixtureScene" if target == "demo/smoke" else "OtherScene")

    def source(self, target):
        return source_snapshot(self.root, self.entry(target).source_path)

    def prepare(self, payload, effect_id):
        return {"effect_id": effect_id, "target": payload["target"], "source_text": payload["source_text"],
                "base_checksum": payload["base_checksum"], "result_checksum": hashlib.sha256(payload["source_text"].encode()).hexdigest(),
                "preview": None}

    def preview(self, proposal):
        self.previews.append(proposal["target"])
        artifact = self.root / "builds" / proposal["effect_id"] / "preview.txt"
        artifact.parent.mkdir(parents=True, exist_ok=True)
        artifact.write_text(proposal["source_text"], encoding="utf-8")
        return {**proposal, "preview": {"build_id": proposal["effect_id"], "files": [
            {"path": str(artifact), "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}]}}

    def apply(self, proposal):
        self.applies.append(proposal["target"])
        current = self.source(proposal["target"])["sha256"]
        if current not in {proposal["base_checksum"], proposal["result_checksum"]}:
            raise WorkflowError("effect_uncertain", "External edit")
        (self.root / self.entry(proposal["target"]).source_path).write_text(proposal["source_text"], encoding="utf-8", newline="\n")
        return {"status": "applied"}


class MultiRunner(ScriptedRunner):
    def submit(self, request, thread):
        handle = super().submit(request, thread)
        if request.role == "designer":
            result = {"outcome": "proposal", "proposal": multi_design(), "context_requests": []}
        elif request.role == "creator":
            packet = json.loads(request.input_packet)
            spec = next(a["payload"] for a in packet["task"] if a["kind"] == "scene_task")
            value = candidate(self.root)
            value.update(scene_id=spec["scene_id"], target=spec["target"], source_path=spec["source_path"],
                         base_checksum=hashlib.sha256((self.root / spec["source_path"]).read_bytes()).hexdigest())
            if spec["scene_id"] == "other":
                value["source_text"] = value["source_text"].replace("FixtureScene", "OtherScene")
            result = {"outcome": "proposal", "proposal": value, "context_requests": []}
        else:
            return handle
        write_json(handle.directory / "result.json", result)
        self.records[handle.run_id]["result_hash"] = digest(result)
        return handle


class Harness:
    def __init__(self, root):
        self.root = root
        (root / "scenes").mkdir()
        (root / "catalog").mkdir()
        (root / "catalog/scenes.yaml").write_text("version: 1\nscenes:\n" + "".join(
            f"  - deck_id: demo\n    scene_id: {name}\n    source_path: scenes/{name}.py\n"
            f"    class_name: {cls}\n    base_scene_type: Scene\n    renderer: manim\n    language: en\n"
            for name, cls in (("smoke", "FixtureScene"), ("other", "OtherScene"))), encoding="utf-8")
        (root / "scenes/smoke.py").write_text(BASE, encoding="utf-8")
        (root / "scenes/other.py").write_text(BASE.replace("FixtureScene", "OtherScene"), encoding="utf-8")
        self.runner, self.production = MultiRunner(root), MultiProduction(root)
        self.controller = WorkflowController(root / ".manim-studio/workflow-v2", runner=self.runner, production=self.production)
        p = project(root)
        p["targets"].append("demo/other")
        self.wid = self.controller.start(p, model="fixture-model", command_id="start")["workflow_id"]
        self.counter = 0

    def status(self):
        return self.controller.status(self.wid)

    def command(self, action, **args):
        self.counter += 1
        return self.controller.command(self.wid, action, command_id=f"operation-{self.counter}",
                                       expected_generation=self.status()["generation"], **args)

    def approve(self, task_id=None):
        state = self.status()
        task = state["current_task"] if task_id is None else self.controller.store.load(self.wid)["tasks"][task_id]
        args = {"task_id": task["task_id"], "refs": task["proposed"]}
        if task["production"]:
            args["preview_hash"] = digest(task["production"]["preview"])
        return self.command("approve", **args)

    def complete(self):
        for stage in ("intent", "design"):
            result = self.command("advance")
            assert not result.get("last_error"), result.get("last_error")
            self.approve()
        for _ in range(2):
            self.command("advance")
            self.command("preview")
            self.approve()

    def feedback(self, ref=None, severity="blocking"):
        ref = ref or self.status()["current_task"]["proposed"][0]
        return {"id": f"feedback-{self.counter}", "actor": "user", "artifact": ref, "scope": "scene",
                "observation": "Visible issue", "requested_change": "Fix the issue", "severity": severity,
                "acceptance_criterion": "Issue is corrected"}

    def plan(self, stage, scene_ids=None, ref=None):
        result = self.command("submit-feedback", feedback=self.feedback(ref), case_id="case1")
        assert result["cases"]["case1"]["state"] == "ROUTE_REQUIRED"
        self.command("route-revision", case_id="case1", stage=stage, scene_ids=scene_ids or [], rework_kind="technical")
        result = self.command("plan-revision", case_id="case1")
        return result["cases"]["case1"]["plans"][-1]


@pytest.fixture
def h(tmp_path):
    return Harness(tmp_path)


def test_local_revision_preserves_other_scene_and_thread(h):
    h.complete()
    before = h.controller.store.load(h.wid)
    other = next(t for t in before["tasks"].values() if t["scene_ref"] and
                 h.controller.repo(before).get(t["scene_ref"])["payload"]["scene_id"] == "other")
    smoke = next(t for t in before["tasks"].values() if t["scene_ref"] and t is not other)
    plan = h.plan("production", ["smoke"], smoke["proposed"][0])
    assert plan["affected"] == ["smoke"]
    assert plan["unaffected"] == ["other"]
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    h.command("advance")
    assert h.runner.calls[-1][1] == smoke["thread_ref"]
    h.command("preview")
    h.approve()
    h.command("resolve-case", case_id="case1", outcome="accepted")
    after = h.controller.store.load(h.wid)
    assert after["tasks"][other["task_id"]] == other
    assert h.production.previews.count("demo/other") == 1
    assert len(h.runner.calls) == 5
    assert h.controller.delivery_manifest(h.wid)["edition_id"] == after["current_edition"]


def test_ambiguity_stale_plan_and_blocking_feedback(h):
    h.complete()
    before = h.controller.store.load(h.wid)
    h.command("submit-feedback", feedback=h.feedback(), case_id="case1")
    assert h.controller.store.load(h.wid)["approved_refs"] == before["approved_refs"]
    with pytest.raises(WorkflowError, match="blocking"):
        h.controller.delivery_manifest(h.wid)
    with pytest.raises(WorkflowError):
        h.command("plan-revision", case_id="case1")
    h.command("route-revision", case_id="case1", stage="production", scene_ids=["smoke"])
    plan = h.command("plan-revision", case_id="case1")["cases"]["case1"]["plans"][-1]
    h.command("set-mode", mode="guided")
    with pytest.raises(WorkflowError, match="exact current"):
        h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])


def test_design_change_reuses_unaffected_scene(h):
    h.complete()
    baseline = h.controller.store.load(h.wid)
    ref = next(r for r in baseline["stages"]["design"]["approved"] if h.controller.repo(baseline).get(r)["kind"] == "design")
    plan = h.plan("design", ["smoke"], ref)
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    value = multi_design()
    value["scenes"][0]["beats"][0]["voice_text"] = "Changed local explanation"
    h.command("import", payload=value)
    h.approve()
    state = h.controller.store.load(h.wid)
    active = [state["tasks"][tid] for tid in state["stages"]["production"]["tasks"]]
    assert len(active) == 2
    assert sorted(t["state"] for t in active) == ["APPROVED", "READY"]
    assert state["reuse_attestations"]
    h.command("advance")
    h.command("preview")
    h.approve()
    h.command("resolve-case", case_id="case1", outcome="accepted")
    h.controller.delivery_manifest(h.wid)
    assert h.production.previews.count("demo/other") == 1


def test_expanded_actual_impact_requires_another_plan(h):
    h.complete()
    plan = h.plan("design", ["smoke"])
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    value = multi_design()
    value["style"]["colors"] = ["BLUE"]
    result = h.command("import", payload=value)
    assert result["cases"]["case1"]["state"] == "IMPACT_REVIEW"
    with pytest.raises(WorkflowError, match="expanded actual"):
        h.approve()


def test_rollback_stages_restore_without_erasing_history(h):
    h.complete()
    original = h.status()["current_edition"]
    old_source = (h.root / "scenes/smoke.py").read_bytes()
    plan = h.plan("production", ["smoke"])
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    value = candidate(h.root)
    value["source_text"] += "\n# revision\n"
    h.command("import", payload=value)
    h.command("preview")
    h.approve()
    h.command("resolve-case", case_id="case1", outcome="accepted")
    plan = h.command("rollback-plan", edition_id=original)["rollback_plan"]
    result = h.command("rollback", plan_hash=plan["plan_hash"])
    assert (h.root / "scenes/smoke.py").read_bytes() != old_source
    case_id = next(k for k in result["cases"] if k.startswith("rollback-"))
    task = result["current_task"]
    assert task["state"] == "REVIEW_REQUIRED"
    h.command("preview", task_id=task["task_id"])
    h.approve(task["task_id"])
    h.command("resolve-case", case_id=case_id, outcome="accepted")
    assert (h.root / "scenes/smoke.py").read_bytes() == old_source
    assert len(h.controller.store.load(h.wid)["editions"]) > 4


def test_shared_dependencies_and_actual_diff():
    value = multi_design()
    value["scenes"][1]["continuity"]["depends_on_scenes"] = ["smoke"]
    assert closure(value, ["smoke"]) == ["other", "smoke"]
    other = deepcopy(value)
    other["scenes"][0]["beats"][0]["voice_text"] = "Changed"
    assert compare(value, other)["affected"] == ["other", "smoke"]


def bind_research(h, required=True):
    log = ResearchLog(h.root)
    log.configure(True, managed=True)
    sessions = ResearchSessions(h.root)
    session = sessions.dispatch("create", {"request_id": "create", "title": "Experiment", "topic": "Workflow"})
    result = h.command("research-bind", session_id=session["session_id"], session_revision=session["revision"],
                       consent=True, required=required)
    assert not result["research"].get("capture", {}).get("error"), result
    return log, sessions, session


def test_research_archive_is_standalone_and_usage_missing_is_explicit(h, tmp_path):
    log, sessions, session = bind_research(h)
    h.complete()
    state = h.status()
    assert state["research"]["capture"]["observations"] > 10
    with log.connection() as db:
        data = snapshot(log, db, session["session_id"])
    records = data["projections"]["workflow_records"]
    summary = summarize_workflow(records)
    assert summary["run_count"] == 4
    assert summary["coverage"] == "partial"
    report = integrity_check(data, h.root, deep=True)
    export = tmp_path / "evidence.zip"
    write_package(h.root, data, report, "export-test", "full", export, lambda *_: None)
    assert verify_export(export)["valid"]
    with zipfile.ZipFile(export) as z:
        assert json.loads(z.read("manifest.json"))["export_version"] == 2
        content = b"\n".join(z.read(n) for n in z.namelist() if n.startswith("content/"))
        assert b"Show a moving dot" in content
        assert SOURCE.encode() in content
        assert "שלוש".encode() not in content  # No unrelated local text was scanned.
    restored = restore_export(export, tmp_path / "restored")
    assert restored["valid"]
    metadata_export = tmp_path / "metadata.zip"
    write_package(h.root, data, report, "metadata-test", "metadata", metadata_export, lambda *_: None)
    assert verify_export(metadata_export)["valid"]


def test_pause_does_not_backfill_content(h):
    log, sessions, session = bind_research(h, required=False)
    h.command("advance")
    h.approve()
    current = sessions.get(session["session_id"])
    sessions.dispatch("pause", {"session_id": current["session_id"], "expected_revision": current["revision"], "request_id": "pause"})
    value = multi_design()
    value["brief"]["narration_and_text"] = "PRIVATE_PAUSED_MARKER"
    h.command("import", payload=value)
    current = sessions.get(session["session_id"])
    sessions.dispatch("resume", {"session_id": current["session_id"], "expected_revision": current["revision"], "request_id": "resume"})
    h.command("research-sync")
    with log.connection() as db:
        data = snapshot(log, db, current["session_id"])
        from manim_studio.research_integrity import content_chunks
        content = b"".join(b"".join(content_chunks(h.root, sha, desc)) for sha, desc in data["contents"].items())
    assert b"PRIVATE_PAUSED_MARKER" not in content


def test_research_off_creates_no_ledger(h):
    h.complete()
    assert not ResearchLog(h.root).database.exists()


def test_restart_and_command_replay_do_not_duplicate_revision(h):
    h.complete()
    plan = h.plan("production", ["smoke"])
    generation = h.status()["generation"]
    args = dict(case_id="case1", plan_hash=plan["plan_hash"])
    h.controller.command(h.wid, "approve-plan", command_id="approve-exact", expected_generation=generation, **args)
    restarted = WorkflowController(h.controller.store.root, runner=h.runner, production=h.production)
    first = restarted.command(h.wid, "approve-plan", command_id="approve-exact", expected_generation=generation, **args)
    second = restarted.command(h.wid, "approve-plan", command_id="approve-exact", expected_generation=generation, **args)
    assert first["cases"] == second["cases"]
    assert len(first["cases"]["case1"]["task_ids"]) == 1
    assert len(h.runner.calls) == 4


def test_intent_revision_blocks_delivery_and_requires_design(h):
    h.complete()
    state = h.controller.store.load(h.wid)
    ref = state["stages"]["intent"]["approved"][0]
    plan = h.plan("intent", ref=ref)
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    value = intent()
    value["message"] = "Understand addition as a change in position"
    h.command("import", payload=value)
    result = h.approve()
    assert result["cursor"] == "design"
    assert result["stages"]["production"]["status"] == "STALE"
    with pytest.raises(WorkflowError):
        h.controller.delivery_manifest(h.wid)


def test_unknown_local_dependencies_require_checksum_confirmation(h):
    h.command("advance")
    h.approve()
    value = multi_design()
    (h.root / "scenes/helper.py").write_text("VALUE = 1\n", encoding="utf-8")
    value["scenes"][0]["code_references"].append("scenes/helper.py")
    h.command("import", payload=value)
    h.approve()
    state = h.controller.store.load(h.wid)
    assert h.controller._unknown_dependencies(state)
    sha = hashlib.sha256((h.root / "scenes/helper.py").read_bytes()).hexdigest()
    h.command("confirm-dependencies", evidence={"smoke": {"scenes/helper.py": sha}})
    assert not h.controller._unknown_dependencies(h.controller.store.load(h.wid))


def test_managed_target_requires_explicit_context_and_release(h):
    from manim_studio.workflow_v2.delivery import guard, scope
    h.complete()
    with pytest.raises(WorkflowError, match="Managed target"):
        guard(h.root, "demo/smoke")
    state = h.controller.store.load(h.wid)
    with scope(h.controller, state, kind="render", manifest=h.controller.delivery_manifest(h.wid)):
        guard(h.root, "demo/smoke")
    h.command("release-management")
    guard(h.root, "demo/smoke")


def test_corrupt_edition_and_changed_preview_are_rejected(h):
    h.complete()
    state = h.controller.store.load(h.wid)
    edition = state["editions"][state["current_edition"]]
    edition["sources"]["scenes/smoke.py"]["text"] = "tampered"
    write_json(h.controller.store.directory(h.wid) / "state.json", state)
    with pytest.raises(WorkflowError, match="checksum"):
        h.status()


def test_usage_duplicates_conflicts_and_missing_stay_visible():
    sample = {"binding_id": "binding", "kind": "usage", "data": {"run_id": "one", "role": "creator",
        "scene_id": "smoke", "stage": "production", "case_id": "case", "usage": {
            "input_tokens": 100, "cached_input_tokens": 40, "uncached_input_tokens": 60,
            "output_tokens": 20, "reasoning_tokens": None}}}
    rows = [{"payload": sample}, {"payload": deepcopy(sample)}]
    summary = summarize_workflow(rows)
    assert summary["run_count"] == 1
    usage = summary["groups"][0]["usage"]
    assert usage["input_tokens"]["total"] == 100
    assert usage["reasoning_tokens"]["total"] is None
    conflict = deepcopy(sample)
    conflict["data"]["usage"]["input_tokens"] = 110
    summary = summarize_workflow(rows + [{"payload": conflict}])
    assert summary["groups"][0]["usage"]["input_tokens"]["total"] is None


def test_worker_observer_keeps_failed_output_without_hook(h, monkeypatch):
    from manim_studio.agents import RunRequest, ExecutionPolicy
    from manim_studio.agents.fake import FakeRunner
    from tests.test_agent_runner import SCHEMA
    # Probe creates only a disposable repository. Windows environment restores
    # can drop empty host GIT_CONFIG_VALUE_n entries while keeping their count;
    # this test exercises evidence capture, independently of that host config.
    monkeypatch.setenv("GIT_CONFIG_COUNT", "0")
    log, _, _ = bind_research(h, required=False)
    state = h.controller.store.load(h.wid)
    binding = state["research"]["binding"]
    research = WorkflowResearch(h.root)
    current = research.permit(binding["binding_id"])
    request = RunRequest(state["project_id"], "observed-task", "tester", json.dumps({"result": {"wrong": "VISIBLE_FAILED_OUTPUT"}}),
                         SCHEMA, ExecutionPolicy(model="offline-model", timeout_seconds=15), "observed-request")
    write_json(h.controller.store.root / "research-requests/observed-request.json", {
        "root": str(h.root), "binding": binding, "epoch": current["epoch"], "request_id": request.request_id,
        "request_hash": digest(request.to_dict()), "case_id": None, "scene_id": None, "stage": "intent"})
    runner = FakeRunner(h.controller.store.root)
    handle = runner.start(request)
    record = runner.wait(handle, 30)
    assert record["status"] == "FAILED"
    assert not record["research_capture"]["error"]
    assert record["research_capture"]["last_durable_sequence"] > 0
    with log.connection() as db:
        data = snapshot(log, db, binding["session_id"])
    from manim_studio.research_integrity import content_chunks
    raw = b"".join(b"".join(content_chunks(h.root, sha, descriptor)) for sha, descriptor in data["contents"].items())
    assert b"VISIBLE_FAILED_OUTPUT" in raw


def test_rpc_status_rejects_foreign_store_and_exposes_cases(h):
    from manim_studio.workflow_v2.rpc import dispatch
    params = {"workflow_id": h.wid, "store": str(h.controller.store.root)}
    assert dispatch(h.root, "workflow.status", params)["cases"] == {}
    with pytest.raises(WorkflowError, match="within"):
        dispatch(h.root, "workflow.status", {**params, "store": str(h.root.parent / "foreign")})


def test_run_crossing_collection_epoch_does_not_import_late_response(h):
    log, sessions, session = bind_research(h, required=False)
    h.runner.pending = True
    result = h.command("advance")
    run = result["current_task"]["attempts"][-1]["run_id"]
    current = sessions.get(session["session_id"])
    sessions.dispatch("pause", {"session_id": current["session_id"], "expected_revision": current["revision"], "request_id": "pause-run"})
    value = intent()
    value["message"] = "LATE_PRIVATE_RESPONSE"
    payload = {"outcome": "proposal", "proposal": value, "context_requests": []}
    write_json(h.runner.root / "runs" / run / "result.json", payload)
    h.runner.records[run].update(status="SUCCEEDED", result_hash=digest(payload))
    current = sessions.get(session["session_id"])
    sessions.dispatch("resume", {"session_id": current["session_id"], "expected_revision": current["revision"], "request_id": "resume-run"})
    h.status()
    with log.connection() as db:
        data = snapshot(log, db, current["session_id"])
    from manim_studio.research_integrity import content_chunks
    content = b"".join(b"".join(content_chunks(h.root, sha, desc)) for sha, desc in data["contents"].items())
    assert b"LATE_PRIVATE_RESPONSE" not in content


def test_asset_only_rollback_restores_bytes_and_publishes_new_edition(h):
    h.command("advance")
    h.approve()
    path = h.root / "shared.bin"
    path.write_bytes(b"original asset")
    value = multi_design()
    value["style"]["assets"] = [{"id": "shared", "path": "shared.bin", "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                    "description": "shared fixture asset"}]
    h.command("import", payload=value)
    h.approve()
    for _ in range(2):
        h.command("advance")
        h.command("preview")
        h.approve()
    original = h.status()["current_edition"]
    plan = h.plan("design")
    h.command("approve-plan", case_id="case1", plan_hash=plan["plan_hash"])
    path.write_bytes(b"replacement asset")
    value["style"]["assets"][0]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    h.command("import", payload=value)
    h.approve()
    for _ in range(2):
        h.command("advance")
        h.command("preview")
        h.approve()
    h.command("resolve-case", case_id="case1", outcome="accepted")
    plan = h.command("rollback-plan", edition_id=original)["rollback_plan"]
    result = h.command("rollback", plan_hash=plan["plan_hash"])
    assert not result["last_error"], result["last_error"]
    assert path.read_bytes() == b"original asset"
    case_id = next(k for k in result["cases"] if k.startswith("rollback-"))
    result = h.command("resolve-case", case_id=case_id, outcome="accepted")
    assert result["cases"][case_id]["outcome"] == "rolled_back"
    assert result["current_edition"] != original
    h.controller.delivery_manifest(h.wid)


def test_quality_and_scoped_time_export_redacts_free_text(h, tmp_path):
    log, _, session = bind_research(h, required=False)
    h.complete()
    h.command("quality-report", report={"report_id": "quality-one", "revision": 1, "scale_id": "clarity", "scale_version": 1,
        "value": 4, "ref": h.status()["current_task"]["proposed"][0], "note": "PRIVATE_QUALITY_NOTE"})
    from manim_studio.research_time import ResearchTiming
    ResearchTiming(h.root).dispatch("report", {"session_id": session["session_id"], "request_id": "human-report", "client_id": "human",
        "seconds": 12, "category": "authoring", "workflow_scope": {"workflow_id": h.wid, "stage": "production", "scene_id": "other"}})
    with log.connection() as db:
        data = snapshot(log, db, session["session_id"])
    report = integrity_check(data, h.root, deep=True)
    target = tmp_path / "metadata-quality.zip"
    write_package(h.root, data, report, "quality-export", "metadata", target, lambda *_: None)
    assert verify_export(target)["valid"]
    with zipfile.ZipFile(target) as z:
        raw = b"".join(z.read(n) for n in z.namelist())
        assert b"PRIVATE_QUALITY_NOTE" not in raw
        summary = json.loads(z.read("summaries/workflow.json"))
        assert summary["quality_reports"][0]["value"] == 4
        assert any(t["scope"].get("scene_id") == "other" for t in summary["human_time"] if isinstance(t["scope"], dict))


def test_delivery_effect_pins_edition_and_hashes_output(h, monkeypatch):
    from manim_studio.builds import BuildResult
    from manim_studio import builds
    from manim_studio.workflow_v2.delivery import CONTEXT
    h.complete()
    calls = []
    def local_render(root, entry, profile, **kwargs):
        assert CONTEXT.get()["kind"] == "render"
        calls.append(entry.scene_id)
        build = Path(root) / "builds" / "delivery-fixture"
        build.mkdir(parents=True)
        (build / "output.mp4").write_bytes(b"synthetic delivery artifact")
        return BuildResult("delivery-fixture", build, "demo/smoke", profile.name, "success", 0)
    monkeypatch.setattr(builds, "render_scene", local_render)
    result = h.command("delivery-render", target="demo/smoke")
    assert not result["last_error"], result["last_error"]
    effect = next(e for e in result["effects"].values() if e["kind"] == "delivery")
    assert effect["result"]["manifest"]["output_hashes"]["output.mp4"] == hashlib.sha256(b"synthetic delivery artifact").hexdigest()
    assert calls == ["smoke"]


def test_cli_routes_feedback_without_dispatching_model(h, tmp_path):
    import subprocess
    import sys
    h.complete()
    path = tmp_path / "feedback.json"
    write_json(path, {"case_id": "cli-case", "feedback": h.feedback()})
    generation = h.status()["generation"]
    result = subprocess.run([sys.executable, "-m", "manim_studio.cli", "workflow", "submit-feedback", h.wid,
        "--store", str(h.controller.store.root), "--data-file", str(path), "--command-id", "cli-feedback",
        "--expected-generation", str(generation), "--json"], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(result.stdout)
    assert payload["data"]["cases"]["cli-case"]["state"] == "ROUTE_REQUIRED"
    assert len(h.runner.calls) == 4
