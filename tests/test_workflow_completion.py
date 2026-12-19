"""Failure boundaries and acceptance checks for joint revision/research completion."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.research_integrity import snapshot
from manim_studio.research_workflow import WorkflowResearch, summarize_workflow
from manim_studio.research_workflow_coverage import coverage
from manim_studio.workflow_v2 import delivery
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.dependencies import graph, consumption, validate_consumption
from tests.test_workflow_revisions_research import Harness, bind_research, multi_design


def row(kind, data, identity=None):
    return {"payload": {"kind": kind, "binding_id": "binding1", "data": data, "identity": identity or kind}}


def checkpoint(requests=()):
    return row("checkpoint", {"expected_requests": list(requests), "expected_events": [],
                              "generation": 3, "event_sequence": 0})


def test_missing_run_is_in_denominator_and_metadata_replays():
    from manim_studio.research_export import metadata
    request = {"request_id": "request1", "run_id": "run1", "phase": "registered", "role": "creator"}
    records = [checkpoint([request])]
    summary = summarize_workflow(records)
    assert summary["coverage"] == "partial"
    assert summary["run_count"] == 1
    assert summary["groups"][0]["usage"]["input_tokens"] == {
        "known_sum": 0, "known_count": 0, "missing_count": 1, "expected_count": 1, "total": None}
    assert summarize_workflow([{"payload": metadata(r["payload"])} for r in records]) == summary


def test_empty_unknown_and_proven_not_started():
    assert coverage([])["coverage"] == "unknown"
    assert coverage([checkpoint()])["dimensions"]["usage"] == "not_started"
    request = {"request_id": "cancelled", "phase": "not_dispatched"}
    assert summarize_workflow([checkpoint([request])])["run_count"] == 0


def test_lost_dispatch_handle_remains_expected_after_error():
    from manim_studio.research_workflow_coverage import control_manifest
    effect = {"binding_id": "binding1", "dispatch_started": True, "calling": False}
    state = {"workflow_id": "wf", "generation": 4, "events": [], "research": {},
        "tasks": {"task": {"task_id": "task", "role": "creator", "stage": "production",
                          "attempts": [{"effect_id": "req", "run_id": None, "consumed": False}]}}, "effects": {"req": effect}}
    point = control_manifest(state, {"binding_id": "binding1"})
    result = summarize_workflow([row("checkpoint", point)])
    assert result["run_count"] == 1
    assert result["capture_coverage"]["missing_usage"] == ["req"]
    assert result["coverage"] == "partial"


def test_stale_checkpoint_cannot_erase_terminal_usage_or_operator_gap():
    request = {"request_id": "req", "run_id": "run", "phase": "terminal", "role": "creator"}
    usage = {**request, "usage": {"input_tokens": 3, "cached_input_tokens": 1, "output_tokens": 2},
             "stream": {"last_sequence": 4, "last_durable_sequence": 3, "error": None}}
    records = [row("usage", usage), checkpoint([{**request, "run_id": None, "phase": "prepared"}])]
    result = coverage(records, bindings=[{"binding_id": "binding1", "operator_thread_id": "operator"}])
    assert result["expected_requests"] == 1
    assert not result["missing_usage"] and not result["pending_requests"]
    assert result["dimensions"]["operator"] == "unverified"
    assert result["stream_gaps"] == ["req"]


def test_sealed_delivery_after_pause_is_exact_and_unsealed_content_is_rejected(tmp_path):
    h = Harness(tmp_path)
    log, sessions, session = bind_research(h, required=False)
    state = h.controller.store.load(h.wid)
    binding = state["research"]["binding"]
    research = WorkflowResearch(tmp_path)
    permit = research.permit(binding["binding_id"])
    event = {"id": "event1", "sequence": 1, "actor": "user", "payload": {"text": "consented"}}
    seal = research.seal(binding["binding_id"], "event1", event, permit)
    sessions.dispatch("pause", {"session_id": session["session_id"], "expected_revision": session["revision"], "request_id": "pause1"})
    first = research.deliver_sealed(binding["binding_id"], seal, event)
    assert research.deliver_sealed(binding["binding_id"], seal, event) == first
    with pytest.raises(Exception, match="research_seal_mismatch"):
        research.deliver_sealed(binding["binding_id"], seal, {**event, "payload": {"text": "new"}})
    assert research.observe(binding["binding_id"], "late", "transition", event, permit=permit) is None
    with log.connection() as db:
        frozen = snapshot(log, db, session["session_id"])["workflow_boundaries"]
    h.command("submit-feedback", feedback={"id": "post-pause", "actor": "user", "artifact": state["project_ref"],
        "scope": "project", "observation": "private", "requested_change": "private", "severity": "normal", "acceptance_criterion": "private"})
    with log.connection() as db:
        assert snapshot(log, db, session["session_id"])["workflow_boundaries"] == frozen


def test_packet_selectors_match_actual_payload_and_reject_spoofing():
    ref = {"artifact_id": "intent", "revision": 1, "payload_hash": "a" * 64}
    artifacts = [{"ref": ref, "kind": "intent", "payload": {"objectives": [{"id": "all"}], "message": "shared"}}]
    manifest = consumption(artifacts, [])
    assert manifest["artifacts"][0]["selector"] == "objectives-and-message"
    assert validate_consumption(manifest, artifacts, []) == manifest
    changed = deepcopy(manifest)
    changed["artifacts"][0]["selector"] = "$.objectives[0]"
    with pytest.raises(WorkflowError, match="selectors"):
        validate_consumption(changed, artifacts, [])
    artifacts[0]["payload"]["message"] = "changed"
    with pytest.raises(WorkflowError):
        validate_consumption(manifest, artifacts, [])
    data = graph(multi_design())
    assert data["schema_version"] == 2
    assert {n["kind"] for n in data["nodes"]} >= {"scene", "style", "source", "objective"}
    assert any(e["confidence"] == "unknown" for e in data["edges"])


def test_command_outbox_survives_crash_before_sync_and_rejects_failed_seal(tmp_path, monkeypatch):
    from manim_studio.workflow_v2 import telemetry
    from manim_studio.research_jobs import ResearchJobs
    h = Harness(tmp_path)
    log, sessions, session = bind_research(h, required=False)
    state = h.controller.store.load(h.wid)
    feedback = {"id": "durable", "actor": "user", "artifact": state["project_ref"], "scope": "project",
        "observation": "saved", "requested_change": "review", "severity": "normal", "acceptance_criterion": "reviewed"}
    def unavailable(*_):
        raise OSError("disk full")
    with monkeypatch.context() as patch:
        patch.setattr(WorkflowResearch, "seal", unavailable)
        with pytest.raises(OSError, match="disk full"):
            h.command("submit-feedback", feedback=feedback, case_id="durable")
    assert "durable" not in h.controller.store.load(h.wid)["cases"]
    with monkeypatch.context() as patch:
        patch.setattr(telemetry, "sync", unavailable)
        h.command("submit-feedback", feedback=feedback, case_id="durable")
    committed = h.controller.store.load(h.wid)
    binding = committed["research"]["binding"]
    event = committed["events"][-1]
    bridge = WorkflowResearch(tmp_path)
    assert bridge.lookup(binding["binding_id"], event["id"]) is None
    sessions.dispatch("pause", {"session_id": session["session_id"], "expected_revision": session["revision"], "request_id": "pause-outbox"})
    job = ResearchJobs(tmp_path).dispatch("integrity", "check", {"session_id": session["session_id"], "request_id": "outbox-check"})
    assert job["status"] == "pending"
    assert bridge.lookup(binding["binding_id"], event["id"])["data"] == event
    assert not h.runner.calls
    # Unbinding replaces research state; committed events still prove the exact
    # seal association and permit repair of a closed binding without backfill.
    with log.connection() as db:
        db.execute("DELETE FROM workflow_records WHERE id=?", ("observation-" + digest([binding["binding_id"], event["id"]]),))
    bridge.close(binding["binding_id"])
    committed["research"] = {"enabled_by_workflow": False}
    bridge.reconcile_sealed(binding, committed)
    assert bridge.lookup(binding["binding_id"], event["id"])["data"] == event


@pytest.mark.parametrize('kind', ['usage', 'run-content'])
def test_conflicting_usage_is_retained_without_blocking_or_overwriting(tmp_path, kind):
    h = Harness(tmp_path)
    bind_research(h, required=False)
    binding = h.controller.store.load(h.wid)["research"]["binding"]
    bridge = WorkflowResearch(tmp_path)
    permit = bridge.permit(binding["binding_id"])
    first = bridge.observe(binding["binding_id"], "run:usage", kind,
                           {"run_id": "run", "status": "INTERRUPTED"}, permit=permit)
    second = bridge.observe(binding["binding_id"], "run:usage", kind,
                            {"run_id": "run", "status": "SUCCEEDED"}, permit=permit)
    assert first["event_id"] != second["event_id"]
    assert bridge.lookup(binding["binding_id"], "run:usage")["data"]["status"] == "INTERRUPTED"
    assert bridge.observe(binding["binding_id"], "run:usage", kind,
                          second["data"], permit=permit) == second


def test_growing_worker_output_retains_each_content_version(tmp_path):
    h = Harness(tmp_path)
    bind_research(h, required=False)
    binding = h.controller.store.load(h.wid)["research"]["binding"]
    bridge = WorkflowResearch(tmp_path)
    empty = bridge.content(binding, "run:output", "run-content", b"", links={"run_id": "run"})
    complete = bridge.content(binding, "run:output", "run-content", b"complete output", links={"run_id": "run"})
    for observation, raw in ((empty, b""), (complete, b"complete output")):
        content = observation["content"]
        assert bridge.archive._read_content(content["sha256"], content["size"]) == raw
    assert empty["content"]["artifact_id"] != complete["content"]["artifact_id"]
    assert bridge.content(binding, "run:output", "run-content", b"complete output", links={"run_id": "run"}) == complete
    with pytest.raises(Exception, match="workflow_observation_conflict"):
        bridge.content(binding, "run:output", "source", b"other kind")


def test_retained_usage_conflict_is_not_counted_as_known_usage(tmp_path):
    from manim_studio.research_workflow import summarize_workflow_v2
    h = Harness(tmp_path)
    bind_research(h, required=False)
    binding = h.controller.store.load(h.wid)["research"]["binding"]
    bridge = WorkflowResearch(tmp_path)
    permit = bridge.permit(binding["binding_id"])
    base = {"run_id": "run", "role": "creator", "stage": "production", "usage": {"input_tokens": 10}}
    first = bridge.observe(binding["binding_id"], "run:usage", "usage", base, permit=permit)
    second = bridge.observe(binding["binding_id"], "run:usage", "usage", {**base, "usage": {"input_tokens": 20}}, permit=permit)
    records = [{"payload": observation} for observation in (first, second)]
    summary = summarize_workflow_v2(records)
    assert summary["run_count"] == 1
    assert summary["groups"][0]["usage"]["input_tokens"]["total"] is None
    assert coverage(records)["usage_conflicts"] == ["run"]


def test_purged_association_is_never_revived_by_retry(tmp_path):
    from manim_studio.research_artifacts import ResearchArtifacts
    h = Harness(tmp_path)
    log, _, session = bind_research(h, required=False)
    binding = h.controller.store.load(h.wid)["research"]["binding"]
    bridge = WorkflowResearch(tmp_path)
    retained = bridge.content(binding, "source:one", "source", b"same bytes", links={"source_checksum": "a" * 64})
    second = bridge.content(binding, "source:two", "source", b"same bytes", links={"source_checksum": "a" * 64})
    assert retained["content"]["sha256"] == second["content"]["sha256"]
    assert retained["content"]["artifact_id"] != second["content"]["artifact_id"]
    artifacts = ResearchArtifacts(tmp_path)
    with log.connection() as db:
        stored = db.execute("SELECT payload,revision FROM research_artifacts WHERE id=?", (retained["content"]["artifact_id"],)).fetchone()
        artifact = json.loads(stored[0])
        revision = stored[1]
    artifacts.dispatch("purge", {"session_id": session["session_id"], "request_id": "purge-one",
        "artifact_id": artifact["artifact_id"], "expected_revision": revision})
    assert bridge.content(binding, "source:one", "source", b"same bytes", links={"source_checksum": "a" * 64})["content"]["status"] == "purged"
    assert bridge.lookup(binding["binding_id"], "source:two")["content"]["status"] == "retained"
    with pytest.raises(Exception, match="workflow_observation_conflict"):
        bridge.content(binding, "source:two", "source", b"different bytes", links={"source_checksum": "a" * 64})


def test_receipt_recovery_verifies_output_without_render(tmp_path):
    build = tmp_path / "builds" / "known"
    build.mkdir(parents=True)
    output = build / "video.mp4"
    output.write_bytes(b"known rendered output")
    import hashlib
    manifest = {"workflow_id": "wf", "edition_id": "edition1", "edition_hash": "a" * 64,
                "generation": 2, "sources": {}, "refs": {}, "assets": {}}
    effect = {"effect_id": "effect1", "edition_id": "edition1"}
    delivered = {**manifest, "effect_id": "effect1", "build_id": "known", "status": "success",
                 "output_hashes": {"video.mp4": hashlib.sha256(output.read_bytes()).hexdigest()}}
    result = {"manifest": delivered, "build": {"build_id": "known", "build_dir": str(build), "status": "success"}}
    controller = SimpleNamespace(store=SimpleNamespace(directory=lambda _: tmp_path / "store"),
        delivery_manifest=lambda *_: {**manifest, "generation": 4})
    state = {"workflow_id": "wf", "project_root": str(tmp_path)}
    write_json(build / "workflow-delivery.json", delivered)
    write_json(delivery.receipt_path(controller, state, effect), {"schema_version": 1, "checksum": digest(result), "result": result})
    assert delivery.recover(controller, state, effect) == result
    output.write_bytes(b"modified")
    with pytest.raises(WorkflowError, match="changed"):
        delivery.recover(controller, state, effect)


def test_rollback_rejects_external_config_even_when_changed_before_plan(tmp_path):
    h = Harness(tmp_path)
    h.complete()
    state = h.controller.store.load(h.wid)
    target = state["current_edition"]
    catalog = tmp_path / "catalog/scenes.yaml"
    catalog.write_text(catalog.read_text(encoding="utf-8") + "\n# external edit\n", encoding="utf-8")
    with pytest.raises(WorkflowError, match="asset/config"):
        h.command("rollback-plan", edition_id=target)


def test_controller_recovers_completed_delivery_without_second_render(tmp_path, monkeypatch):
    from manim_studio import builds
    h = Harness(tmp_path)
    h.complete()
    calls = []
    def render(root, entry, profile, **_):
        calls.append(entry.scene_id)
        build = tmp_path / "builds" / "completed"
        build.mkdir(parents=True)
        (build / "output.mp4").write_bytes(b"rendered once")
        return builds.BuildResult("completed", build, "demo/smoke", profile.name, "success", 0)
    monkeypatch.setattr(builds, "render_scene", render)
    original = delivery.perform
    def lose_ack(*args):
        original(*args)
        raise OSError("crash before workflow ack")
    with monkeypatch.context() as patch:
        patch.setattr(delivery, "perform", lose_ack)
        result = h.command("delivery-render", target="demo/smoke")
    effect = next(e for e in result["effects"].values() if e["kind"] == "delivery")
    assert effect["status"] == "uncertain"
    h.controller = __import__("manim_studio.workflow_v2.controller", fromlist=["WorkflowController"]).WorkflowController(
        h.controller.store.root, runner=h.runner, production=h.production)
    result = h.command("recover-effect", effect_id=effect["effect_id"])
    assert not result["last_error"], result["last_error"]
    assert result["effects"][effect["effect_id"]]["status"] == "applied"
    assert calls == ["smoke"]
