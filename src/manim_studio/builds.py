from __future__ import annotations

from manim_studio.research_artifacts import observe_build
from manim_studio.workflow_v2.delivery import observe_delivery

import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Sequence
from uuid import uuid4

from manim_studio.catalog import CatalogEntry, entry_target
from manim_studio.profiles import RenderProfile, get_profile
from manim_studio.validation import PreflightResult, validate_scene_preflight


CommandRunner = Callable[..., subprocess.CompletedProcess[str]]
ArtifactGenerator = Callable[[Path, Path], tuple[bool, str]]
ARTIFACT_SUFFIXES = {
    ".gif",
    ".html",
    ".jpeg",
    ".jpg",
    ".json",
    ".m4v",
    ".mov",
    ".mp4",
    ".png",
    ".pptx",
    ".srt",
    ".svg",
    ".vtt",
    ".webm",
}
METADATA_FILENAMES = {
    "artifacts.json",
    "beats.json",
    "catalog_entry.json",
    "command.json",
    "environment.json",
    "manifest.json",
    "profile.json",
    "result.json",
}
EXPENSIVE_PROFILES = {"review", "final"}
SUPPORTED_EXPORT_FORMATS = ("pptx",)


@dataclass(frozen=True)
class BuildResult:
    build_id: str
    build_dir: Path
    target: str
    profile: str
    status: str
    returncode: int


@dataclass(frozen=True)
class ExportDeckError(Exception):
    code: str
    message: str
    detail: object | None = None


def create_build_id(kind: str, target: str, now: datetime | None = None, *, compact: bool = False) -> str:
    if compact:
        return f"{kind[0]}-{uuid4().hex}"
    timestamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d-%H%M%S")
    slug = _slugify(target.replace("/", "-"))[:24].strip("-") or "build"
    return f"{timestamp}-{kind}-{slug}-{uuid4().hex[:8]}"


def render_build_id(builds_root: Path, entry: CatalogEntry, *, windows: bool | None = None) -> str:
    identifier = create_build_id("scene", entry_target(entry))
    projected = (builds_root / identifier / "media" / "videos" / Path(entry.source_path).stem /
                 "480p15" / "partial_movie_files" / entry.class_name / "partial_movie_file_list.txt")
    if (os.name == "nt" if windows is None else windows) and len(str(projected)) >= 250:
        identifier = create_build_id("scene", entry_target(entry), compact=True)
    return identifier


def command_for_entry(
    entry: CatalogEntry,
    profile: RenderProfile,
    media_dir: Path,
    save_sections: bool = False,
) -> list[str]:
    profile_args = list(profile.command_args())
    section_args = ["--save_sections"] if save_sections else []
    media_args = ["--media_dir", str(media_dir)]
    if entry.renderer == "manim":
        return [
            "manim",
            *profile_args,
            *section_args,
            *media_args,
            entry.source_path,
            entry.class_name,
        ]
    if entry.renderer == "manim-slides":
        return [
            "manim-slides",
            "render",
            *profile_args,
            *section_args,
            *media_args,
            entry.source_path,
            entry.class_name,
        ]
    raise ValueError(f"unsupported renderer: {entry.renderer}")


