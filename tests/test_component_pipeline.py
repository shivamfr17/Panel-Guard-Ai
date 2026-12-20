import pytest
from PIL import Image

from desktop.services import component_pipeline


def test_component_scan_uses_grounding_and_writes_overlay(tmp_path, monkeypatch):
    image = tmp_path / "panel.jpg"
    Image.new("RGB", (160, 160)).save(image)

    def infer(name, request):
        assert name == "grounding"
        assert request["path"] == str(image)
        assert "wire" in request["prompt"].lower()
        return [["cut wire", 0.86, [2, 3, 80, 90]]]

    monkeypatch.setattr(component_pipeline, "run_model", infer)
    rows, overlay, detector = component_pipeline.scan_components(image, tmp_path / "results")
    assert detector == "Grounding DINO"
    assert overlay.is_file()
    assert rows[0].class_name == "cut_wire"
    assert rows[0].review_required


def test_component_scan_rejects_missing_photo(tmp_path):
    with pytest.raises(FileNotFoundError, match="Image not found"):
        component_pipeline.scan_components(tmp_path / "missing.jpg", tmp_path / "results")
