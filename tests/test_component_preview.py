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


def test_include_only_matching_control_results(tmp_path):
    root, _ = fixture(tmp_path)
    path = root/"component_review.json"
    archive = tmp_path/"review.zip"
    report = json.loads((root/"panel_components.provenance.json").read_text())
    review = dict(sha256=report["sha256"], counts=report["desktop"]["counts"],
                  matches_saved_counts=True, cable_controls={"photos": 48, "photos_with_alerts": 15})
    path.write_text(json.dumps(review))
    build(root, archive)
    with ZipFile(archive) as bundle:
        assert json.loads(bundle.read(path.name)) == review
        assert b"flagged 15 of 48" in bundle.read("Read me first.txt")
    for change in ({"sha256": "wrong"}, {"matches_saved_counts": False}, {"counts": {"mcb": {}}}):
        path.write_text(json.dumps({**review, **change}))
        with pytest.raises(ValueError, match="Control results do not match"):
            build(root, archive)


def test_breaker_report_must_match_checkpoint_and_reserved_cases(tmp_path):
    from scripts.component_pilot import BREAKER_CHECK, BREAKER_CHECK_HASH, RCBO_TRAINING

    root, _ = fixture(tmp_path)
    package = tmp_path/"rcbo.zip"
    provenance = root/"panel_components.provenance.json"
    report = json.loads(provenance.read_text())
    report["rcbo_supplement"] = {"sha256": hashlib.sha256(RCBO_TRAINING.read_text().encode()).hexdigest()}
    provenance.write_text(json.dumps(report))
    path = root/"breaker_review.json"
    extra = dict(weights=report["sha256"], manifest=BREAKER_CHECK_HASH, totals={"tp": 3, "fp": 1},
                 hits={"rcbo": 1}, cases=json.loads(BREAKER_CHECK.read_text()))
    path.write_text(json.dumps(extra))
    build(root, package)
    with ZipFile(package) as bundle:
        assert {path.name, BREAKER_CHECK.name, RCBO_TRAINING.name} <= set(bundle.namelist())
    for change in ({"weights": "wrong"}, {"manifest": "wrong"}, {"cases": extra["cases"][:-1]}):
        path.write_text(json.dumps({**extra, **change}))
        with pytest.raises(ValueError, match="Breaker results"):
            build(root, package)
    report["rcbo_supplement"]["sha256"] = "wrong"
    provenance.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="RCBO training manifest"):
        build(root, package)
