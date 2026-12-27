import hashlib
import json
import os
from pathlib import Path
import subprocess
from zipfile import ZipFile

import pytest

from scripts.build_component_preview import build


def fixture(tmp_path):
    root = tmp_path/"run"
    (root/"fit").mkdir(parents=True)
    (root/"fit/args.yaml").write_text("imgsz: 352")
    (root/"fit/results.csv").write_text("epoch")
    weights = root/"panel_components.pt"
    weights.write_bytes(b"component packaging test only")
    report = dict(sha256=hashlib.sha256(weights.read_bytes()).hexdigest(), desktop=dict(counts={}))
    (root/"panel_components.provenance.json").write_text(json.dumps(report))
    package = tmp_path/"test.zip"
    build(root, package)
    preview = tmp_path/"Preview with spaces"
    with ZipFile(package) as bundle:
        bundle.extractall(preview)
    return root, preview


def test_component_archive_requires_paired_files(tmp_path):
    root, preview = fixture(tmp_path)
    launcher = (preview/"Start component preview.cmd").read_text()
    assert "PANEL_GUARD_YOLO_MODEL=%~dp0panel_components.pt" in launcher
    assert "setlocal DisableDelayedExpansion" in launcher
    for filename in ("panel_components.pt", "panel_components.provenance.json"):
        assert hashlib.sha256((preview/filename).read_bytes()).hexdigest() in launcher
    (root/"panel_components.pt").write_bytes(b"wrong")
    with pytest.raises(ValueError, match="do not match"):
        build(root, tmp_path/"bad.zip")


@pytest.mark.skipif(os.name != "nt", reason="Windows launcher")
@pytest.mark.parametrize("filename", ["panel_components.pt", "panel_components.provenance.json"])
def test_damaged_preview_stops_before_starting_app(tmp_path, filename):
    _, preview = fixture(tmp_path)
    (preview/filename).write_bytes(b"changed")
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "call", "Start component preview.cmd"],
        cwd=preview, input=b"\r\n", capture_output=True, timeout=30,
    )
    assert result.returncode != 0
    assert b"Preview checksum mismatch" in result.stderr


def test_preview_guide_and_manifests_follow_the_checkpoint(tmp_path):
    root, preview = fixture(tmp_path)
    assert not (preview/"component_expansion.json").exists()
    path = root/"panel_components.provenance.json"
    report = json.loads(path.read_text())
    report["trained_classes"] = ["plc", "mcb"]
    report["desktop"]["counts"] = {
        "mcb": {"tp": 2, "fp": 1, "fn": 0},
        "plc": {"tp": 0, "fp": 0, "fn": 2},
    }
    path.write_text(json.dumps(report))
    archive = tmp_path/"expanded.zip"
    build(root, archive)
    with ZipFile(archive) as bundle:
        assert {"component_pilot.json", "component_expansion.json"} <= set(bundle.namelist())
        guide = bundle.read("Read me first.txt").decode()
        assert "2 classes" in guide
        assert "Total 2 1 2" in " ".join(guide.split())
    report["trained_classes"].append("hmi")
    path.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="disagree"):
        build(root, archive)