@observe_delivery
@observe_build
def render_scene(
    repo_root: Path | str,
    entry: CatalogEntry,
    profile: RenderProfile,
    builds_root: Path | str = "builds",
    runner: CommandRunner = subprocess.run,
    beat_id: str | None = None,
    beats: Sequence[object] | None = None,
    force: bool = False,
    artifact_generator: ArtifactGenerator | None = None,
) -> BuildResult:
    root = Path(repo_root).resolve()
    root_builds = _resolve_builds_root(root, builds_root)
    build_id = render_build_id(root_builds, entry)
    build_dir = root_builds / build_id
    media_dir = build_dir / "media"
    smoke_media_dir = build_dir / "smoke" / "media"
    build_dir.mkdir(parents=True, exist_ok=False)
    media_dir.mkdir()

    command = command_for_entry(
        entry,
        profile,
        media_dir,
        save_sections=beat_id is not None,
    )
    _write_json(build_dir / "command.json", _command_metadata(command, root, media_dir))
    _write_json(build_dir / "environment.json", _environment_metadata(root))
    _write_json(build_dir / "catalog_entry.json", asdict(entry))
    _write_json(build_dir / "profile.json", asdict(profile))
    if beats is not None:
        _write_json(build_dir / "beats.json", {"beats": _serialize_beats(beats)})

    started_at = _utc_now()
    preflight = validate_scene_preflight(
        root,
        entry,
        profile,
        check_executables=runner is subprocess.run,
    )
    if not preflight.ok and not force:
        return _finalize_scene_build(
            build_id=build_id,
            build_dir=build_dir,
            repo_root=root,
            target=entry_target(entry),
            profile=profile,
            status="failed",
            failure_class="validation_failed",
            returncode=1,
            started_at=started_at,
            finished_at=_utc_now(),
            preflight=preflight,
            force=force,
            command=command,
            smoke=None,
            beat_id=beat_id,
            beats=beats,
            stdout="",
            stderr="",
            review_error=None,
        )

    smoke = None
    if profile.name in EXPENSIVE_PROFILES:
        smoke_media_dir.mkdir(parents=True)
        smoke_profile = get_profile("draft")
        smoke_command = command_for_entry(
            entry,
            smoke_profile,
            smoke_media_dir,
            save_sections=beat_id is not None,
        )
        smoke = _run_logged_command(
            runner,
            smoke_command,
            root,
            build_dir / "smoke_stdout.log",
            build_dir / "smoke_stderr.log",
            beat_id,
        )
        if smoke["returncode"] != 0:
            return _finalize_scene_build(
                build_id=build_id,
                build_dir=build_dir,
                repo_root=root,
                target=entry_target(entry),
                profile=profile,
                status="failed",
                failure_class="smoke_render_failed",
                returncode=int(smoke["returncode"]),
                started_at=started_at,
                finished_at=_utc_now(),
                preflight=preflight,
                force=force,
                command=command,
                smoke=smoke,
                beat_id=beat_id,
                beats=beats,
                stdout="",
                stderr="",
                review_error=None,
            )

    main = _run_logged_command(
        runner,
        command,
        root,
        build_dir / "stdout.log",
        build_dir / "stderr.log",
        beat_id,
    )
    returncode = int(main["returncode"])
    stdout = str(main["stdout"])
    stderr = str(main["stderr"])

    review_error = None
    failure_class = "success" if returncode == 0 else "render_failed"
    status = "success" if returncode == 0 else "failed"
    if returncode == 0 and profile.name == "review":
        artifact_ok, review_error = _generate_review_artifacts(
            build_dir,
            artifact_generator,
            enabled=runner is subprocess.run or artifact_generator is not None,
        )
        if not artifact_ok:
            status = "failed"
            failure_class = "review_artifact_failed"
            returncode = 1

    return _finalize_scene_build(
        build_id=build_id,
        build_dir=build_dir,
        repo_root=root,
        target=entry_target(entry),
        profile=profile,
        status=status,
        returncode=returncode,
        failure_class=failure_class,
        started_at=started_at,
        finished_at=_utc_now(),
        preflight=preflight,
        force=force,
        command=command,
        smoke=smoke,
        beat_id=beat_id,
        beats=beats,
        stdout=stdout,
        stderr=stderr,
        review_error=review_error,
    )


