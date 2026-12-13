from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Protocol


TERMINAL = frozenset({"SUCCEEDED", "FAILED", "TIMED_OUT", "CANCELLED", "INTERRUPTED"})


class RunnerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ExecutionPolicy:
    model: str
    reasoning: str = "medium"
    executable: str = "codex"
    timeout_seconds: float = 180
    sandbox: str = "read-only"
    approvals: str = "never"
    provider: str = "codex-cli"
    retry_limit: int = 0

    def validate(self) -> None:
        if self.provider != "codex-cli" or self.sandbox != "read-only" or self.approvals != "never":
            raise RunnerError("policy_unverified", "PoC supports Codex, read-only, approvals=never only")
        if not self.model or self.model.startswith("-") or self.reasoning not in {"none", "minimal", "low", "medium", "high", "xhigh"}:
            raise RunnerError("policy_unverified", "Explicit model and supported reasoning are required")
        if not 0 < self.timeout_seconds <= 3600 or self.retry_limit != 0:
            raise RunnerError("policy_unverified", "Timeout must be 0..3600 seconds; automatic retries are disabled")


@dataclass(frozen=True)
class RunRequest:
    project_id: str
    task_id: str
    role: str
    input_packet: str
    output_schema: dict[str, Any]
    policy: ExecutionPolicy
    request_id: str
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RunHandle:
    run_id: str
    directory: Path


class AgentRunner(Protocol):
    def probe(self, policy: ExecutionPolicy) -> dict[str, Any]: ...
    def start(self, request: RunRequest) -> RunHandle: ...
    def resume(self, request: RunRequest, thread_ref: str) -> RunHandle: ...
    def status(self, run_id: str) -> dict[str, Any]: ...
    def cancel(self, run_id: str) -> dict[str, Any]: ...
    def lookup(self, request_id: str) -> RunHandle | None: ...
