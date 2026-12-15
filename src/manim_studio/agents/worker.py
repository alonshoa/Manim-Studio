from __future__ import annotations

import json
import queue
import sys
import threading
import time
from pathlib import Path

from jsonschema import Draft202012Validator

from .codex_cli import CONFIG, build_command, child_environment
from .contracts import ExecutionPolicy, RunnerError
from .process_windows import ProcessTree
from .store import RunStore, digest, now, read_json, write_json
from .usage import account_usage
from .audit import audit_run


def locked(store, action):
    for _ in range(100):
        try:
            with store.lock():
                return action()
        except RunnerError as exc:
            if exc.code != "runner_busy":
                raise
            time.sleep(.02)
    raise RuntimeError("Timed out acquiring metadata lock")


def execute(store: RunStore, run_id: str):
    record = locked(store, lambda: store.load(run_id))
    from manim_studio.research_workflow import RunObserver
    observer = RunObserver(store.root, record)
    directory = store.run_dir(run_id)
    request = read_json(directory / "request.json")
    policy = ExecutionPolicy(**request["policy"])
    policy.validate()
    events = []
    started = time.monotonic()
    tree = None
    terminal_seen = False
    failure = None
    exit_code = None
    threads = []
    try:
        if record["config_hash"] != digest(CONFIG):
            raise RunnerError("policy_unverified", "Adapter changed between submission and worker startup")
        record.update(status="RUNNING", started_at=now())
        locked(store, lambda: store.save(record))
        cwd = Path(record["cwd"])
        cwd.mkdir(parents=True, exist_ok=True)
        # A bare fixture boundary, containing neither earlier transcripts nor artifacts.
        import subprocess
        subprocess.run(["git", "init", "--quiet", str(cwd)], check=True, capture_output=True, timeout=15)
        command = build_command(record["client_command"], policy, directory, cwd, request["thread_ref"])
        write_json(directory / "command.json", command)
        tree = ProcessTree(command, cwd=cwd, env=child_environment())
        process = tree.process
        incoming = queue.Queue()

        def stdout_reader():
            try:
                while line := process.stdout.readline():
                    incoming.put(line)
            finally:
                incoming.put(None)

        def stderr_reader():
            with (directory / "stderr.log").open("wb") as log:
                while block := process.stderr.read(8192):
                    log.write(block)
                    log.flush()

        def input_writer():
            try:
                process.stdin.write(request["input_packet"].encode("utf-8"))
                process.stdin.close()  # Release gated launcher only after Job assignment.
            except (BrokenPipeError, OSError):
                pass

        for target in (stdout_reader, stderr_reader, input_writer):
            thread = threading.Thread(target=target, daemon=True)
            thread.start()
            threads.append(thread)
        eof = False
        with (directory / "events.jsonl").open("wb") as log:
            while not eof or process.poll() is None:
                if failure is None and (directory / "cancel.json").exists():
                    failure = ("cancelled", "Cancellation requested")
                    tree.stop()
                if failure is None and time.monotonic() - started > policy.timeout_seconds:
                    failure = ("timeout", "Invocation exceeded its timeout")
                    tree.stop()
                try:
                    line = incoming.get(timeout=.05)
                except queue.Empty:
                    continue
                if line is None:
                    eof = True
                    continue
                log.write(line)
                log.flush()
                observer.event(line)
                try:
                    event = json.loads(line.decode("utf-8"))
                    if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                        raise ValueError("Event must have a type")
                    events.append(event)
                    kind = event["type"]
                    if kind == "thread.started":
                        thread_id = event.get("thread_id")
                        if not isinstance(thread_id, str) or (record["thread_id"] and thread_id != record["thread_id"]):
                            failure = ("thread_mismatch", "Provider returned a different thread")
                        else:
                            record["thread_id"] = thread_id
                            def bind():
                                path = store.thread_path(thread_id)
                                if path.exists():
                                    previous = read_json(path)
                                    if not request["thread_ref"] or any(previous[k] != record[k] for k in ("project_id", "task_id", "role", "auth_home")):
                                        raise RunnerError("thread_mismatch", "Provider reused an unrelated thread")
                                write_json(path, {key: record[key] for key in ("thread_id", "project_id", "task_id", "role", "policy_hash", "config_hash", "auth_home", "cwd")})
                                store.save(record)
                            locked(store, bind)
                    elif kind in {"turn.failed", "error"}:
                        failure = failure or ("provider_failed", "Codex reported failure; see raw events")
                    elif kind == "turn.completed":
                        terminal_seen = True
                    elif kind.startswith("item."):
                        item = event.get("item", {})
                        if item.get("type") not in {"agent_message", "reasoning"}:
                            failure = failure or ("policy_unverified", "Tool use occurred in the no-tools PoC; inspect events")
                    if failure:
                        tree.stop()
                except (UnicodeError, ValueError, RunnerError) as exc:
                    failure = failure or (getattr(exc, "code", "invalid_event_stream"), str(exc))
                    tree.stop()
            exit_code = process.wait(timeout=10)
        for thread in threads:
            thread.join(timeout=5)
        if failure is None and (exit_code != 0 or not terminal_seen or not record["thread_id"]):
            failure = ("provider_failed", "Exit status, terminal event or thread identity is missing")
        if failure is None:
            audit = {"verified": False, "source": "offline-fixture"} if record["offline_fixture"] else audit_run(record, request["input_packet"])
            write_json(directory / "audit.json", audit)
            record["audit"] = audit
            try:
                result = read_json(directory / "candidate-output.json")
                Draft202012Validator(request["output_schema"]).validate(result)
            except Exception as exc:
                failure = ("invalid_output", str(exc)[:1000])
            else:
                write_json(directory / "result.json", result)
                record["result_hash"] = digest(result)
    except Exception as exc:
        failure = (getattr(exc, "code", "spawn_failed"), str(exc)[:1000])
    finally:
        if tree:
            tree.stop()
            tree.process.wait(timeout=10)
            tree.close()
        usage = account_usage(events, record, complete=not failure)
        usage["wall_ms"] = round((time.monotonic() - started) * 1000)
        write_json(directory / "usage.json", usage)
        record.update(status={"timeout": "TIMED_OUT", "cancelled": "CANCELLED"}.get(failure[0], "FAILED") if failure else "SUCCEEDED",
                      finished_at=now(), exit_code=exit_code,
                      error={"code": failure[0], "message": failure[1]} if failure else None,
                      usage=usage)
        observer.finish(directory, record)
        # Recovery commits this outcome if the worker dies before run.json is replaced.
        write_json(directory / "outcome.json", {key: value for key, value in record.items() if key not in {"worker"}})
        locked(store, lambda: store.save(record))


if __name__ == "__main__":
    execute(RunStore(Path(sys.argv[1])), sys.argv[2])
