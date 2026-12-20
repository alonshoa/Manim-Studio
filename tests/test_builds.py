from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from manim_studio.builds import (
    ExportDeckError,
    build_deck,
    command_for_entry,
    export_deck,
    inspect_build,
    render_scene,
    render_build_id,
)
from manim_studio.catalog import CatalogEntry
from manim_studio.profiles import get_profile


def test_windows_long_render_paths_use_compact_build_ids(tmp_path, monkeypatch):
    import manim_studio.builds as builds
    write_scene_files(tmp_path)
    monkeypatch.setattr(builds, "os", SimpleNamespace(name="nt", environ=os.environ, pathsep=os.pathsep))
    monkeypatch.setattr(builds, "create_build_id", lambda *_: "long-" + "x" * 180)
    result = builds.render_scene(tmp_path, manim_entry(), get_profile("draft"), runner=FakeRunner(returncode=0))
    assert result.status == "success"
    assert result.build_id.startswith("r-") and len(result.build_id) == 14
    assert read_json(result.build_dir / "result.json")["target"] == "demo/intro"


class BuildServiceTests(unittest.TestCase):
    def test_windows_staged_render_uses_id_that_keeps_movie_list_below_max_path(self):
        root=Path('C:/repos/Manim-Studio/output/pilots/binary-search-java-stage9/project/builds/staged/_r/986c9e2b45')
        entry=replace(manim_entry(),source_path='scenes/search_motivation.py',class_name='SearchMotivationScene')
        first=render_build_id(root,entry,windows=True)
        second=render_build_id(root,entry,windows=True)
        path=root/first/'media/videos/search_motivation/480p15/partial_movie_files/SearchMotivationScene/partial_movie_file_list.txt'
        self.assertLess(len(str(path)),250)
        self.assertNotEqual(first,second)
        self.assertEqual(entry.source_path,'scenes/search_motivation.py')

    def test_command_generation_uses_renderer_and_profile(self) -> None:
        profile = get_profile("draft")

        manim_command = command_for_entry(manim_entry(), profile, Path("out"))
        self.assertEqual("manim", manim_command[0])
        self.assertIn("-ql", manim_command)
        self.assertNotIn("--save_sections", manim_command)
        self.assertEqual("scene.py", manim_command[-2])
        self.assertEqual("DemoScene", manim_command[-1])

        slides_command = command_for_entry(slides_entry(), profile, Path("out"))
        self.assertEqual(["manim-slides", "render"], slides_command[:2])
        self.assertIn("-ql", slides_command)
        self.assertNotIn("--save_sections", slides_command)
        self.assertEqual("slide.py", slides_command[-2])
        self.assertEqual("DemoSlide", slides_command[-1])

        targeted_command = command_for_entry(
            slides_entry(),
            profile,
            Path("out"),
            save_sections=True,
        )
        self.assertIn("--save_sections", targeted_command)

    def test_render_scene_creates_unique_builds_and_logs_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0, stdout="ok\n")

            first = render_scene(root, manim_entry(), get_profile("draft"), runner=runner)
            second = render_scene(root, manim_entry(), get_profile("draft"), runner=runner)

            self.assertNotEqual(first.build_id, second.build_id)
            self.assertEqual("success", first.status)
            self.assertTrue((first.build_dir / "command.json").exists())
            self.assertEqual("ok\n", (first.build_dir / "stdout.log").read_text())

            artifacts = read_json(first.build_dir / "artifacts.json")
            self.assertEqual(
                [{"kind": "video", "path": "media/video.mp4"}],
                artifacts["artifacts"],
            )

    def test_failed_render_preserves_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=2, stderr="render failed\n")

            result = render_scene(root, manim_entry(), get_profile("draft"), runner=runner)

            self.assertEqual("failed", result.status)
            self.assertEqual(2, result.returncode)
            self.assertEqual("render failed\n", (result.build_dir / "stderr.log").read_text())
            result_json = read_json(result.build_dir / "result.json")
            self.assertEqual("failed", result_json["status"])
            self.assertEqual("demo/intro", result_json["target"])
            manifest = read_json(result.build_dir / "manifest.json")
            self.assertEqual("render_failed", manifest["failure_class"])

    def test_targeted_render_records_beat_metadata_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0, stdout="ok\n")

            result = render_scene(
                root,
                slides_entry(),
                get_profile("draft"),
                runner=runner,
                beat_id="result",
                beats=[{"id": "result", "label": "Show result", "line": 12}],
            )

            command = runner.commands[0]
            self.assertIn("--save_sections", command)
            self.assertEqual("result", runner.envs[0]["MANIM_STUDIO_BEAT"])
            result_json = read_json(result.build_dir / "result.json")
            self.assertEqual("result", result_json["requested_beat"])
            beats_json = read_json(result.build_dir / "beats.json")
            self.assertEqual(
                [{"id": "result", "label": "Show result", "line": 12}],
                beats_json["beats"],
            )
            manifest = read_json(result.build_dir / "manifest.json")
            self.assertEqual(
                [{"id": "result", "label": "Show result", "line": 12}],
                manifest["beats"],
            )

    def test_preflight_failure_writes_manifest_and_skips_render(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            runner = FakeRunner(returncode=0)

            result = render_scene(root, manim_entry(), get_profile("draft"), runner=runner)

            manifest = read_json(result.build_dir / "manifest.json")

        self.assertEqual("failed", result.status)
        self.assertEqual([], runner.commands)
        self.assertEqual("validation_failed", manifest["failure_class"])
        self.assertFalse(manifest["preflight"]["ok"])

    def test_force_records_override_and_runs_after_preflight_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            runner = FakeRunner(returncode=0)

            result = render_scene(
                root,
                manim_entry(),
                get_profile("draft"),
                runner=runner,
                force=True,
            )

            manifest = read_json(result.build_dir / "manifest.json")

        self.assertEqual("success", result.status)
        self.assertEqual(1, len(runner.commands))
        self.assertTrue(manifest["override"]["force"])
        self.assertFalse(manifest["preflight"]["ok"])

    def test_review_render_runs_smoke_before_main_render(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0)

            result = render_scene(root, manim_entry(), get_profile("review"), runner=runner)
            manifest = read_json(result.build_dir / "manifest.json")

        self.assertEqual("success", result.status)
        self.assertEqual(2, len(runner.commands))
        self.assertIn("-ql", runner.commands[0])
        self.assertIn("-qm", runner.commands[1])
        self.assertEqual(0, manifest["smoke"]["returncode"])

    def test_smoke_failure_blocks_expensive_render(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = SequencedRunner([2], stderr="smoke failed\n")

            result = render_scene(root, manim_entry(), get_profile("final"), runner=runner)
            manifest = read_json(result.build_dir / "manifest.json")
            smoke_stderr = (result.build_dir / "smoke_stderr.log").read_text()

        self.assertEqual("failed", result.status)
        self.assertEqual(1, len(runner.commands))
        self.assertEqual("smoke_render_failed", manifest["failure_class"])
        self.assertEqual("smoke failed\n", smoke_stderr)

    def test_successful_review_build_records_review_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0)

            result = render_scene(
                root,
                manim_entry(),
                get_profile("review"),
                runner=runner,
                artifact_generator=fake_review_artifacts,
            )
            artifacts = read_json(result.build_dir / "artifacts.json")["artifacts"]

        self.assertEqual("success", result.status)
        self.assertIn(
            {"kind": "review-frame", "path": "review/frames/frame_001.png"},
            artifacts,
        )
        self.assertIn(
            {"kind": "contact-sheet", "path": "review/contact_sheet.png"},
            artifacts,
        )

    def test_build_deck_runs_entries_serially_and_writes_summary(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0, stdout="ok\n")

            result = build_deck(
                root,
                "demo",
                [manim_entry(), slides_entry()],
                get_profile("review"),
                runner=runner,
            )

            self.assertEqual("success", result.status)
            self.assertEqual(
                [
                    ["manim", "-ql"],
                    ["manim", "-qm"],
                    ["manim-slides", "render"],
                    ["manim-slides", "render"],
                ],
                [command[:2] for command in runner.commands],
            )
            summary = read_json(result.build_dir / "result.json")
            self.assertEqual("deck", summary["kind"])
            self.assertEqual(2, len(summary["scene_builds"]))

    def test_export_deck_creates_pptx_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(returncode=0, stdout="ok\n")

            result = export_deck(
                root,
                "demo",
                [slides_entry()],
                get_profile("draft"),
                runner=runner,
            )
            inspection = inspect_build(root, result.build_id)

        self.assertEqual("success", result.status)
        self.assertEqual("export", inspection["result"]["kind"])
        self.assertEqual("pptx", inspection["result"]["format"])
        self.assertIn(
            {"kind": "presentation", "path": "export/demo.pptx"},
            inspection["artifacts"],
        )

    def test_export_deck_rejects_unsupported_format(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)

            with self.assertRaises(ExportDeckError) as raised:
                export_deck(
                    root,
                    "demo",
                    [slides_entry()],
                    get_profile("draft"),
                    format="html",
                    runner=FakeRunner(returncode=0),
                )

        self.assertEqual("unsupported", raised.exception.code)

    def test_export_deck_rejects_mixed_deck(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)

            with self.assertRaises(ExportDeckError) as raised:
                export_deck(
                    root,
                    "demo",
                    [manim_entry(), slides_entry()],
                    get_profile("draft"),
                    runner=FakeRunner(returncode=0),
                )

        self.assertEqual("unsupported_deck", raised.exception.code)
        self.assertIn("demo/intro", str(raised.exception.detail))

    def test_export_deck_records_render_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)

            result = export_deck(
                root,
                "demo",
                [slides_entry()],
                get_profile("draft"),
                runner=FakeRunner(returncode=2, stderr="render failed\n"),
            )
            manifest = read_json(result.build_dir / "manifest.json")

        self.assertEqual("failed", result.status)
        self.assertEqual("render_failed", manifest["failure_class"])
        self.assertEqual("scene render failed: demo/slides", manifest["error"])

    def test_export_deck_records_convert_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tempdir:
            root = Path(tempdir)
            write_scene_files(root)
            runner = FakeRunner(
                returncode=0,
                stdout="rendered\n",
                convert_returncode=3,
                convert_stderr="convert failed\n",
            )

            result = export_deck(
                root,
                "demo",
                [slides_entry()],
                get_profile("draft"),
                runner=runner,
            )
            manifest = read_json(result.build_dir / "manifest.json")
            stderr = (result.build_dir / "stderr.log").read_text(encoding="utf-8")

        self.assertEqual("failed", result.status)
        self.assertEqual("export_failed", manifest["failure_class"])
        self.assertEqual("convert failed\n", stderr)


