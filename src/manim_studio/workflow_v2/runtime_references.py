"""Small, installed Creator API cards. No imports from the selected project."""
from hashlib import sha256
from importlib import metadata, resources
import json

from manim_studio.catalog import RTL_LANGUAGES
from .contracts import WorkflowError


def runtime_identity():
    kit = resources.files("manim_kit")
    files = ("__init__", "slides", "beats", "theme", "animations", "text")
    return {
        "versions": {name: metadata.version(name) for name in ("manim", "manim-slides")},
        "kit": {name: sha256(kit.joinpath(name + ".py").read_text(encoding="utf-8").encode()).hexdigest()
                for name in files},
    }


def runtime_cards(targets, style):
    try:
        path = resources.files(__package__).joinpath("resources", "runtime-api-v1.json")
        pack = json.loads(path.read_text(encoding="utf-8"))
        if (pack["version"] != 1 or pack["runtime"] != runtime_identity()
                or not isinstance(pack["cards"], dict)
                or any(not isinstance(v, str) or not v.strip() for v in pack["cards"].values())
                or set(pack["cards"]) != {"core", "studio", "slide", "rtl"}):
            raise ValueError("runtime mismatch")
    except (OSError, ValueError, KeyError, TypeError, metadata.PackageNotFoundError) as exc:
        raise WorkflowError("runtime_mismatch", "Install matching Studio runtime and Creator API cards") from exc

    selected = {"core": []}
    for target, entry in sorted(targets.items()):
        base = getattr(entry, "base_scene_type", "")
        language = getattr(entry, "language", "").lower()
        if base in {"StudioSlide", "HebrewSlide"}:
            selected.setdefault("studio", []).append(target)
        elif base == "Slide" or getattr(entry, "renderer", "") == "manim-slides":
            selected.setdefault("slide", []).append(target)
        if (base == "HebrewSlide" or language in RTL_LANGUAGES or
                (not language and (style["rtl"] or style["language"].lower() in RTL_LANGUAGES))):
            selected.setdefault("rtl", []).append(target)
    return {"version": pack["version"], "versions": pack["runtime"]["versions"],
            "kit_sha256": sha256(json.dumps(pack["runtime"]["kit"], sort_keys=True).encode()).hexdigest(),
            "cards": [{"id": key, "targets": ids, "text": pack["cards"][key]}
                      for key, ids in selected.items()]}
