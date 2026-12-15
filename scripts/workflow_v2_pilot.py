"""Prepare a small opt-in pilot. This script never approves content or enables research.

Use studio workflow commands to drive the pilot and review each proposed artifact.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from manim_studio.agents.store import read_json, write_json
from manim_studio.workflow_v2.controller import WorkflowController


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "review"))
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--mode", choices=("guided", "flexible"))
    parser.add_argument("--model")
    parser.add_argument("--joint", action="store_true", help="Scaffold a two-target Slide pilot for joint #41/#43 review")
    args = parser.parse_args()
    directory = args.directory.resolve()
    if args.action == "init":
        if not args.mode or not args.model:
            parser.error("init requires explicit --mode and --model")
        project = directory / "project"
        if project.exists():
            parser.error("Pilot project already exists; use review or a new directory")
        (project / "scenes").mkdir(parents=True)
        (project / "catalog").mkdir()
        (project / "scenes/smoke.py").write_text(
            "from manim import Scene\n\nclass FixtureScene(Scene):\n"
            "    def construct(self):\n        self.wait(0.1)\n", encoding="utf-8", newline="\n")
        (project / "catalog/scenes.yaml").write_text(
            "version: 1\nscenes:\n  - deck_id: demo\n    scene_id: smoke\n"
            "    source_path: scenes/smoke.py\n    class_name: FixtureScene\n"
            "    base_scene_type: Scene\n    renderer: manim\n    language: en\n",
            encoding="utf-8", newline="\n")
        if args.joint:
            for name, class_name in (("smoke", "FixtureScene"), ("other", "OtherScene")):
                (project / f"scenes/{name}.py").write_text(
                    f"from manim_slides import Slide\n\nclass {class_name}(Slide):\n"
                    "    def construct(self):\n        self.wait(0.1)\n        self.next_slide()\n",
                    encoding="utf-8", newline="\n")
            (project / "catalog/scenes.yaml").write_text(
                "version: 1\nscenes:\n" + "".join(
                    f"  - deck_id: demo\n    scene_id: {name}\n    source_path: scenes/{name}.py\n"
                    f"    class_name: {class_name}\n    base_scene_type: Slide\n    renderer: manim-slides\n    language: he\n"
                    for name, class_name in (("smoke", "FixtureScene"), ("other", "OtherScene"))),
                encoding="utf-8", newline="\n")
        request = {"name": "Workflow skill integration pilot", "root": str(project),
                   "language": "en", "format": "manim", "catalog_path": "catalog/scenes.yaml",
                   "mode": args.mode, "targets": ["demo/smoke"],
                   "request": "A minimal technical integration scene for beginners: a white dot moves "
                              "from origin to RIGHT by one unit over one second. No text, math, assets or audio. "
                              "Use only the existing FixtureScene class and demo/smoke target. "
                              "The intent is recognizing position change. All details are supplied; "
                              "do not ask nonessential questions. Keep the brief concise.",
                   "constraints": ["Use ordinary Manim Scene and Dot", "No extra targets", "No text or external assets"]}
        if args.joint:
            request.update(name="Joint revisions and research pilot", language="he", format="manim-slides",
                targets=["demo/smoke", "demo/other"],
                request="A short Hebrew teaching deck for beginners: explain addition by one as moving one step right "
                        "on a number line, then connect the picture to 3+1=4. Use two separate scene files, "
                        "FixtureScene/demo/smoke and OtherScene/demo/other. Make the second scene independently "
                        "reviewable, with no hidden source dependencies. Keep the seven-section brief concise. "
                        "Preserve Slide subclasses and explicit next_slide boundaries. No external assets.",
                constraints=["Two existing targets only", "Hebrew RTL and mathematics must be reviewed", "No external assets"])
        controller = WorkflowController(directory / "store")
        result = controller.start(request, model=args.model, command_id="pilot-start")
        write_json(directory / "pilot.json", {"workflow_id": result["workflow_id"], "store": str(directory / "store"),
                   "joint": args.joint, "mode": args.mode, "research_enabled": False,
                   "suggested_invocation_budget": 12 if args.joint else None})
    else:
        pilot = read_json(directory / "pilot.json")
        controller = WorkflowController(pilot["store"])
        result = controller.status(pilot["workflow_id"])
        task = result["current_task"]
        state = controller.store.load(pilot["workflow_id"])
        review = directory / "review"
        review.mkdir(exist_ok=True)
        refs = task["proposed"] if task else []
        write_json(review / "refs.json", refs)
        for ref in refs:
            write_json(review / (ref["artifact_id"] + ".json"), controller.repo(state).get(ref))
        result = {"workflow_id": result["workflow_id"], "generation": result["generation"],
                  "lifecycle": result["lifecycle"], "cursor": result["cursor"],
                  "task_state": task["state"] if task else None, "next_action": result["next_action"],
                  "refs_file": str(review / "refs.json"), "last_error": result["last_error"],
                  "task_error": task["error"] if task else None}
        result.update(current_edition=state["current_edition"], cases=state["cases"],
                      invocation_count=sum(len(t["attempts"]) for t in state["tasks"].values()),
                      research=controller.status(pilot["workflow_id"])["research"])
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
