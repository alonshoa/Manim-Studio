"""Explicit local workflow transport; the no-tools runner never calls it."""
from __future__ import annotations

import json
from pathlib import Path
import sys

from .controller import WorkflowController
from .contracts import WorkflowError


def dispatch(root, method, params):
    root = Path(root).resolve()
    if not isinstance(params, dict):
        raise WorkflowError("invalid_request", "params must be an object")
    if method == "workflow.start":
        from manim_studio.authoring_entry import start_v2
        return start_v2(root, project=params.get("project"), mode=params.get("mode"),
                        model=params.get("model"), command_id=params.get("command_id"),
                        catalog_path=params.get("catalog_path", "catalog/scenes.yaml"),
                        reasoning=params.get("reasoning", "medium"))
    store = Path(params.get("store", root / ".manim-studio/workflow-v2")).resolve()
    if not store.is_relative_to(root):
        raise WorkflowError("source_forbidden", "RPC store must be within the selected project workspace")
    controller = WorkflowController(store)
    wid = params.get("workflow_id")
    if method == "workflow.status":
        return controller.status(wid)
    if method == "workflow.delivery_manifest":
        return controller.delivery_manifest(wid)
    if method == "workflow.command":
        arguments = params.get("arguments", {})
        if not isinstance(arguments, dict) or "prepared_binding" in arguments:
            raise WorkflowError("invalid_request", "Provide public command arguments")
        return controller.command(wid, params["action"], command_id=params["command_id"],
                                  expected_generation=params["expected_generation"], **arguments)
    raise WorkflowError("invalid_request", "Unknown workflow RPC method")


def loop(root):
    from manim_studio.rpc_stdio import configure_utf8
    configure_utf8()
    for line in sys.stdin:
        identifier = None
        try:
            if len(line.encode("utf-8")) > 1024**2:
                raise WorkflowError("request_too_large", "Workflow request exceeds 1 MiB")
            request = json.loads(line)
            identifier = request["id"]
            if type(identifier) not in (int, str):
                raise WorkflowError("invalid_request", "Request ID must be an integer or string")
            result = dispatch(root, request["method"], request.get("params", {}))
            response = {"id": identifier, "ok": True, "data": result}
            if result.get("last_error"):
                response.update(ok=False, error=result["last_error"])
        except Exception as exc:
            response = {"id": identifier, "ok": False, "error": {"code": getattr(exc, "code", "invalid_request"), "message": str(exc)}}
        print(json.dumps(response, ensure_ascii=False), flush=True)
    return 0
