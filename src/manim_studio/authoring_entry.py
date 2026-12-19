"""Shared new-authoring entry point. Defaults are code-local, never branch detection."""
from pathlib import Path

from .workflow_v2.contracts import WorkflowError, semantic

DEFAULT_WORKFLOW_VERSION = 2


def start_v2(root, *, project, mode, model, command_id, catalog_path="catalog/scenes.yaml", reasoning="medium"):
    # Validate setup before constructing controllers or touching project state.
    if mode not in {"guided", "flexible"}:
        raise WorkflowError("mode_required", "Select Guided or Flexible explicitly; workflow version does not select authoring mode")
    if not model or not command_id or not isinstance(project, dict):
        raise WorkflowError("authoring_setup_required", "V2 requires project/request data, model and command_id; choose workflow-version 1 explicitly for legacy authoring")
    from .workflow_v2.controller import WorkflowController
    root = Path(root).resolve()
    contract = {**project, "root": str(root), "mode": mode, "catalog_path": catalog_path}
    semantic("project", contract, 2)
    from .agents import ExecutionPolicy
    from .agents.contracts import RunnerError
    from .agents.store import safe_id
    try:
        safe_id(command_id)
        ExecutionPolicy(model=model, reasoning=reasoning).validate()
    except RunnerError as exc:
        raise WorkflowError(exc.code, str(exc)) from exc
    result = WorkflowController(root / ".manim-studio/workflow-v2").start(
        contract, model=model, command_id=command_id, reasoning=reasoning, contract_set="specialization-v1")
    return {**result, "workflow_version": 2}