@observe_delivery
@observe_build
def build_deck(
    repo_root: Path | str,
    deck_id: str,
    entries: Sequence[CatalogEntry],
    profile: RenderProfile,
    builds_root: Path | str = "builds",
    runner: CommandRunner = subprocess.run,
    force: bool = False,
    artifact_generator: ArtifactGenerator | None = None,
) -> BuildResult:
    root = Path(repo_root).resolve()
    root_builds = _resolve_builds_root(root, builds_root)
    build_id = create_build_id("deck", deck_id)
    build_dir = root_builds / build_id
    build_dir.mkdir(parents=True, exist_ok=False)

    started_at = _utc_now()
    scene_results = [
        render_scene(
            root,
            entry,
            profile,
            builds_root=root_builds,
            runner=runner,
            force=force,
            artifact_generator=artifact_generator,
        )
        for entry in entries
    ]
    finished_at = _utc_now()
    status = "success" if all(result.returncode == 0 for result in scene_results) else "failed"
    returncode = 0 if status == "success" else 1
    failure_class = "success"
    if status != "success":
        failure_class = next(
            (
                _result_failure_class(result)
                for result in scene_results
                if result.returncode != 0
            ),
            "render_failed",
        )
    summary = {
        "build_id": build_id,
        "kind": "deck",
        "target": deck_id,
        "profile": profile.name,
        "status": status,
        "failure_class": failure_class,
        "returncode": returncode,
        "started_at": started_at,
        "finished_at": finished_at,
        "override": {"force": force},
        "scene_builds": [
            {
                "build_id": result.build_id,
                "target": result.target,
                "status": result.status,
                "failure_class": _result_failure_class(result),
                "returncode": result.returncode,
                "path": _relative_to(result.build_dir, root_builds),
            }
            for result in scene_results
        ],
    }
    _write_json(build_dir / "profile.json", asdict(profile))
    _write_json(build_dir / "environment.json", _environment_metadata(root))
    _write_json(build_dir / "result.json", summary)
    _write_json(build_dir / "manifest.json", {**summary, "artifacts": []})
    _write_json(build_dir / "artifacts.json", {"artifacts": []})
    return BuildResult(
        build_id=build_id,
        build_dir=build_dir,
        target=deck_id,
        profile=profile.name,
        status=status,
        returncode=returncode,
    )


def validate_deck_export(
    deck_id: str,
    entries: Sequence[CatalogEntry],
    format: str,
) -> str:
    normalized_format = format.strip().lower()
    if normalized_format not in SUPPORTED_EXPORT_FORMATS:
        raise ExportDeckError(
            "unsupported",
            f"unsupported export format: {format}",
            {"deck_id": deck_id, "format": format, "supported_formats": list(SUPPORTED_EXPORT_FORMATS)},
        )

    incompatible = [
        {
            "target": entry_target(entry),
            "renderer": entry.renderer,
            "class_name": entry.class_name,
        }
        for entry in entries
        if entry.renderer != "manim-slides"
    ]
    if incompatible:
        raise ExportDeckError(
            "unsupported_deck",
            "pptx export requires every deck scene to use renderer: manim-slides",
            {"deck_id": deck_id, "format": normalized_format, "incompatible_scenes": incompatible},
        )
    return normalized_format


