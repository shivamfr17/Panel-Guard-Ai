import json
from pathlib import Path

import pytest

from desktop.services.qc_review import (
    apply_qc_review_decisions,
    build_qc_review,
    load_qc_review,
    qc_review_file_path,
    render_qc_review_html,
    save_qc_review,
)


def _write_inputs(tmp_path: Path):
    ocr = tmp_path / "panel_ocr.json"
    ocr.write_text(json.dumps({
        "source_image": "panel.jpg",
        "text": "W101\nW10Z\nK1\nK1",
        "words": [
            {"text": "W101", "confidence": 96.0, "block": 1, "paragraph": 1, "line": 1},
            {"text": "W10Z", "confidence": 42.5, "block": 1, "paragraph": 1, "line": 2},
            {"text": "K1", "confidence": 91.0, "block": 1, "paragraph": 1, "line": 3},
            {"text": "K1", "confidence": 89.0, "block": 1, "paragraph": 1, "line": 4},
        ],
    }), encoding="utf-8")
    comparison = tmp_path / "panel_ocr_reference_comparison.json"
    comparison.write_text(json.dumps({
        "reference_source": "wire-list.csv",
        "results": [
            {"expected_label": "W101", "status": "MATCHED"},
            {"expected_label": "W102", "status": "NOT_FOUND_IN_OCR_REVIEW"},
        ],
        "unmatched_ocr_lines": ["W10Z", "K1"],
    }), encoding="utf-8")
    return ocr, comparison


def test_qc_review_flags_low_confidence_duplicate_missing_and_unmatched(tmp_path):
    ocr, comparison = _write_inputs(tmp_path)

    review = build_qc_review(ocr, comparison)

    codes = [item["code"] for item in review["findings"]]
    assert codes.count("LOW_OCR_CONFIDENCE") == 1
    assert codes.count("DUPLICATE_OCR_LINE") == 1
    assert codes.count("REFERENCE_LABEL_NOT_FOUND") == 1
    assert codes.count("UNMATCHED_OCR_LINE") == 2
    assert review["summary"]["finding_count"] == 5
    assert review["summary"]["low_confidence_word_count"] == 1
    assert review["summary"]["reference_labels_not_found"] == 1
    assert review["reference_source"] == "wire-list.csv"
    assert all(item["status"] == "REVIEW_REQUIRED" for item in review["findings"])


def test_qc_review_without_reference_still_checks_ocr(tmp_path):
    ocr, _comparison = _write_inputs(tmp_path)

    review = build_qc_review(ocr)

    assert review["reference_source"] is None
    assert review["summary"]["low_confidence_word_count"] == 1
    assert review["summary"]["duplicate_line_group_count"] == 1
    assert not any(item["code"] == "REFERENCE_LABEL_NOT_FOUND" for item in review["findings"])


def test_qc_review_save_load_and_report_path_are_stable(tmp_path):
    ocr, comparison = _write_inputs(tmp_path)
    review = build_qc_review(ocr, comparison)
    destination = qc_review_file_path(tmp_path / "panel.jpg", tmp_path / "results")

    saved = save_qc_review(review, destination)
    loaded = load_qc_review(saved)

    assert saved.name == "panel_qc_review.json"
    assert loaded["summary"]["finding_count"] == 5
    assert not list(saved.parent.glob("*.tmp"))


def test_qc_review_html_escapes_untrusted_text_and_explains_empty_results(tmp_path):
    ocr = tmp_path / "empty_ocr.json"
    ocr.write_text(json.dumps({"source_image": "/private/panel-folder/<panel>.jpg", "words": [], "text": ""}), encoding="utf-8")
    review = build_qc_review(ocr)
    html = render_qc_review_html(review)

    assert "&lt;panel&gt;.jpg" in html
    assert "private" not in html
    assert "No readable OCR text" in html
    assert "not proof" in render_qc_review_html({
        "summary": {"finding_count": 0},
        "findings": [],
        "thresholds": {"low_ocr_confidence_below": 60},
    })


@pytest.mark.parametrize("threshold", [-1, 101, float("nan"), "not a number"])
def test_qc_review_rejects_invalid_thresholds(tmp_path, threshold):
    ocr, _comparison = _write_inputs(tmp_path)
    with pytest.raises(ValueError, match="threshold"):
        build_qc_review(ocr, low_confidence_threshold=threshold)



def test_qc_finding_fingerprints_are_stable_for_the_same_evidence(tmp_path):
    ocr, comparison = _write_inputs(tmp_path)

    first = build_qc_review(ocr, comparison)
    second = build_qc_review(ocr, comparison)

    assert [row["fingerprint"] for row in first["findings"]] == [
        row["fingerprint"] for row in second["findings"]
    ]
    assert all(len(row["fingerprint"]) == 64 for row in first["findings"])


def test_saved_qc_decisions_apply_only_to_matching_finding_evidence(tmp_path):
    ocr, comparison = _write_inputs(tmp_path)
    review = build_qc_review(ocr, comparison)
    finding = review["findings"][0]
    decisions = [{
        "finding_id": finding["id"],
        "finding_fingerprint": finding["fingerprint"],
        "status": "REVIEWED",
        "reviewer": "Shivam",
        "note": "Verified against the source photograph.",
        "reviewed_at": "2026-12-15T00:00:00+00:00",
    }]

    applied = apply_qc_review_decisions(review, decisions)

    assert applied["findings"][0]["review_status"] == "REVIEWED"
    assert applied["findings"][0]["reviewer"] == "Shivam"
    assert applied["summary"]["reviewed_count"] == 1
    assert applied["summary"]["open_count"] == 4
    assert applied["summary"]["review_completion_percent"] == 20

    stale = dict(decisions[0], finding_fingerprint="0" * 64)
    fresh = build_qc_review(ocr, comparison)
    applied_stale = apply_qc_review_decisions(fresh, [stale])
    assert applied_stale["findings"][0]["review_status"] == "OPEN"
    assert applied_stale["findings"][0]["review_note"] == ""


def test_qc_review_html_includes_review_state_and_escaped_reviewer_note(tmp_path):
    ocr, comparison = _write_inputs(tmp_path)
    review = build_qc_review(ocr, comparison)
    finding = review["findings"][0]
    finding["review_status"] = "REVIEWED"
    finding["review_note"] = "<checked & confirmed>"

    html = render_qc_review_html(review)

    assert "REVIEWED" in html
    assert "&lt;checked &amp; confirmed&gt;" in html
    assert "reviewed" in html.lower()
