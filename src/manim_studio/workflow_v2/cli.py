"""Operator interface for the default V2 authoring workflow."""
from __future__ import annotations

import json
from pathlib import Path

from manim_studio.agents.contracts import RunnerError
from .contracts import WorkflowError
from .controller import WorkflowController
from .revisions import CASE_ACTIONS

ACTIONS = ("status", "advance", "approve", "revise", "reject", "pause", "resume", "cancel",
           "preview", "import", "supply-context", "retry", "continue-task", "set-mode", "finish",
           "recover-effect", "abandon-effect")
ACTIONS += tuple(sorted(CASE_ACTIONS)) + ("research-bind", "research-status", "research-sync", "research-unbind",
    "delivery-manifest", "delivery-render", "delivery-build", "delivery-export", "release-management", "quality-report")
ACTIONS += ("plan-registration", "register-scenes")
ACTIONS += ("start-production", "revise-diagnostic")
ACTIONS += ("set-timeout",)


def add_parser(subparsers):
    parser = subparsers.add_parser("workflow", help="V2 skill-based authoring workflow")
    commands = parser.add_subparsers(dest="workflow_command", required=True)
    rpc = commands.add_parser("rpc", help="Explicit local workflow JSON-lines transport")
    rpc.add_argument("--project", default=".")
    start = commands.add_parser("start")
    start.add_argument("--project", required=True)
    start.add_argument("--catalog", default="catalog/scenes.yaml")
    start.add_argument("--mode", required=True, choices=("guided", "flexible"))
    start.add_argument("--model", required=True)
    start.add_argument("--reasoning", default="medium")
    start.add_argument("--contract-set", choices=("legacy-v1", "specialization-v1"), default="specialization-v1",
                       help="Role contracts (default: specialization-v1); legacy-v1 preserves historical V2 contracts")
    start.add_argument("--request-file", required=True, help="JSON project contract (root/mode/catalog taken from flags)")
    start.add_argument("--command-id", required=True)
    start.add_argument("--store")
    start.add_argument("--json", action="store_true")
    for action in ACTIONS:
        command = commands.add_parser(action)
        command.add_argument("workflow_id")
        command.add_argument("--store", default=".manim-studio/workflow-v2")
        command.add_argument("--json", action="store_true")
        if action in {"status", "research-status", "delivery-manifest"}:
            continue
        command.add_argument("--command-id", required=True)
        command.add_argument("--expected-generation", required=True, type=int)
        command.add_argument("--task-id")
        command.add_argument("--stage", choices=("intent", "design", "production"))
        if action in CASE_ACTIONS or action.startswith(("research-", "delivery-")) or action in {"quality-report", "register-scenes", "revise-diagnostic"}:
            command.add_argument("--data-file", help="JSON arguments for the exact revision/research/delivery operation")
            command.add_argument("--case-id")
            command.add_argument("--plan-hash")
            command.add_argument("--edition-id")
        if action == "approve":
            command.add_argument("--refs-file", required=True, help="JSON array of exact artifact refs to approve")
            command.add_argument("--preview-hash")
        elif action in {"revise", "reject"}:
            command.add_argument("--feedback-file", required=True)
        elif action == "import":
            command.add_argument("--payload-file", required=True)
        elif action == "supply-context":
            command.add_argument("--answers-file", required=True)
            command.add_argument("--share-refs-file", help="Approved request IDs and source checksums (JSON)")
        elif action == "set-mode":
            command.add_argument("--mode", required=True, choices=("guided", "flexible"))
        elif action == "set-timeout":
            command.add_argument("--timeout-seconds", required=True, type=float)
        elif action in {"recover-effect", "abandon-effect"}:
            command.add_argument("--effect-id", required=True)
    return parser


def run(args):
    try:
        if args.workflow_command == "rpc":
            from .rpc import loop
            return loop(args.project)
        if args.workflow_command == "start":
            project = json.loads(Path(args.request_file).read_text(encoding="utf-8"))
            if not isinstance(project, dict):
                raise WorkflowError("invalid_contract", "Project request must be a JSON object")
            project.update(root=str(Path(args.project).resolve()), mode=args.mode, catalog_path=args.catalog)
            from .contracts import semantic
            semantic("project", project, 2 if args.contract_set == "specialization-v1" else 1)
            controller = WorkflowController(args.store or Path(args.project) / ".manim-studio/workflow-v2")
            result = controller.start(project, model=args.model, reasoning=args.reasoning, command_id=args.command_id,
                                      contract_set=args.contract_set)
        else:
            controller = WorkflowController(args.store)
            if args.workflow_command in {"status", "research-status"}:
                result = controller.status(args.workflow_id)
                if args.workflow_command == "research-status":
                    result = result["research"]
            elif args.workflow_command == "delivery-manifest":
                result = controller.delivery_manifest(args.workflow_id)
            else:
                parameters = {}
                if getattr(args, "data_file", None):
                    parameters = json.loads(Path(args.data_file).read_text(encoding="utf-8"))
                    if not isinstance(parameters, dict) or "prepared_binding" in parameters:
                        raise WorkflowError("invalid_request", "Data file must be a JSON object of public arguments")
                if args.task_id:
                    parameters["task_id"] = args.task_id
                if args.stage:
                    if args.workflow_command in CASE_ACTIONS:
                        parameters["stage"] = args.stage
                    else:
                        state = controller.store.load(args.workflow_id)
                        ids = state["stages"][args.stage]["tasks"]
                        if not ids:
                            raise WorkflowError("revision_target_required", "Stage has no current tasks")
                        if len(ids) != 1 and not args.task_id:
                            raise WorkflowError("revision_target_required", "Select an explicit task in multi-scene stages")
                        parameters["task_id"] = args.task_id or ids[0]
                for flag, key in (("refs_file", "refs"), ("feedback_file", "feedback"),
                                  ("payload_file", "payload"), ("answers_file", "answers"),
                                  ("share_refs_file", "share_refs")):
                    if getattr(args, flag, None):
                        parameters[key] = json.loads(Path(getattr(args, flag)).read_text(encoding="utf-8"))
                for key in ("preview_hash", "mode", "effect_id", "case_id", "plan_hash", "edition_id", "timeout_seconds"):
                    if getattr(args, key, None):
                        parameters[key] = getattr(args, key)
                result = controller.command(args.workflow_id, args.workflow_command, command_id=args.command_id,
                                            expected_generation=args.expected_generation, **parameters)
        print(json.dumps({"ok": not bool(result.get("last_error")), "data": result}, ensure_ascii=False, indent=None if args.json else 2))
        return 0 if not result.get("last_error") else 2
    except (WorkflowError, RunnerError, OSError, ValueError, KeyError) as exc:
        print(json.dumps({"ok": False, "error": {"code": getattr(exc, "code", "invalid_request"),
                                                  "message": str(exc)}}, ensure_ascii=False))
        return 2
