"""Explicit fake runner for offline integration tests; never calls a model."""
from __future__ import annotations

import sys
from pathlib import Path

from .codex_cli import CodexRunner
from .contracts import ExecutionPolicy


class FakeRunner(CodexRunner):
    def probe(self, policy: ExecutionPolicy) -> dict:
        report = super().probe(policy)
        report["offline_fixture"] = True
        return report

    def _client_command(self, policy: ExecutionPolicy) -> list[str]:
        return [sys.executable, str(Path(__file__).with_name("fake_client.py"))]
