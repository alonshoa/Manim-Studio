"""Opt-in, local agent execution. Importing this package starts no processes."""

from .contracts import AgentRunner, ExecutionPolicy, RunHandle, RunRequest, RunnerError
from .codex_cli import CodexRunner

__all__ = ["AgentRunner", "CodexRunner", "ExecutionPolicy", "RunHandle", "RunRequest", "RunnerError"]
