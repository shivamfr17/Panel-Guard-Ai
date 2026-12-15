import json
from pathlib import Path

from PIL import Image

from desktop.services.comparison_overlay import GREEN, ORANGE, RED, create_comparison_overlay


def test_comparison_overlay_uses_green_red_and_orange_for_each_ocr_line(tmp_path):
    source = tmp_path / "panel.png"
    Image.new("RGB", (220, 120), "white").save(source)
    ocr = tmp_path / "ocr.json"
    ocr.write_text(json.dumps({
        "words": [
            {"text": "W101", "confidence": 95, "block": 1, "paragraph": 1, "line": 1,
             "box": {"x": 10, "y": 20, "width": 55, "height": 16}},
            {"text": "K1", "confidence": 96, "block": 1, "paragraph": 1, "line": 2,
             "box": {"x": 10, "y": 55, "width": 35, "height": 16}},
            {"text": "W102", "confidence": 55, "block": 1, "paragraph": 1, "line": 3,
             "box": {"x": 90, "y": 20, "width": 55, "height": 16}},
        ]
    }), encoding="utf-8")
    report = {
        "results": [
            {"expected_label": "W101", "status": "MATCHED", "ocr_lines": ["W101"]},
            {"expected_label": "W102", "status": "NOT_FOUND_IN_OCR_REVIEW"},
        ]
    }
    output = create_comparison_overlay(source, ocr, report, tmp_path / "results" / "overlay.png")

    with Image.open(output) as rendered:
        assert rendered.getpixel((10, 20)) == GREEN
        assert rendered.getpixel((10, 55)) == RED
        assert rendered.getpixel((90, 20)) == ORANGE


def test_comparison_overlay_rejects_missing_source_or_ocr(tmp_path):
    image = tmp_path / "missing.png"
    ocr = tmp_path / "missing.json"
    try:
        create_comparison_overlay(image, ocr, {"results": []}, tmp_path / "out.png")
    except ValueError as exc:
        assert "missing" in str(exc).lower()
    else:
        raise AssertionError("Expected missing inputs to be rejected")
