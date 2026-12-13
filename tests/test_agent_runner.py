from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

from manim_studio.agents import ExecutionPolicy, RunRequest, RunnerError
from manim_studio.agents.codex_cli import build_command, child_environment
from manim_studio.agents.fake import FakeRunner
from manim_studio.agents.process_windows import alive, process_identity
from manim_studio.agents.store import digest, read_json, write_json
from manim_studio.agents.usage import normalize_usage


SCHEMA = {"type": "object", "properties": {"value": {"type": "string"}},
          "required": ["value"], "additionalProperties": False}


def request(name="one", **payload):
    return RunRequest("project", "task", "tester", json.dumps(payload or {"result": {"value": "שלום"}}),
                      SCHEMA, ExecutionPolicy(model="offline-model", timeout_seconds=15), name)


@pytest.fixture
def runner(tmp_path):
    return FakeRunner(tmp_path / "store עם רווחים")


def run(runner, req):
    handle = runner.start(req)
    record = runner.wait(handle, 30)
    return handle, record


def test_independent_threads_resume_after_fresh_harness_process(runner):
    a, ra = run(runner, request("a"))
    b, rb = run(runner, replace(request("b"), task_id="other"))
    assert ra["status"] == rb["status"] == "SUCCEEDED"
    assert ra["thread_id"] != rb["thread_id"]
    # New Python process, not merely a new runner object.
    program = """
import json,sys
from manim_studio.agents.fake import FakeRunner
from manim_studio.agents import RunRequest,ExecutionPolicy
r=FakeRunner(sys.argv[1]); old=r.status(sys.argv[2]); req=RunRequest('project',old['task_id'],'tester',json.dumps({'result':{'value':'resumed'}}),json.loads(sys.argv[3]),ExecutionPolicy(model='offline-model',timeout_seconds=15),'resume-'+old['task_id']); h=r.resume(req,old['thread_id']); print(json.dumps(r.wait(h,30)))
"""
    for handle, old in ((a, ra), (b, rb)):
        result = subprocess.run([sys.executable, "-c", program, str(runner.store.root), handle.run_id, json.dumps(SCHEMA)],
                                capture_output=True, text=True, env=child_environment(), timeout=40)
        assert result.returncode == 0, result.stderr
        resumed = json.loads(result.stdout)
        assert resumed["status"] == "SUCCEEDED"
        assert resumed["thread_id"] == old["thread_id"]
        assert resumed["run_id"] != old["run_id"]


def test_idempotence_ownership_and_artifact_checksum(runner):
    req = request()
    handle, record = run(runner, req)
    assert runner.start(req).run_id == handle.run_id
    with pytest.raises(RunnerError, match="different content"):
        runner.start(replace(req, input_packet="changed"))
    with pytest.raises(RunnerError) as error:
        runner.resume(replace(req, task_id="wrong", request_id="wrong"), record["thread_id"])
    assert error.value.code == "thread_mismatch"
    manifest = runner.store.publish(handle.run_id, artifact_id="selected")
    payload = runner.store.artifact("selected", 1, manifest["payload_hash"])
    assert payload == {"value": "שלום"}
    with pytest.raises(RunnerError):
        runner.store.publish(handle.run_id, artifact_id="selected")
    write_json(runner.store.root / "artifacts/selected/1/payload.json", {"value": "tampered"})
    with pytest.raises(RunnerError):
        runner.store.artifact("selected", 1, manifest["payload_hash"])


@pytest.mark.parametrize("payload,code", [
    ({"bad_stream": True}, "invalid_event_stream"),
    ({"bad_utf8": True}, "invalid_event_stream"),
    ({"result": {"wrong": 1}}, "invalid_output"),
    ({"failure": True}, "provider_failed"),
    ({"missing_terminal": True}, "provider_failed"),
    ({"exit_code": 2}, "provider_failed"),
    ({"tool": True}, "policy_unverified"),
])
def test_failures_never_publish_results(runner, payload, code):
    handle, record = run(runner, request(**payload))
    assert record["status"] == "FAILED"
    assert record["error"]["code"] == code
    assert not (handle.directory / "result.json").exists()
    with pytest.raises(RunnerError):
        runner.store.publish(handle.run_id, artifact_id="bad")


def test_large_stream_and_duplicate_usage(runner):
    handle, record = run(runner, request(result={"value": "ok"}, large_stderr=True, duplicate_usage=True))
    assert record["status"] == "SUCCEEDED"
    assert (handle.directory / "stderr.log").stat().st_size == 200000
    assert record["usage"]["input_tokens"] == 100
    assert record["usage"]["uncached_input_tokens"] == 60
    assert record["usage"]["reasoning_tokens"] is None


