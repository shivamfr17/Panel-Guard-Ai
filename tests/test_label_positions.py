"""Regression checks for framed references, including repeated and old readings."""
import json

import pytest
from PIL import Image

from desktop.app.marked_preview import comparison_note
from desktop.services.comparison_overlay import ORANGE, create_comparison_overlay
from desktop.services.inspection_reports import render_simple_inspection_report_html
from desktop.services.qc_review import build_qc_review
from desktop.services.reference_compare import (
    compare_ocr_to_reference, load_reference_labels, save_comparison_report,
)
from desktop.services.result_presentation import render_comparison_result_html

HEADER = "expected_label,left_pct,top_pct,right_pct,bottom_pct\n"


def word(text, x, y=45):
    return dict(text=text, confidence=96, box=dict(x=x, y=y, width=20, height=10))


def compare(tmp_path, words, rows="A1,0,10,50,90\n", size=(200, 100)):
    data = {"words": words}
    if size:
        data["image_size"] = size
    ocr = tmp_path / "test_ocr.json"
    ocr.write_text(json.dumps(data))
    reference = tmp_path / "reference.csv"
    reference.write_text(HEADER + rows)
    return compare_ocr_to_reference(ocr, reference)


def test_position_check_uses_individual_token_center_and_includes_boundaries(tmp_path):
    report = compare(tmp_path, [word("a1", 90, 5), word("B2", 172), word("E3", 147)],
                     "A1,0,10,50,90\nB2,50,0,100,100\nE3,,,,\n")
    assert report["summary"]["matched_count"] == 3
    assert [r.get("position") for r in report["results"]] == ["inside", "inside", None]
    joined = compare(tmp_path, [word("A", 60), word("1", 105)])
    assert joined["results"][0]["position"] == "inside"


def test_swapped_labels_have_evidence_and_review_prompts_without_missing_or_extra(tmp_path):
    report = compare(tmp_path, [word("A1", 145), word("B2", 30)],
                     "A1,0,10,50,90\nB2,50,10,100,90\n")
    assert report["summary"]["position_review_count"] == report["summary"]["review_count"] == 2
    assert report["summary"]["matched_count"] == 0
    assert not report["extra_readings"] and not report["unmatched_ocr_lines"]
    for row in report["results"]:
        assert row["position"] == "outside" and row["status"] == "POSITION_REVIEW"
        assert row["ocr_line_details"] and row["ocr_lines"]
    scan = tmp_path / "test_ocr.json"
    qc = build_qc_review(scan, save_comparison_report(report, tmp_path))
    assert qc["summary"]["by_code"] == {"REFERENCE_POSITION_REVIEW": 2}
    assert qc["summary"]["reference_labels_not_found"] == 0
    assert "A1" in comparison_note(report)
    assert "CHECK POSITION" in render_comparison_result_html(report)
    source = tmp_path / "example.png"
    Image.new("RGB", (200, 100), "white").save(source)
    path = create_comparison_overlay(source, scan, report, tmp_path / "marked.png")
    with Image.open(path) as preview:
        assert any(rgb == ORANGE for _, rgb in preview.getcolors(maxcolors=20000))
    report["results"][0]["note"] = "<b>external</b>"
    html = render_simple_inspection_report_html({"photos": [{"reference_check": report}]})
    assert "CHECK POSITION" in html and "&lt;b&gt;external&lt;/b&gt;" in html


@pytest.mark.parametrize("words,size", [
    ([word("A1", 40)], None),
    ([word("A1", 40)], [0, 100]),
    ([word("A1", 40)], ["200", 100]),
    ([word("A1", 40), {"text": "a1"}], [200, 100]),
    ([word("A", 40), {"text": "1"}], [200, 100]),
    ([word("A1", -1)], [200, 100]),
    ([word("A1", 190)], [200, 100]),
])
def test_bad_or_unavailable_coordinates_cannot_pass_a_position_check(tmp_path, words, size):
    row = compare(tmp_path, words, size=size)["results"][0]
    assert row["status"] == "POSITION_REVIEW"
    assert row["position"] == "unverified"
    plain = compare(tmp_path, words, rows="A1,,,,\n", size=size)
    assert plain["results"][0]["status"] == "MATCHED"


def test_duplicate_in_two_locations_and_conflicting_reference(tmp_path):
    report = compare(tmp_path, [word("a1", 40), word("A1", 132)])
    assert report["results"][0]["position"] == "outside"
    ref = tmp_path / "reference.csv"
    ref.write_text(HEADER + "A1,0,10,50,90\na1,40,10,90,90\n")
    with pytest.raises(ValueError, match="Conflicting"):
        load_reference_labels(ref)