@observe_delivery
@observe_build
def export_deck(
    repo_root: Path | str,
    deck_id: str,
    entries: Sequence[CatalogEntry],
    profile: RenderProfile,
    format: str = "pptx",
    builds_root: Path | str = "builds",
    runner: CommandRunner = subprocess.run,
    force: bool = False,
    artifact_generator: ArtifactGenerator | None = None,
) -> BuildResult:
    normalized_format = validate_deck_export(deck_id, entries, format)
    root = Path(repo_root).resolve()
    root_builds = _resolve_builds_root(root, builds_root)
    build_id = create_build_id("export", deck_id)
    build_dir = root_builds / build_id
    export_dir = build_dir / "export"
    export_slides_dir = build_dir / "slides"
    build_dir.mkdir(parents=True, exist_ok=False)
    export_dir.mkdir()
    export_slides_dir.mkdir()

    started_at = _utc_now()
    scene_results: list[BuildResult] = []
    collected_slides: list[dict[str, str]] = []
    for entry in entries:
        scene_result = render_scene(
            root,
            entry,
            profile,
            builds_root=root_builds,
            runner=runner,
            force=force,
            artifact_generator=artifact_generator,
        )
        scene_results.append(scene_result)
        if scene_result.returncode != 0:
            return _finalize_export_build(
                build_id=build_id,
                build_dir=build_dir,
                repo_root=root,
                deck_id=deck_id,
                profile=profile,
                format=normalized_format,
                status="failed",
                failure_class="render_failed",
                returncode=1,
                started_at=started_at,
                finished_at=_utc_now(),
                force=force,
                scene_results=scene_results,
                collected_slides=collected_slides,
                command=None,
                stdout="",
                stderr="",
                error=f"scene render failed: {scene_result.target}",
            )

        ok, error = _collect_manim_slides_output(root, export_slides_dir, entry)
        if not ok:
            return _finalize_export_build(
                build_id=build_id,
                build_dir=build_dir,
                repo_root=root,
                deck_id=deck_id,
                profile=profile,
                format=normalized_format,
                status="failed",
                failure_class="slide_config_missing",
                returncode=1,
                started_at=started_at,
                finished_at=_utc_now(),
                force=force,
                scene_results=scene_results,
                collected_slides=collected_slides,
                command=None,
                stdout="",
                stderr="",
                error=error,
            )
        collected_slides.append(
            {
                "target": entry_target(entry),
                "class_name": entry.class_name,
                "config": f"slides/{entry.class_name}.json",
                "files": f"slides/files/{entry.class_name}",
            }
        )

    export_path = export_dir / f"{_slugify(deck_id)}.{normalized_format}"
    command = [
        "manim-slides",
        "convert",
        "--folder",
        str(export_slides_dir),
        f"--to={normalized_format}",
        *[entry.class_name for entry in entries],
        str(export_path),
    ]
    convert = _run_logged_command(
        runner,
        command,
        root,
        build_dir / "stdout.log",
        build_dir / "stderr.log",
        None,
    )
    returncode = int(convert["returncode"])
    status = "success" if returncode == 0 else "failed"
    failure_class = "success" if returncode == 0 else "export_failed"
    return _finalize_export_build(
        build_id=build_id,
        build_dir=build_dir,
        repo_root=root,
        deck_id=deck_id,
        profile=profile,
        format=normalized_format,
        status=status,
        failure_class=failure_class,
        returncode=returncode,
        started_at=started_at,
        finished_at=_utc_now(),
        force=force,
        scene_results=scene_results,
        collected_slides=collected_slides,
        command=command,
        stdout=str(convert["stdout"]),
        stderr=str(convert["stderr"]),
        error=None if returncode == 0 else "manim-slides convert failed",
    )


def inspect_build(
    repo_root: Path | str,
    build_id: str,
    builds_root: Path | str = "builds",
) -> dict[str, object]:
    root = Path(repo_root).resolve()
    root_builds = _resolve_builds_root(root, builds_root)
    build_dir = root_builds / build_id
    if not build_dir.exists():
        raise FileNotFoundError(f"build not found: {build_id}")
    manifest_path = build_dir / "manifest.json"
    result_path = manifest_path if manifest_path.exists() else build_dir / "result.json"
    if not result_path.exists():
        raise FileNotFoundError(f"build is missing result.json: {build_id}")
    with result_path.open("r", encoding="utf-8") as handle:
        result = json.load(handle)
    artifacts_path = build_dir / "artifacts.json"
    artifacts: dict[str, object] = {"artifacts": []}
    if artifacts_path.exists():
        with artifacts_path.open("r", encoding="utf-8") as handle:
            artifacts = json.load(handle)
    beats_path = build_dir / "beats.json"
    beats: dict[str, object] = {"beats": []}
    if beats_path.exists():
        with beats_path.open("r", encoding="utf-8") as handle:
            beats = json.load(handle)
    return {
        "build_id": build_id,
        "build_dir": build_dir,
        "result": result,
        "artifacts": artifacts.get("artifacts", []),
        "beats": beats.get("beats", []),
    }


