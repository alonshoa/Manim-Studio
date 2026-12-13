from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from jsonschema import Draft202012Validator, SchemaError, ValidationError

from .contracts import ExecutionPolicy, RunHandle, RunRequest, RunnerError, TERMINAL
from .process_windows import alive, process_identity
from .store import RunStore, digest, now, read_json, safe_id, write_json


CONFIG = {
    "approval_policy": '"never"', "sandbox_mode": '"read-only"',
    "model_provider": '"openai"', "forced_login_method": '"chatgpt"',
    "project_doc_max_bytes": "0", "web_search": '"disabled"',
    "features.hooks": "false", "features.memories": "false",
    "features.plugins": "false", "features.apps": "false",
    "features.shell_tool": "false", "features.unified_exec": "false",
    "features.view_image": "false", "features.multi_agent_v2": "false",
    "features.shell_snapshot": "false",
    "agents.enabled": "false", "mcp_servers": "{}",
}


def child_environment() -> dict[str, str]:
    # Retain existing credential location, never read or copy credential contents.
    excluded = {"OPENAI_API_KEY", "CODEX_API_KEY", "OPENAI_BASE_URL", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID",
                "CODEX_THREAD_ID", "CODEX_INTERNAL_ORIGINATOR_OVERRIDE"}
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in excluded and not key.upper().startswith("MANIM_STUDIO_RESEARCH")}
    source = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = source + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    env["PYTHONUTF8"] = "1"
    return env


def config_args(policy: ExecutionPolicy) -> list[str]:
    result = []
    for key, value in {**CONFIG, "model_reasoning_effort": json.dumps(policy.reasoning)}.items():
        result.extend(["-c", f"{key}={value}"])
    return result


def build_command(executable: str | list[str], policy: ExecutionPolicy, directory: Path,
                  cwd: Path, thread_ref: str | None) -> list[str]:
    prefix = [executable] if isinstance(executable, str) else executable
    command = [*prefix, "--ask-for-approval", "never", "exec", "--strict-config",
               "--sandbox", "read-only", "--cd", str(cwd), *config_args(policy)]
    if thread_ref:
        command.append("resume")
    command.extend(["--ignore-user-config", "--json", "--output-schema", str(directory / "schema.json"),
                    "--output-last-message", str(directory / "candidate-output.json"), "--model", policy.model])
    if thread_ref:
        command.append(thread_ref)
    command.append("-")
    return command


