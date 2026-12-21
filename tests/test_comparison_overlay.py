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


def test_mixed_line_keeps_distinct_labels_and_boxes(tmp_path):
    from desktop.services.reference_compare import compare_ocr_to_reference, save_comparison_report

    photo = tmp_path / "Panel É 1.png"
    Image.new("RGB", (320, 180), "white").save(photo)
    scan = tmp_path / "Panel É 1_ocr.json"
    scan.write_text(json.dumps({"words": [
        {"text": label, "line": line, "confidence": 96,
         "box": {"x": x, "y": 50 * line, "width": 45, "height": 16}}
        for label, line, x in [("TB-1", 1, 10), ("TB+1", 1, 155), ("TB-1", 2, 10)]
    ]}))
    ref = tmp_path / "reference.csv"
    ref.write_text("expected_label\nTB-1\nTB\n1\nTB-10\n")
    report = compare_ocr_to_reference(scan, ref)
    assert report["summary"]["matched_count"] == 1
    assert report["extra_readings"] == ["TB+1"]
    assert [d["box"]["width"] for d in report["results"][0]["ocr_line_details"]] == [45, 45]
    assert save_comparison_report(report, tmp_path).name == "Panel É 1_ocr_reference_comparison.json"
    path = create_comparison_overlay(photo, scan, report, tmp_path / "overlay.png")
    with Image.open(path) as image:
        assert image.getpixel((10, 50)) == GREEN
        assert image.getpixel((155, 50)) == RED