def _finalize_export_build(
    build_id: str,
    build_dir: Path,
    repo_root: Path,
    deck_id: str,
    profile: RenderProfile,
    format: str,
    status: str,
    failure_class: str,
    returncode: int,
    started_at: str,
    finished_at: str,
    force: bool,
    scene_results: Sequence[BuildResult],
    collected_slides: Sequence[dict[str, str]],
    command: Sequence[str] | None,
    stdout: str,
    stderr: str,
    error: str | None,
) -> BuildResult:
    stdout_path = build_dir / "stdout.log"
    stderr_path = build_dir / "stderr.log"
    if not stdout_path.exists():
        stdout_path.write_text(stdout, encoding="utf-8")
    if not stderr_path.exists():
        stderr_path.write_text(stderr, encoding="utf-8")

    root_builds = build_dir.parent.resolve()
    scene_builds = [
        {
            "build_id": result.build_id,
            "target": result.target,
            "status": result.status,
            "failure_class": _result_failure_class(result),
            "returncode": result.returncode,
            "path": _relative_to(result.build_dir, root_builds),
        }
        for result in scene_results
    ]
    artifacts = _collect_artifacts(build_dir)
    result = {
        "build_id": build_id,
        "kind": "export",
        "target": deck_id,
        "format": format,
        "profile": profile.name,
        "status": status,
        "failure_class": failure_class,
        "returncode": returncode,
        "started_at": started_at,
        "finished_at": finished_at,
        "stdout_log": "stdout.log",
        "stderr_log": "stderr.log",
    }
    manifest = {
        **result,
        "override": {"force": force},
        "command": _command_metadata(command, repo_root, build_dir / "export") if command else None,
        "scene_builds": scene_builds,
        "slides": list(collected_slides),
        "artifacts": artifacts,
        "error": error,
    }
    _write_json(build_dir / "environment.json", _environment_metadata(repo_root))
    _write_json(build_dir / "profile.json", asdict(profile))
    _write_json(build_dir / "result.json", result)
    _write_json(build_dir / "manifest.json", manifest)
    _write_json(build_dir / "artifacts.json", {"artifacts": artifacts})
    return BuildResult(
        build_id=build_id,
        build_dir=build_dir,
        target=deck_id,
        profile=profile.name,
        status=status,
        returncode=returncode,
    )


def _collect_manim_slides_output(
    repo_root: Path,
    export_slides_dir: Path,
    entry: CatalogEntry,
) -> tuple[bool, str | None]:
    source_slides_dir = repo_root / "slides"
    source_config = source_slides_dir / f"{entry.class_name}.json"
    source_files = source_slides_dir / "files" / entry.class_name
    if not source_config.is_file():
        return False, f"manim-slides config not found for {entry_target(entry)}: {source_config}"
    if not source_files.exists():
        return False, f"manim-slides files not found for {entry_target(entry)}: {source_files}"

    target_config = export_slides_dir / source_config.name
    target_files = export_slides_dir / "files" / entry.class_name
    target_files.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_config, target_config)
    if target_files.exists():
        shutil.rmtree(target_files)
    if source_files.is_dir():
        shutil.copytree(source_files, target_files)
    else:
        shutil.copy2(source_files, target_files)
    return True, None


def _resolve_builds_root(repo_root: Path, builds_root: Path | str) -> Path:
    path = Path(builds_root)
    if not path.is_absolute():
        path = repo_root / path
    return path.resolve()