class CodexRunner:
    def __init__(self, root: Path | str):
        self.store = RunStore(root)
        self._workers: dict[str, subprocess.Popen] = {}

    def _client_command(self, policy: ExecutionPolicy) -> list[str]:
        executable = shutil.which(policy.executable)
        if not executable:
            raise RunnerError("client_missing", "Codex executable is not installed or not on PATH")
        executable = str(Path(executable).resolve())
        if Path(executable).suffix.lower() in {".bat", ".cmd", ".ps1"}:
            raise RunnerError("unsupported_client", "Use native codex.exe, not a shell wrapper")
        return [executable]

    def probe(self, policy: ExecutionPolicy) -> dict:
        policy.validate()
        prefix = self._client_command(policy)
        executable = prefix[0]
        # Never probe inside the user's project/config hierarchy.
        cwd = self.store.root / "probe-workspace"
        cwd.mkdir(exist_ok=True)
        subprocess.run(["git", "init", "--quiet", str(cwd)], check=True, capture_output=True, timeout=15)
        observations = {}
        for name, args in {"version": ["--version"], "auth": ["login", "status"],
                           "exec_help": ["exec", "--help"], "resume_help": ["exec", "resume", "--help"],
                           "config": ["exec", "--ignore-user-config", "--strict-config", *config_args(policy), "--help"]}.items():
            try:
                result = subprocess.run([*prefix, *args], cwd=cwd, env=child_environment(),
                                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise RunnerError("unsupported_client", f"Client probe failed: {name}") from exc
            observations[name] = {"returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
        if "Logged in using ChatGPT" not in (observations["auth"]["stdout"] + observations["auth"]["stderr"]):
            raise RunnerError("auth_required", "A working ChatGPT login is required; no API fallback is allowed")
        for flag in ("--json", "--output-schema", "--ignore-user-config"):
            if any(flag not in observations[key]["stdout"] for key in ("exec_help", "resume_help")):
                raise RunnerError("unsupported_client", f"Required capability missing: {flag}")
        if any(item["returncode"] for item in observations.values()):
            raise RunnerError("unsupported_client", "One or more client probes failed")
        report = {"schema_version": 1, "executable": executable, "client_command": prefix,
                  "version": observations["version"]["stdout"].strip(), "auth": "chatgpt",
                  "config": CONFIG, "policy_hash": digest(policy.__dict__), "checked_at": now(),
                  "observations": observations, "usage_fields_verified": [],
                  "policy_verification": "explicit-overrides; runtime smoke required",
                  "input_visibility": "partial", "filesystem_isolation": False}
        write_json(self.store.root / "probe.json", report)
        return report

    def start(self, request: RunRequest) -> RunHandle:
        return self._submit(request, None)

    def lookup(self, request_id: str) -> RunHandle | None:
        """Find a durably registered request without dispatching or replaying input."""
        safe_id(request_id)
        with self.store.lock():
            path = self.store.root / "requests.json"
            entry = read_json(path).get(request_id) if path.exists() else None
            if entry is None:
                return None
            return RunHandle(entry["run_id"], self.store.run_dir(entry["run_id"]))

    def resume(self, request: RunRequest, thread_ref: str) -> RunHandle:
        safe_id(thread_ref)
        return self._submit(request, thread_ref)

    def _submit(self, request: RunRequest, thread_ref: str | None) -> RunHandle:
        request.policy.validate()
        for value in (request.project_id, request.task_id, request.role, request.request_id):
            safe_id(value)
        if request.schema_version != 1 or not isinstance(request.input_packet, str):
            raise RunnerError("invalid_request", "Unsupported request version or input packet")
        try:
            Draft202012Validator.check_schema(request.output_schema)
        except SchemaError as exc:
            raise RunnerError("invalid_request", "Output schema is not valid JSON Schema") from exc
        def check_refs(value):
            if isinstance(value, dict):
                if "$ref" in value and not value["$ref"].startswith("#"):
                    raise RunnerError("invalid_request", "Output schema must not fetch external references")
                for child in value.values():
                    check_refs(child)
            elif isinstance(value, list):
                for child in value:
                    check_refs(child)
        check_refs(request.output_schema)
        raw = {**request.to_dict(), "thread_ref": thread_ref,
               "config_hash": digest(CONFIG),
               "auth_home": str(Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).resolve())}
        request_hash = digest(raw)
        with self.store.lock():
            index_path = self.store.root / "requests.json"
            index = read_json(index_path) if index_path.exists() else {}
            if request.request_id in index:
                entry = index[request.request_id]
                if entry["hash"] != request_hash:
                    raise RunnerError("request_conflict", "Request ID was already used with different content")
                return RunHandle(entry["run_id"], self.store.run_dir(entry["run_id"]))
            self._reconcile_locked()
            active_path = self.store.root / "active.json"
            if active_path.exists() and self.store.load(read_json(active_path)["run_id"])["status"] not in TERMINAL:
                raise RunnerError("runner_busy", "Execution is serial; an earlier run is still active")
            if thread_ref:
                path = self.store.thread_path(thread_ref)
                if not path.exists():
                    raise RunnerError("resume_unavailable", "Thread was not created by this store")
                thread = read_json(path)
                if any(thread[key] != raw[key] for key in ("project_id", "task_id", "role", "auth_home")):
                    raise RunnerError("thread_mismatch", "Thread ownership/auth home does not match this request")
                if thread["policy_hash"] != digest(request.policy.__dict__):
                    raise RunnerError("policy_unverified", "Resume requires the original execution policy")
                if thread.get("config_hash") != digest(CONFIG):
                    raise RunnerError("policy_unverified", "Adapter configuration changed; validate a new thread before continuing")
            # Cached probe records are evidence, not authority over an updated executable.
            probe = self.probe(request.policy)
            run_id = self.store.new_id()
            directory = self.store.run_dir(run_id)
            directory.mkdir(parents=True)
            write_json(directory / "request.json", raw)
            write_json(directory / "schema.json", request.output_schema)
            (directory / "input.txt").write_text(request.input_packet, encoding="utf-8")
            record = {"schema_version": 1, "run_id": run_id, "request_id": request.request_id,
                      "project_id": request.project_id, "task_id": request.task_id, "role": request.role,
                      "thread_id": thread_ref, "resumed": bool(thread_ref), "status": "PREPARING",
                      "created_at": now(), "started_at": None, "finished_at": None, "exit_code": None,
                      "worker": None, "error": None, "input_hash": digest(request.input_packet),
                      "schema_hash": digest(request.output_schema), "policy": request.policy.__dict__,
                      "policy_hash": digest(request.policy.__dict__), "config_hash": digest(CONFIG),
                      "client_version": probe["version"],
                      "executable": probe["executable"], "client_command": probe["client_command"],
                      "auth_home": raw["auth_home"], "retry_of": None}
            record["cwd"] = thread["cwd"] if thread_ref else str(self.store.root / "workspaces" / run_id)
            record["offline_fixture"] = probe.get("offline_fixture", False)
            self.store.save(record)
            # Write index before spawn: a crash never silently replays this request.
            index[request.request_id] = {"hash": request_hash, "run_id": run_id}
            write_json(index_path, index)
            write_json(active_path, {"run_id": run_id})
            try:
                with (directory / "worker.log").open("ab") as log:
                    worker = subprocess.Popen([sys.executable, "-m", "manim_studio.agents.worker",
                                               str(self.store.root), run_id],
                                              cwd=self.store.root, env=child_environment(), stdin=subprocess.DEVNULL,
                                              stdout=log, stderr=log, close_fds=True,
                                              creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                              start_new_session=os.name != "nt")
                self._workers[run_id] = worker
                record["worker"] = process_identity(worker.pid)
                if record["worker"] is None:
                    worker.kill()
                    worker.wait(timeout=10)
                    raise OSError("Cannot verify worker process identity; execution was not released")
                self.store.save(record)
            except OSError as exc:
                record.update(status="FAILED", error={"code": "spawn_failed", "message": str(exc)}, finished_at=now())
                self.store.save(record)
            return RunHandle(run_id, directory)

    def _reconcile_locked(self):
        active = self.store.root / "active.json"
        if not active.exists():
            return
        record = self.store.load(read_json(active)["run_id"])
        if record["status"] in TERMINAL or alive(record["worker"]):
            return
        directory = self.store.run_dir(record["run_id"])
        outcome = directory / "outcome.json"
        if outcome.exists():
            try:
                recovered = read_json(outcome)
                if recovered.get("status") not in TERMINAL or any(recovered.get(k) != record.get(k) for k in ("run_id", "request_id", "project_id", "task_id", "role", "thread_id")):
                    raise ValueError("Outcome identity changed")
                if recovered["status"] == "SUCCEEDED":
                    payload = read_json(directory / "result.json")
                    Draft202012Validator(read_json(directory / "schema.json")).validate(payload)
                    if recovered["result_hash"] != digest(payload) or recovered.get("exit_code") != 0:
                        raise ValueError("Result changed")
            except (ValueError, OSError, KeyError, ValidationError):
                recovered = {"status": "INTERRUPTED", "error": {"code": "interrupted", "message": "Recovery evidence is incomplete"}}
            record.update(recovered)
        else:
            record.update(status="INTERRUPTED", error={"code": "interrupted", "message": "Worker ended without a durable outcome; no automatic replay"})
            from .usage import account_usage
            events = []
            raw_events = directory / "events.jsonl"
            if raw_events.exists():
                for line in raw_events.read_text(encoding="utf-8", errors="replace").splitlines():
                    try:
                        event = json.loads(line)
                        if isinstance(event, dict):
                            events.append(event)
                    except ValueError:
                        break
            record["usage"] = account_usage(events, record, complete=False)
            record["usage"]["wall_ms"] = None
            write_json(directory / "usage.json", record["usage"])
        record["finished_at"] = record.get("finished_at") or now()
        self.store.save(record)

    def status(self, run_id: str) -> dict:
        worker = self._workers.get(run_id)
        if worker is not None:
            worker.poll()  # Reap on POSIX, retain no zombie worker.
        with self.store.lock():
            self._reconcile_locked()
            return self.store.load(run_id)

    def cancel(self, run_id: str) -> dict:
        with self.store.lock():
            self._reconcile_locked()
            record = self.store.load(run_id)
            if record["status"] not in TERMINAL:
                write_json(self.store.run_dir(run_id) / "cancel.json", {"requested_at": now()})
            return record

    def wait(self, handle: RunHandle, timeout: float | None = None) -> dict:
        deadline = time.monotonic() + (timeout or 3700)
        while time.monotonic() < deadline:
            try:
                record = self.status(handle.run_id)
            except RunnerError as exc:
                if exc.code != "runner_busy":
                    raise
                time.sleep(.05)
                continue
            if record["status"] in TERMINAL:
                return record
            time.sleep(.1)
        raise TimeoutError("Waiting for run status timed out; run was not automatically replayed or cancelled")
