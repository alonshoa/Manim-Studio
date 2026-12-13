from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .contracts import RunnerError


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def safe_id(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", value):
        raise RunnerError("invalid_request", "Identifiers must be bounded ASCII names without path separators")
    return value


def write_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".write-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class RunStore:
    def __init__(self, root: Path | str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def run_dir(self, run_id: str) -> Path:
        return self.root / "runs" / safe_id(run_id)

    def load(self, run_id: str) -> dict:
        try:
            return read_json(self.run_dir(run_id) / "run.json")
        except FileNotFoundError as exc:
            raise RunnerError("run_not_found", "No recorded run has this identifier") from exc

    def save(self, record: dict) -> None:
        write_json(self.run_dir(record["run_id"]) / "run.json", record)

    @contextmanager
    def lock(self):
        # Short metadata lock only. Status/cancellation never wait for model work.
        with (self.root / ".lock").open("a+b") as stream:
            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RunnerError("runner_busy", "Another process is updating the run store; retry") from exc
            try:
                yield
            finally:
                stream.seek(0)
                if os.name == "nt":
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def thread_path(self, thread_id: str) -> Path:
        return self.root / "threads" / (safe_id(thread_id) + ".json")

    def publish(self, run_id: str, *, artifact_id: str, revision: int = 1) -> dict:
        """Explicitly select a successful immutable result for handoff."""
        if type(revision) is not int or revision < 1:
            raise RunnerError("invalid_request", "Artifact revision must be positive")
        with self.lock():
            run = self.load(run_id)
            if run["status"] != "SUCCEEDED":
                raise RunnerError("invalid_output", "Only successful results can be selected")
            payload = read_json(self.run_dir(run_id) / "result.json")
            if digest(payload) != run["result_hash"]:
                raise RunnerError("artifact_mismatch", "Result checksum changed")
            directory = self.root / "artifacts" / safe_id(artifact_id) / str(revision)
            if directory.exists():
                raise RunnerError("artifact_exists", "Artifact revisions are immutable")
            manifest = {"schema_version": 1, "artifact_id": artifact_id, "revision": revision,
                        "run_id": run_id, "thread_id": run["thread_id"], "task_id": run["task_id"],
                        "schema_hash": run["schema_hash"], "payload_hash": digest(payload), "validated": True}
            write_json(directory / "payload.json", payload)
            write_json(directory / "manifest.json", manifest)
            return manifest

    def artifact(self, artifact_id: str, revision: int, expected_hash: str) -> dict:
        if type(revision) is not int or revision < 1:
            raise RunnerError("invalid_request", "Artifact revision must be positive")
        directory = self.root / "artifacts" / safe_id(artifact_id) / str(revision)
        manifest = read_json(directory / "manifest.json")
        payload = read_json(directory / "payload.json")
        if (manifest.get("artifact_id") != artifact_id or manifest.get("revision") != revision
                or not manifest.get("validated") or digest(payload) != expected_hash
                or manifest.get("payload_hash") != expected_hash):
            raise RunnerError("artifact_mismatch", "Artifact revision or checksum mismatch")
        return payload

    def new_id(self) -> str:
        return str(uuid4())