def _finalize_scene_build(
    build_id: str,
    build_dir: Path,
    repo_root: Path,
    target: str,
    profile: RenderProfile,
    status: str,
    failure_class: str,
    returncode: int,
    started_at: str,
    finished_at: str,
    preflight: PreflightResult,
    force: bool,
    command: Sequence[str],
    smoke: dict[str, object] | None,
    beat_id: str | None,
    beats: Sequence[object] | None,
    stdout: str,
    stderr: str,
    review_error: str | None,
) -> BuildResult:
    stdout_path = build_dir / "stdout.log"
    stderr_path = build_dir / "stderr.log"
    if not stdout_path.exists():
        stdout_path.write_text(stdout, encoding="utf-8")
    if not stderr_path.exists():
        stderr_path.write_text(stderr, encoding="utf-8")

    artifacts = _collect_artifacts(build_dir)
    result = {
        "build_id": build_id,
        "kind": "scene",
        "target": target,
        "profile": profile.name,
        "status": status,
        "failure_class": failure_class,
        "returncode": returncode,
        "started_at": started_at,
        "finished_at": finished_at,
        "stdout_log": "stdout.log",
        "stderr_log": "stderr.log",
    }
    if beat_id is not None:
        result["requested_beat"] = beat_id

    manifest = {
        **result,
        "override": {"force": force},
        "preflight": preflight.to_json(),
        "command": _command_metadata(command, repo_root, build_dir / "media"),
        "smoke": smoke,
        "review_artifact_error": review_error,
        "artifacts": artifacts,
        "beats": _serialize_beats(beats) if beats is not None else [],
    }
    _write_json(build_dir / "artifacts.json", {"artifacts": artifacts})
    _write_json(build_dir / "result.json", result)
    _write_json(build_dir / "manifest.json", manifest)

    return BuildResult(
        build_id=build_id,
        build_dir=build_dir,
        target=target,
        profile=profile.name,
        status=status,
        returncode=returncode,
    )


def _run_logged_command(
    runner: CommandRunner,
    command: Sequence[str],
    cwd: Path,
    stdout_path: Path,
    stderr_path: Path,
    beat_id: str | None,
) -> dict[str, object]:
    stdout = ""
    stderr = ""
    env = os.environ.copy()
    workspace_src = cwd / "src"
    existing_pythonpath = env.get("PYTHONPATH", "")
    pythonpath_parts = [str(workspace_src), str(cwd)]
    if existing_pythonpath:
        pythonpath_parts.append(existing_pythonpath)
    env["PYTHONPATH"] = os.pathsep.join(pythonpath_parts)
    executable_dir = str(Path(sys.executable).resolve().parent)
    existing_path = env.get("PATH", "")
    env["PATH"] = executable_dir if not existing_path else os.pathsep.join([executable_dir, existing_path])
    if beat_id is not None:
        env["MANIM_STUDIO_BEAT"] = beat_id
    resolved_command = _resolve_command_for_subprocess(command, env) if runner is subprocess.run else list(command)
    try:
        completed = runner(
            resolved_command,
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            env=env,
        )
        returncode = int(completed.returncode)
        stdout = completed.stdout or ""
        stderr = completed.stderr or ""
    except OSError as exc:
        returncode = 127
        stderr = str(exc)

    stdout_path.write_text(stdout, encoding="utf-8")
    stderr_path.write_text(stderr, encoding="utf-8")
    return {
        "command": resolved_command,
        "returncode": returncode,
        "stdout_log": stdout_path.name,
        "stderr_log": stderr_path.name,
        "stdout": stdout,
        "stderr": stderr,
    }


def _resolve_command_for_subprocess(command: Sequence[str], env: dict[str, str]) -> list[str]:
    resolved = list(command)
    executable = shutil.which(resolved[0], path=env.get("PATH"))
    if executable is not None:
        resolved[0] = executable
    return resolved


