"""Build a local wheel, install it to a clean target and inspect real bindings."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def test_wheel_contains_complete_runtime_skill_resources(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    tmp_path = tmp_path_factory.mktemp("wheel")
    source = tmp_path / "p"
    source.mkdir()
    for file in ("pyproject.toml", "README.md"):
        shutil.copyfile(root / file, source / file)
    shutil.copytree(root / "src", source / "src", ignore=shutil.ignore_patterns("*.egg-info", "__pycache__"))
    shutil.copytree(root / ".agents/skills/manim-studio-creator", source / ".agents/skills/manim-studio-creator")
    wheels = tmp_path / "wheels"
    target = tmp_path / "installed"
    env = {**os.environ, "TMP": str(tmp_path), "TEMP": str(tmp_path), "PIP_DISABLE_PIP_VERSION_CHECK": "1"}
    build = subprocess.run([sys.executable, "-m", "pip", "wheel", str(source), "--no-index", "--no-deps",
                            "--no-build-isolation", "--wheel-dir", str(wheels)],
                           capture_output=True, text=True, env=env, timeout=120)
    assert build.returncode == 0, build.stdout + build.stderr
    wheel, = wheels.glob("*.whl")
    install = subprocess.run([sys.executable, "-m", "pip", "install", str(wheel), "--no-index", "--no-deps",
                              "--target", str(target)], capture_output=True, text=True, env=env, timeout=60)
    assert install.returncode == 0, install.stdout + install.stderr
    code = """
import json, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from manim_studio.workflow_v2 import role_skills
assert Path(role_skills.__file__).is_relative_to(Path(sys.argv[1]))
from manim_studio.workflow_v2.runtime_references import runtime_cards
from types import SimpleNamespace
cards = runtime_cards({"new": SimpleNamespace(base_scene_type="StudioSlide", language="en")}, {})
assert [card["id"] for card in cards["cards"]] == ["core", "studio"]
for role, phase in [('director','intent'), ('designer','didactic'), ('designer','visual'), ('creator','production')]:
    for mode in ['guided','flexible']:
        b = role_skills.binding(role, mode, contract_set='specialization-v1', phase=phase,
                               project_kind='educational', didactic_scope='lesson')
        assert b['documents']
        assert all((role_skills.ROOT/d['path']).is_file() for d in b['documents'])
assert (role_skills.ROOT/'specialization-operator/SKILL.md').is_file()
from manim_studio.authoring_entry import DEFAULT_WORKFLOW_VERSION
assert DEFAULT_WORKFLOW_VERSION == 2
sys.prefix = sys.argv[1]
from manim_studio.project_builder import _creator_files
for relative, content in _creator_files():
    original = Path(sys.argv[1])/'share/manim-studio/creator'/Path(*relative.parts[3:])
    assert content.encode('utf-8') == original.read_bytes()
    if relative.name == 'SKILL.md':
        assert 'New authoring defaults to Workflow V2' in content
print('Installed wheel profiles verified')
"""
    check = subprocess.run([sys.executable, "-I", "-c", code, str(target)], cwd=tmp_path,
                           capture_output=True, text=True, env=env, timeout=30)
    assert check.returncode == 0, check.stdout + check.stderr
    assert "Installed wheel profiles verified" in check.stdout