@pytest.mark.parametrize("cancel", [False, True])
def test_timeout_and_cancel_kill_grandchild_and_allow_status(runner, tmp_path, cancel):
    pid_file = tmp_path / "grandchild.pid"
    req = request(sleep=300, child_pid_file=str(pid_file))
    req = replace(req, policy=replace(req.policy, timeout_seconds=3 if not cancel else 15))
    handle = runner.start(req)
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(.05)
    assert pid_file.exists()
    identity = process_identity(int(pid_file.read_text()))
    assert alive(identity)
    with pytest.raises(RunnerError) as busy:
        runner.start(request("concurrent"))
    assert busy.value.code == "runner_busy"
    if cancel:
        runner.cancel(handle.run_id)
        runner.cancel(handle.run_id)
    record = runner.wait(handle, 20)
    assert record["status"] == ("CANCELLED" if cancel else "TIMED_OUT")
    assert not alive(identity)
    assert runner.cancel(handle.run_id)["status"] == record["status"]


def test_worker_death_kills_tree_and_reconciles_without_replay(runner, tmp_path):
    pid_file = tmp_path / "child.pid"
    handle = runner.start(request(sleep=300, child_pid_file=str(pid_file)))
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(.05)
    assert pid_file.exists()
    identity = process_identity(int(pid_file.read_text()))
    worker = runner._workers[handle.run_id]
    worker.kill()
    worker.wait(timeout=10)
    record = runner.status(handle.run_id)
    assert record["status"] == "INTERRUPTED"
    # Windows kill-on-close is the supported parent-death boundary.
    if os.name == "nt":
        deadline = time.monotonic() + 5
        while alive(identity) and time.monotonic() < deadline:
            time.sleep(.05)
        assert not alive(identity)
    else:
        # POSIX process groups support explicit cancel; parent-death isn't promised.
        import signal
        for event in (handle.directory / "events.jsonl").read_text().splitlines():
            assert json.loads(event)["type"] != "turn.completed"
        os.kill(identity["pid"], signal.SIGKILL)


def test_recovery_commits_durable_outcome(runner):
    handle, original = run(runner, request())
    with runner.store.lock():
        old = dict(original, status="RUNNING", worker={"pid": 99999999, "created": "absent"})
        runner.store.save(old)
    assert runner.status(handle.run_id)["status"] == "SUCCEEDED"
    assert runner.status(handle.run_id)["result_hash"] == original["result_hash"]


def test_resume_thread_mismatch(runner):
    _, original = run(runner, request())
    req = request("resume", mismatch=True, result={"value": "bad"})
    handle = runner.resume(req, original["thread_id"])
    assert runner.wait(handle, 30)["error"]["code"] == "thread_mismatch"


def test_command_policies_and_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "never-forward")
    monkeypatch.setenv("CODEX_THREAD_ID", "parent")
    monkeypatch.setenv("MANIM_STUDIO_RESEARCH_SESSION_ID", "private")
    env = child_environment()
    assert "OPENAI_API_KEY" not in env and "CODEX_THREAD_ID" not in env
    assert "MANIM_STUDIO_RESEARCH_SESSION_ID" not in env
    command = build_command("codex.exe", ExecutionPolicy(model="chosen"), tmp_path, tmp_path, "thread-uuid")
    assert command.index("--sandbox") < command.index("resume")
    assert "--last" not in command and "--ephemeral" not in command
    assert command[-2:] == ["thread-uuid", "-"]
    for policy in (ExecutionPolicy(model=""), ExecutionPolicy(model="x", sandbox="danger-full-access"),
                   ExecutionPolicy(model="x", retry_limit=1)):
        with pytest.raises(RunnerError):
            policy.validate()


def test_usage_cumulative_partial_and_unknown_semantics():
    event = {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 60,
                                                   "output_tokens": 30, "reasoning_output_tokens": 10}}
    usage = normalize_usage([event, event], complete=True, version="fixture")
    assert usage["input_tokens"] == 100 and usage["reasoning_tokens"] == 10
    assert usage["output_tokens"] == 30  # reasoning subset not added a second time
    cumulative = normalize_usage([event], complete=True, version="fixture", scope="thread",
                                 baseline={"input_tokens": 80, "cached_input_tokens": 50, "output_tokens": 20, "reasoning_tokens": 5})
    assert cumulative["input_tokens"] == 20 and cumulative["uncached_input_tokens"] == 10
    reset = normalize_usage([event], complete=False, version="fixture", scope="thread", baseline={"input_tokens": 200})
    assert reset["input_tokens"] is None and reset["coverage"] == "partial"
    unknown = normalize_usage([event, {**event, "usage": {"input_tokens": 200}}], complete=True, version="fixture")
    assert unknown["input_tokens"] is None
    assert normalize_usage([], complete=False, version="fixture")["input_tokens"] is None


