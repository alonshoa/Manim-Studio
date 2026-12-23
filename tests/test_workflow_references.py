"""Issue 47. Offline integration, authoritative examples and policy boundaries."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.workflow_v2 import project_references as shared
from manim_studio.workflow_v2 import runtime_references as api
from manim_studio.workflow_v2.contracts import WorkflowError
from manim_studio.workflow_v2.controller import WorkflowController
from manim_studio.workflow_v2.dependencies import consumption, validate_consumption
from tests.test_workflow_creator import production, implement
from tests.test_workflow_v2 import command


def test_cards_are_scoped_and_examples_execute(tmp_path, monkeypatch):
    from manim import tempconfig

    def entry(base, language):
        return SimpleNamespace(base_scene_type=base, language=language)

    en = entry("StudioSlide", "en")
    style = {"rtl": False, "language": "en"}
    cold = api.runtime_cards({"demo/en": en}, style)
    assert [c["id"] for c in cold["cards"]] == ["core", "studio"]
    assert "HebrewSlide" not in str(cold)
    assert len(json.dumps(cold).encode()) <= 2048
    targets = {"demo/en": en, "demo/he": entry("HebrewSlide", "he"), "demo/plain": entry("Slide", "en")}
    cards = {c["id"]: c for c in api.runtime_cards(targets, style)["cards"]}
    assert cards["rtl"]["targets"] == ["demo/he"]
    assert cards["studio"]["targets"] == ["demo/en", "demo/he"]
    monkeypatch.chdir(tmp_path)
    with tempconfig({"write_to_movie": False, "disable_caching": True, "quality": "low_quality", "verbosity": "ERROR"}):
        for key, name in (("studio", "Checkpoints"), ("slide", "Steps"), ("rtl", "Greeting")):
            scope = {}
            exec(cards[key]["text"].split("Example:\n")[-1], scope)
            scene = scope[name]()
            scene.construct()
            if key == "studio":
                assert [b.id for b in scene._manim_studio_beats] == ["intro", "detail"]
            if key != "rtl":
                assert len(scene._slides) == 1
    monkeypatch.setattr(api, "runtime_identity", lambda: {})
    with pytest.raises(WorkflowError, match="matching Studio"):
        api.runtime_cards(targets, style)


def test_reuse_once_after_restart_with_local_answer_isolation(tmp_path, monkeypatch):
    h = production(tmp_path)
    controller, runner, adapter, wid = h
    source = tmp_path / "shared/helpers.py"
    source.parent.mkdir()
    source.write_text("SECRET = 1\ndef accent():\n    return 'blue'\n", encoding="utf-8")
    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
    policy_path = tmp_path / ".manim-studio/creator-references.json"
    rule = {"targets": ["demo/smoke", "demo/transfer"], "version": "1",
            "path": "shared/helpers.py", "selector": "accent"}
    policy = {"instance": str(uuid4()), "rules": {"accent": rule}}
    write_json(policy_path, policy)
    submit = runner.submit
    requests = []

    def ask_if_missing(request, thread):
        packet = json.loads(request.input_packet)
        refs = packet["references"]
        assert "self.beat(" in str(refs["runtime"]) and "HebrewSlide" not in str(refs)
        handle = submit(request, thread)
        if not refs["project"]:
            requests.append(request.task_id)
            result = {"outcome": "needs_context", "proposal": None, "context_requests": [{
                "id": "q1", "information_type": "shared_helper", "scope": "accent",
                "blocking": True, "reason": "Palette helper"}]}
            write_json(handle.directory / "result.json", result)
            runner.records[handle.run_id]["result_hash"] = digest(result)
        return handle

    monkeypatch.setattr(runner, "submit", ask_if_missing)
    assert command(h, "advance")["next_action"] == "supply-context"
    answers = [{"id": "q1", "answer": "private task note"}]
    with pytest.raises(WorkflowError, match="accent"):
        command(h, "supply-context", answers=answers, share_refs=[{"id": "q1", "sha256": "0"*64}])
    command(h, "supply-context", answers=answers, share_refs=[{"id": "q1", "sha256": checksum}])
    implement(h)
    restarted = WorkflowController(controller.store.root, runner=runner, production=adapter)
    implement((restarted, runner, adapter, wid))
    assert len(requests) == 1
    last, thread = runner.calls[-1]
    assert thread is None and "private task note" not in last.input_packet and "SECRET" not in last.input_packet
    refs = json.loads(last.input_packet)["references"]
    assert [r["text"] for r in refs["project"]] == ["def accent():\n    return 'blue'"]
    proof = consumption([], [], refs)
    assert validate_consumption(proof, [], [], refs)
    with pytest.raises(WorkflowError):
        validate_consumption(proof, [], [], {**refs, "project": []})
    state = restarted.store.load(wid)
    store = restarted.store
    assert shared.resolve(store, dict(state, workflow_id="another"), {"demo/smoke"})
    assert not shared.resolve(store, dict(state, project_id="other"), {"demo/smoke"})
    assert not shared.resolve(store, state, {"demo/smoke", "demo/denied"})
    source.write_text("def accent(): return 'red'", encoding="utf-8")
    assert not shared.resolve(store, state, {"demo/smoke"})
    source.write_text("SECRET = 1\ndef accent():\n    return 'blue'\n", encoding="utf-8")
    for changed in ({"version": "2"}, {"targets": ["demo/smoke"]}):
        write_json(policy_path, {**policy, "rules": {"accent": {**rule, **changed}}})
        assert not shared.resolve(store, state, {"demo/smoke"})
    policy_path.unlink()
    assert not shared.resolve(store, state, {"demo/smoke"})


@pytest.mark.parametrize("path", ["../outside", "shared/../scenes/a.py", "shared/.env", "C:/escape", "scenes/a.py"])
def test_private_paths_blocked(tmp_path, path):
    with pytest.raises(WorkflowError, match="dedicated file"):
        shared._snapshot({"root": str(tmp_path), "path": path})


def test_workflow_only_asset_and_uncommitted_pointer(tmp_path, monkeypatch):
    """A crash after writing the index must never publish an uncommitted grant."""
    from manim_studio.workflow_v2.store import WorkflowStore

    store = WorkflowStore(tmp_path / "store")
    state = {"project_root": str(tmp_path), "project_id": "local", "workflow_id": "first",
             "policy": {}, "policy_version": 1, "commands": {"grant": {}}}
    asset = tmp_path / "shared/logo.png"
    asset.parent.mkdir()
    asset.write_bytes(b"fixture-bytes")
    policy = {"instance": str(uuid4()), "rules": {"logo": {
        "scope": "workflow", "version": "1", "targets": ["demo/a"],
        "path": "shared/logo.png", "selector": "asset"}}}
    write_json(tmp_path / ".manim-studio/creator-references.json", policy)
    request = {"id": "logo-request", "scope": "logo", "information_type": "shared_helper"}
    task = {"role": "creator", "task_id": "one", "context_requests": [request]}
    targets = {"demo/a"}
    args = [{"id": request["id"], "sha256": hashlib.sha256(asset.read_bytes()).hexdigest()}]
    records = shared.prepare(store, state, task, targets, args, "grant")

    def crash(_):
        raise OSError("simulated crash")

    monkeypatch.setattr(store, "save", crash)
    with pytest.raises(OSError, match="simulated crash"):
        shared.publish(store, state, records, "grant")
    assert not shared.resolve(store, state, targets)
    monkeypatch.setattr(store, "save", lambda s: write_json(store.directory("first") / "state.json", s))
    shared.publish(store, state, records, "grant")
    refs = shared.resolve(store, state, targets)
    assert len(refs) == 1 and "fixture-bytes" not in str(refs)
    assert not shared.resolve(store, {**state, "workflow_id": "second"}, targets)
    assert not shared.resolve(store, {**state, "policy_version": 2}, targets)
    assert not shared.resolve(store, {**state, "project_root": str(tmp_path / "other")}, targets)


def test_repeated_or_ambiguous_requests_do_not_auto_retry(tmp_path, monkeypatch):
    controller = WorkflowController(tmp_path)
    ref = {"id": "accent", "text": "excerpt"}
    question = {"scope": "accent", "information_type": "shared_helper", "blocking": True, "id": "one"}
    task = {"stage": "production", "role": "creator", "attempts": [{"effect_id": "run"}]}
    sent = {"project": []}
    state = {"stages": {"production": {}}, "effects": {"run": {"consumption": {"references": sent}}}}
    monkeypatch.setattr(controller, "_deps", lambda *_: None)
    monkeypatch.setattr(controller, "_targets", lambda *_: {"demo/a"})
    monkeypatch.setattr(shared, "resolve", lambda *_: [ref])

    def request(q):
        controller._import(state, task, {"outcome": "needs_context", "context_requests": [q]}, actor="agent")
        return task["state"]

    assert request({**question, "information_type": "other"}) == "WAITING_CONTEXT"
    assert request(question) == "READY"
    sent["project"].append({"fingerprint": digest(ref)})
    assert request({**question, "id": "another"}) == "WAITING_CONTEXT"


def test_new_project_can_propose_checkpoints_without_discovery(tmp_path, monkeypatch):
    """Build a candidate from the actual installed example on the first call."""
    h = production(tmp_path)
    controller, runner, _, wid = h
    assert not (tmp_path / ".manim-studio/creator-references.json").exists()
    assert all("references" not in json.loads(r.input_packet) for r, _ in runner.calls)
    submit = runner.submit

    def use_example(request, thread):
        packet = json.loads(request.input_packet)
        cards = packet["references"]["runtime"]["cards"]
        assert [c["id"] for c in cards] == ["core", "studio"]
        assert not packet["references"]["project"]
        example = cards[1]["text"].split("Example:\n")[1]
        scene = next(a["payload"] for a in packet["task"] if a["kind"] == "scene_task")
        handle = submit(request, thread)
        result = read_json(handle.directory / "result.json")
        result["proposal"]["source_text"] = example.replace("Checkpoints", scene["class_name"])
        write_json(handle.directory / "result.json", result)
        runner.records[handle.run_id]["result_hash"] = digest(result)
        return handle

    monkeypatch.setattr(runner, "submit", use_example)
    task = command(h, "advance")["current_task"]
    assert task["state"] == "REVIEW_REQUIRED"
    assert len(task["attempts"]) == 1 and not task["context_requests"]
    source = controller.repo(controller.store.load(wid)).get(task["proposed"][0])["payload"]["source_text"]
    assert source.count("self.beat(") == 2


def test_shared_document_cannot_follow_link(tmp_path):
    directory = tmp_path / "shared"
    directory.mkdir()
    (tmp_path / "private.md").write_text("local", encoding="utf-8")
    try:
        (directory / "safe.md").symlink_to(tmp_path / "private.md")
    except OSError:
        pytest.skip("Local account cannot create symlinks")
    with pytest.raises(WorkflowError):
        shared._snapshot({"root": str(tmp_path), "path": "shared/safe.md", "selector": "document"})