class FakeRunner:
    def __init__(
        self,
        returncode: int,
        stdout: str = "",
        stderr: str = "",
        convert_returncode: int = 0,
        convert_stdout: str = "",
        convert_stderr: str = "",
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.convert_returncode = convert_returncode
        self.convert_stdout = convert_stdout
        self.convert_stderr = convert_stderr
        self.commands: list[list[str]] = []
        self.envs: list[dict[str, str]] = []

    def __call__(self, command, **kwargs):
        self.commands.append(list(command))
        self.envs.append(kwargs.get("env") or {})
        if list(command)[:2] == ["manim-slides", "convert"]:
            dest = Path(command[-1])
            dest.parent.mkdir(parents=True, exist_ok=True)
            if self.convert_returncode == 0:
                dest.write_bytes(b"fake pptx")
            return subprocess.CompletedProcess(
                args=command,
                returncode=self.convert_returncode,
                stdout=self.convert_stdout,
                stderr=self.convert_stderr,
            )
        media_dir = Path(command[command.index("--media_dir") + 1])
        media_dir.mkdir(parents=True, exist_ok=True)
        if self.returncode == 0:
            (media_dir / "video.mp4").write_bytes(b"fake mp4")
            if list(command)[:2] == ["manim-slides", "render"]:
                root = Path(kwargs["cwd"])
                class_name = command[-1]
                slides_dir = root / "slides"
                files_dir = slides_dir / "files" / class_name
                files_dir.mkdir(parents=True, exist_ok=True)
                (slides_dir / f"{class_name}.json").write_text(
                    '{"slides": []}\n',
                    encoding="utf-8",
                )
                (files_dir / "video.mp4").write_bytes(b"fake mp4")
        return subprocess.CompletedProcess(
            args=command,
            returncode=self.returncode,
            stdout=self.stdout,
            stderr=self.stderr,
        )


class SequencedRunner(FakeRunner):
    def __init__(self, returncodes: list[int], stdout: str = "", stderr: str = "") -> None:
        super().__init__(returncodes[0], stdout=stdout, stderr=stderr)
        self.returncodes = returncodes

    def __call__(self, command, **kwargs):
        self.returncode = self.returncodes[min(len(self.commands), len(self.returncodes) - 1)]
        return super().__call__(command, **kwargs)


def fake_review_artifacts(build_dir: Path, review_dir: Path) -> tuple[bool, str]:
    frames_dir = review_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    (frames_dir / "frame_001.png").write_bytes(b"fake png")
    (review_dir / "contact_sheet.png").write_bytes(b"fake png")
    return True, ""


def manim_entry() -> CatalogEntry:
    return CatalogEntry(
        deck_id="demo",
        scene_id="intro",
        source_path="scene.py",
        class_name="DemoScene",
        base_scene_type="Scene",
        renderer="manim",
        language="en",
    )


def slides_entry() -> CatalogEntry:
    return CatalogEntry(
        deck_id="demo",
        scene_id="slides",
        source_path="slide.py",
        class_name="DemoSlide",
        base_scene_type="Slide",
        renderer="manim-slides",
        language="en",
    )


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_scene_files(root: Path) -> None:
    (root / "scene.py").write_text("class DemoScene:\n    pass\n", encoding="utf-8")
    (root / "slide.py").write_text("class DemoSlide:\n    pass\n", encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