def test_actual_policy_and_cumulative_usage_audit(tmp_path):
    from manim_studio.agents.audit import audit_run
    from manim_studio.agents.usage import account_usage
    sessions = tmp_path / "sessions/2026/12/13"
    sessions.mkdir(parents=True)
    thread = "test-thread"
    previous = {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 20, "reasoning_output_tokens": 5}
    total = {"input_tokens": 250, "cached_input_tokens": 140, "output_tokens": 50, "reasoning_output_tokens": 15}
    last = {"input_tokens": 150, "cached_input_tokens": 100, "output_tokens": 30, "reasoning_output_tokens": 10}
    policy = {"turn_id": "second", "approval_policy": "never", "sandbox_policy": {"type": "read-only"},
              "multi_agent_version": "disabled", "model": "test", "effort": "medium"}
    events = [{"type": "session_meta", "payload": {"model_provider": "openai"}},
              {"type": "turn_context", "payload": {**policy, "turn_id": "first"}},
              {"type": "response_item", "payload": {"role": "user", "content": [{"text": "first input"}]}},
              {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": previous, "last_token_usage": previous}}},
              {"type": "turn_context", "payload": policy},
              {"type": "response_item", "payload": {"role": "user", "content": [{"text": "second input"}]}},
              {"type": "event_msg", "payload": {"type": "token_count", "info": {"total_token_usage": total, "last_token_usage": last, "last_usage_includes_reasoning": True}}}]
    path = sessions / ("rollout-" + thread + ".jsonl")
    def save():
        path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")
    save()
    record = {"auth_home": str(tmp_path), "thread_id": thread, "client_version": "fixture",
              "policy": {"model": "test", "reasoning": "medium"}}
    record["audit"] = audit_run(record, "second input")
    assert record["audit"]["approval_policy"] == "never"
    usage = account_usage([{"type": "turn.completed", "usage": total}], record, complete=True)
    assert usage["input_tokens"] == 150 and usage["cached_input_tokens"] == 100
    assert usage["output_tokens"] == 30 and usage["reasoning_tokens"] == 10
    assert usage["provenance"]["scope"] == "thread"
    # A syntactically accepted CLI argument is not proof of actual policy.
    policy["approval_policy"] = "on-request"
    save()
    with pytest.raises(RunnerError) as error:
        audit_run(record, "second input")
    assert error.value.code == "policy_unverified"
    policy["approval_policy"] = "never"
    save()
    with pytest.raises(RunnerError):
        audit_run(record, "first input")  # An earlier input is not the current turn.


def test_synthetic_handoff_does_not_transfer_fake_history(runner):
    history_schema = {"type": "object", "properties": {"history": {"type": "array"}}, "required": ["history"]}
    req = replace(request("a", private="PRIVATE-A"), output_schema=history_schema)
    a, original = run(runner, req)
    b_req = replace(req, request_id="b", task_id="b", input_packet=json.dumps({"selected": "artifact-only", "private": "PRIVATE-B"}))
    b, second = run(runner, b_req)
    assert "PRIVATE-A" not in (b.directory / "result.json").read_text()
    resumed = runner.resume(replace(b_req, request_id="resume-b", input_packet='{"continue": true}'), second["thread_id"])
    assert runner.wait(resumed, 30)["status"] == "SUCCEEDED"
    history = read_json(resumed.directory / "result.json")["history"]
    assert history == [{"selected": "artifact-only", "private": "PRIVATE-B"}, {"continue": True}]


def test_invalid_schema_external_refs_and_path_ids_are_rejected(runner):
    for req in (replace(request(), task_id="../escape"),
                replace(request(), output_schema={"type": "invalid-type"}),
                replace(request(), output_schema={"$ref": "https://invalid.test/schema.json"})):
        with pytest.raises(RunnerError):
            runner.start(req)
    with pytest.raises(RunnerError) as error:
        runner.status("unknown")
    assert error.value.code == "run_not_found"