def _generate_review_artifacts(
    build_dir: Path,
    artifact_generator: ArtifactGenerator | None,
    enabled: bool,
) -> tuple[bool, str | None]:
    if not enabled:
        return True, None

    review_dir = build_dir / "review"
    frames_dir = review_dir / "frames"
    review_dir.mkdir(exist_ok=True)
    frames_dir.mkdir(exist_ok=True)

    if artifact_generator is not None:
        return artifact_generator(build_dir, review_dir)

    videos = [
        build_dir / artifact["path"]
        for artifact in _collect_artifacts(build_dir)
        if artifact["kind"] == "video"
    ]
    if not videos:
        return False, "no rendered video artifact found for review frame extraction"

    frame_pattern = frames_dir / "frame_%03d.png"
    frame_command = [
        "ffmpeg",
        "-y",
        "-i",
        str(videos[0]),
        "-vf",
        "fps=1/5",
        "-frames:v",
        "6",
        str(frame_pattern),
    ]
    frame_result = subprocess.run(
        frame_command,
        check=False,
        capture_output=True,
        text=True,
    )
    if frame_result.returncode != 0:
        return False, (frame_result.stderr or frame_result.stdout or "ffmpeg frame extraction failed").strip()

    frames = sorted(frames_dir.glob("frame_*.png"))
    if not frames:
        return False, "ffmpeg did not produce review frames"

    contact_command = [
        "ffmpeg",
        "-y",
        "-framerate",
        "1",
        "-i",
        str(frame_pattern),
        "-frames:v",
        "1",
        "-vf",
        "tile=3x2",
        str(review_dir / "contact_sheet.png"),
    ]
    contact_result = subprocess.run(
        contact_command,
        check=False,
        capture_output=True,
        text=True,
    )
    if contact_result.returncode != 0:
        return False, (contact_result.stderr or contact_result.stdout or "ffmpeg contact sheet failed").strip()
    return True, None


def _result_failure_class(result: BuildResult) -> str:
    manifest_path = result.build_dir / "manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return "render_failed" if result.returncode else "success"
        failure_class = manifest.get("failure_class")
        if isinstance(failure_class, str) and failure_class:
            return failure_class
    return "success" if result.returncode == 0 else "render_failed"


def _command_metadata(command: Sequence[str], repo_root: Path, media_dir: Path) -> dict[str, object]:
    return {
        "argv": list(command),
        "cwd": str(repo_root),
        "media_dir": str(media_dir),
        "executable": shutil.which(command[0]),
    }


def _environment_metadata(repo_root: Path) -> dict[str, str]:
    return {
        "created_at": _utc_now(),
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "repo_root": str(repo_root),
    }


def _collect_artifacts(build_dir: Path) -> list[dict[str, str]]:
    artifacts: list[dict[str, str]] = []
    for path in sorted(build_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.name in METADATA_FILENAMES or path.name.endswith(".log"):
            continue
        if path.suffix.lower() not in ARTIFACT_SUFFIXES:
            continue
        artifacts.append(
            {
                "path": _relative_to(path, build_dir),
                "kind": _artifact_kind(path),
            }
        )
    return artifacts


def _artifact_kind(path: Path) -> str:
    suffix = path.suffix.lower()
    if path.name == "contact_sheet.png":
        return "contact-sheet"
    if path.parent.name == "frames" and path.parent.parent.name == "review":
        return "review-frame"
    if suffix in {".mp4", ".m4v", ".mov", ".webm"}:
        return "video"
    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".svg"}:
        return "image"
    if suffix == ".html":
        return "html"
    if suffix == ".pptx":
        return "presentation"
    if suffix in {".srt", ".vtt"}:
        return "captions"
    return "data"


def _write_json(path: Path, data: object) -> None:
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _serialize_beats(beats: Sequence[object]) -> list[object]:
    serialized: list[object] = []
    for beat in beats:
        if is_dataclass(beat) and not isinstance(beat, type):
            serialized.append(asdict(beat))
        else:
            serialized.append(beat)
    return serialized


def _relative_to(path: Path, parent: Path) -> str:
    return path.resolve().relative_to(parent.resolve()).as_posix()


def _slugify(value: str) -> str:
    lowered = value.lower()
    chars = [char if char.isalnum() else "-" for char in lowered]
    slug = "-".join(part for part in "".join(chars).split("-") if part)
    return slug or "build"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()
