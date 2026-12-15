from pathlib import Path

import pytest

from desktop.services import component_pipeline


def test_component_scan_uses_yolo_as_primary_detector(tmp_path, monkeypatch):
    image = tmp_path / "panel.jpg"
    image.write_bytes(b"image")
    weights = tmp_path / "panel_components.pt"
    weights.write_bytes(b"weights")
    proposal = {"display_name": "Contactor", "class_name": "contactor", "confidence": 0.9}
    calls = []

    monkeypatch.setattr(component_pipeline, "configured_model_path", lambda: weights)
    monkeypatch.setattr(component_pipeline, "detect_components", lambda path, model: calls.append("yolo") or [proposal])
    monkeypatch.setattr(
        component_pipeline, "detect_open_vocabulary_components",
        lambda *args: pytest.fail("Grounding DINO must not run after successful YOLO inference"),
    )
    monkeypatch.setattr(
        component_pipeline, "save_proposal_overlay",
        lambda source, rows, output, **kwargs: output / "panel_component_review.png",
    )

    rows, overlay, detector = component_pipeline.scan_components(image, tmp_path / "results")

    assert rows == [proposal]
    assert overlay.name == "panel_component_review.png"
    assert detector == "YOLO"
    assert calls == ["yolo"]


def test_component_scan_uses_grounding_dino_when_yolo_weights_are_missing(tmp_path, monkeypatch):
    image = tmp_path / "panel.jpg"
    image.write_bytes(b"image")
    missing_weights = tmp_path / "missing.pt"
    config = tmp_path / "GroundingDINO.py"
    dino_weights = tmp_path / "groundingdino.pth"
    proposal = {"display_name": "Terminal block", "confidence": 0.7}
    calls = []

    monkeypatch.setattr(component_pipeline, "configured_model_path", lambda: missing_weights)
    monkeypatch.setattr(component_pipeline, "configured_paths", lambda: (config, dino_weights))
    monkeypatch.setattr(
        component_pipeline, "detect_components",
        lambda *args: pytest.fail("YOLO must not run without a checkpoint"),
    )
    monkeypatch.setattr(
        component_pipeline, "detect_open_vocabulary_components",
        lambda *args: calls.append("groundingdino") or [proposal],
    )
    monkeypatch.setattr(
        component_pipeline, "save_proposal_overlay",
        lambda source, rows, output, **kwargs: output / "panel_component_review.png",
    )

    rows, overlay, detector = component_pipeline.scan_components(image, tmp_path / "results")

    assert rows == [proposal]
    assert overlay.name == "panel_component_review.png"
    assert detector == "Grounding DINO"
    assert calls == ["groundingdino"]


def test_component_scan_reports_both_unavailable_detectors(tmp_path, monkeypatch):
    image = tmp_path / "panel.jpg"
    image.write_bytes(b"image")
    missing_weights = tmp_path / "missing.pt"

    monkeypatch.setattr(component_pipeline, "configured_model_path", lambda: missing_weights)
    monkeypatch.setattr(
        component_pipeline, "configured_paths",
        lambda: (tmp_path / "missing-config.py", tmp_path / "missing-dino.pth"),
    )
    monkeypatch.setattr(
        component_pipeline, "detect_open_vocabulary_components",
        lambda *args: (_ for _ in ()).throw(FileNotFoundError("Grounding DINO checkpoint missing")),
    )

    with pytest.raises(RuntimeError, match="No local component detector is ready") as error:
        component_pipeline.scan_components(image, tmp_path / "results")

    assert "YOLO:" in str(error.value)
    assert "Grounding DINO:" in str(error.value)
    assert "PANEL_GUARD_YOLO_MODEL" in str(error.value)


def test_component_scan_rejects_missing_photo(tmp_path):
    with pytest.raises(FileNotFoundError, match="Image not found"):
        component_pipeline.scan_components(tmp_path / "missing.jpg", tmp_path / "results")
