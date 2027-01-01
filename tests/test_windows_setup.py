"""Checks for the Windows PowerShell 5.1 entry points used by the source build."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("script", ["check_ai_setup.ps1", "setup_and_run.ps1"])
def test_windows_scripts_do_not_require_utf8_detection(script):
    # powershell.exe can decode BOM-less UTF-8 as a legacy code page.
    data = (ROOT / "scripts" / script).read_bytes()
    assert data.isascii() or data.startswith(b"\xef\xbb\xbf")


@pytest.mark.skipif(os.name != "nt", reason="Requires Windows PowerShell")
def test_preflight_from_another_directory(tmp_path):
    project = tmp_path / "Panel Guard [test]"
    scripts = project / "scripts"
    scripts.mkdir(parents=True)
    check = scripts / "check_ai_setup.ps1"
    shutil.copyfile(ROOT / "scripts" / check.name, check)
    weights = project / "models" / "panel_components.pt"
    weights.parent.mkdir()
    weights.write_bytes(b"presence check only")
    for name in ("grounding", "qwen"):
        folder = project / "ai-runtime" / name
        folder.mkdir(parents=True)
        (folder / "config.json").write_text("{}")
        (folder / ".complete").write_text("test")
    (project / "ai-runtime/grounding/model.safetensors").write_bytes(b"presence check only")
    cable = tmp_path / "custom cable.pt"
    cable.write_bytes(b"presence check only")
    env = dict(os.environ, PANEL_GUARD_DEFECT_MODEL=str(cable))
    env.pop("PANEL_GUARD_YOLO_MODEL", None)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(check)], cwd=tmp_path, env=env, capture_output=True, timeout=60, check=True,
    )
    for expected in (b"FOUND: Component YOLO", b"FOUND: Cable YOLO",
                     b"FILES FOUND: grounding", b"INCOMPLETE: qwen"):
        assert expected in result.stdout
