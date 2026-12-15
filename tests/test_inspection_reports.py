import json
import os
from pathlib import Path

import pytest
from PIL import Image

from desktop.services import sqlite_store
from desktop.services.inspection_reports import (
    build_inspection_report,
    export_inspection_json,
    export_inspection_pdf,
    render_inspection_report_html,
    render_simple_inspection_report_html,
    save_component_suggestions,
)


@pytest.fixture(scope="module")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _make_workspace(tmp_path, monkeypatch):
    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()

    folder = tmp_path / "inspection-demo"
    originals = folder / "originals"
    results = folder / "results"
    originals.mkdir(parents=True)
    results.mkdir(parents=True)
    photo = originals / "photo-a.jpg"
    Image.new("RGB", (320, 200), "white").save(photo)

    sqlite_store.create_inspection("inspection-demo", str(folder), "Main MCC Panel")
    sqlite_store.add_inspection_photo("inspection-demo", str(photo))
    return folder, photo, results


def test_build_inspection_report_collects_saved_analysis_and_summary(tmp_path, monkeypatch):
    folder, photo, results = _make_workspace(tmp_path, monkeypatch)

    (results / "photo-a_ocr.json").write_text(json.dumps({
        "schema_version": 1,
        "engine": "Tesseract",
        "engine_version": "5.4",
        "engine_path": "C:/private/tesseract.exe",
        "source_image": photo.name,
        "word_count": 2,
        "text": "W101\nK1",
        "words": [{"text": "W101"}, {"text": "K1"}],
        "limitations": ["OCR requires human review."],
    }), encoding="utf-8")
    (results / "photo-a_ocr_reference_comparison.json").write_text(json.dumps({
        "schema_version": 1,
        "reference_source": "wire-list.csv",
        "summary": {
            "expected_count": 3,
            "matched_count": 2,
            "review_count": 1,
            "unmatched_ocr_line_count": 0,
        },
        "results": [
            {"expected_label": "W101", "status": "MATCHED", "ocr_lines": ["W101"]},
            {"expected_label": "W102", "status": "NOT_FOUND_IN_OCR_REVIEW", "ocr_lines": []},
            {"expected_label": "K1", "status": "MATCHED", "ocr_lines": ["K1"]},
        ],
        "unmatched_ocr_lines": [],
    }), encoding="utf-8")
    (results / "photo-a_component_suggestions.json").write_text(json.dumps({
        "schema_version": 1,
        "source_image": photo.name,
        "proposal_count": 1,
        "proposals": [{
            "display_name": "Contactor",
            "predicted_phrase": "electrical contactor",
            "confidence": 0.81,
            "review_required": True,
        }],
        "review_required": True,
        "limitations": ["Suggestions are unconfirmed."],
    }), encoding="utf-8")
    (results / "photo-a_vision_review.json").write_text(json.dumps({
        "schema_version": 1,
        "model": "qwen3-vl:2b",
        "source_image": photo.name,
        "summary": "A printed label is visible.",
        "observations": [{
            "category": "label",
            "observation": "A printed identifier is visible.",
            "visual_evidence": "The characters appear on a white marker.",
            "visibility": "CLEAR",
            "visible_text": "W101",
            "ocr_relation": "EXACT_MATCH",
            "reference_relation": "EXACT_MATCH",
            "follow_up": "Confirm on the original photograph.",
        }],
        "review_required": True,
    }), encoding="utf-8")
    (results / "photo-a_qc_review.json").write_text(json.dumps({
        "schema_version": 1,
        "source_image": photo.name,
        "summary": {
            "finding_count": 2,
            "by_code": {"LOW_OCR_CONFIDENCE": 1, "REFERENCE_LABEL_NOT_FOUND": 1},
        },
        "findings": [{
            "id": "QC-0001",
            "fingerprint": "a" * 64,
            "code": "LOW_OCR_CONFIDENCE",
            "title": "Low OCR reading score",
            "evidence": "W10Z score is below threshold.",
            "guidance": "Confirm against the photograph.",
            "review_status": "OPEN",
            "reviewer": "",
            "review_note": "",
            "reviewed_at": None,
        }, {
            "id": "QC-0002",
            "code": "REFERENCE_LABEL_NOT_FOUND",
            "title": "Expected label not found",
            "evidence": "W102 was not found.",
            "guidance": "Check the photograph.",
        }],
        "limitations": ["Prompts require human review."],
    }), encoding="utf-8")

    sqlite_store.save_qc_finding_review(
        "inspection-demo", "photo-a.jpg", "QC-0001", "a" * 64,
        reviewer="Shivam", note="Compared against the source photo.",
    )
    report = build_inspection_report("inspection-demo")

    assert report["inspection"]["title"] == "Main MCC Panel"
    assert report["summary"] == {
        "photograph_count": 1,
        "ocr_completed_count": 1,
        "total_words_read": 2,
        "reference_checks_completed": 1,
        "expected_labels": 3,
        "labels_found_in_ocr": 2,
        "labels_to_review": 1,
        "component_scans_completed": 1,
        "component_suggestions": 1,
        "vision_reviews_completed": 1,
        "vision_observations": 1,
        "vision_observations_confirmed": 0,
        "vision_observations_dismissed": 0,
        "vision_observations_open": 1,
        "vision_review_completion_percent": 0,
        "qc_photos_reviewed": 1,
        "qc_review_findings": 2,
        "qc_reviewed_findings": 1,
        "qc_open_findings": 1,
        "qc_review_completion_percent": 50,
        "qc_findings_by_code": {
            "LOW_OCR_CONFIDENCE": 1,
            "REFERENCE_LABEL_NOT_FOUND": 1,
        },
    }
    photo_report = report["photos"][0]
    assert photo_report["filename"] == "photo-a.jpg"
    assert photo_report["dimensions"] == {"width": 320, "height": 200}
    assert photo_report["ocr"]["text"] == "W101\nK1"
    assert "engine_path" not in photo_report["ocr"]
    assert photo_report["reference_check"]["summary"]["review_count"] == 1
    assert photo_report["component_suggestions"]["proposal_count"] == 1
    assert photo_report["vision_review"]["model"] == "qwen3-vl:2b"
    assert photo_report["vision_review"]["observations"][0]["ocr_relation"] == "EXACT_MATCH"
    assert photo_report["qc_review"]["summary"]["finding_count"] == 2
    assert photo_report["qc_review"]["summary"]["reviewed_count"] == 1
    assert photo_report["qc_review"]["summary"]["open_count"] == 1
    assert photo_report["qc_review"]["findings"][0]["review_status"] == "REVIEWED"
    assert photo_report["qc_review"]["findings"][0]["reviewer"] == "Shivam"
    assert photo_report["qc_review"]["findings"][0]["review_note"] == "Compared against the source photo."
    report_html = render_inspection_report_html(report)
    assert "REVIEWED" in report_html
    assert "Shivam" in report_html
    assert "Compared against the source photo." in report_html
    assert "Qwen3-VL visual review" in report_html
    assert "A printed identifier is visible." in report_html
    assert "1 open" in report_html
    portable = export_inspection_json(report, tmp_path / "out" / "with-review.json")
    exported_payload = json.loads(portable.read_text(encoding="utf-8"))
    exported_finding = exported_payload["photos"][0]["qc_review"]["findings"][0]
    assert exported_finding["review_status"] == "REVIEWED"
    assert exported_finding["review_note"] == "Compared against the source photo."
    assert len(photo_report["qc_review"]["findings"]) == 2


def test_report_includes_colour_coded_comparison_photo_when_available(tmp_path, monkeypatch):
    _folder, _photo, results = _make_workspace(tmp_path, monkeypatch)
    overlay = results / "photo-a_comparison_overlay.png"
    Image.new("RGB", (100, 80), "white").save(overlay)

    report = build_inspection_report("inspection-demo")
    photo_report = report["photos"][0]
    assert photo_report["comparison_overlay_image"] == overlay.name
    html = render_inspection_report_html(report)
    simple_html = render_simple_inspection_report_html(report)
    assert "Original photograph" in simple_html
    assert "Colour-coded result" in simple_html
    assert "Original photograph" in html
    assert "Colour-coded comparison photo" in html
    assert "Green: matched" in html


def test_report_includes_saved_reference_provenance_and_integrity_warning(tmp_path, monkeypatch):
    from desktop.services.reference_document import import_reference_document

    folder, _photo, _results = _make_workspace(tmp_path, monkeypatch)
    source = tmp_path / "approved-wire-list.csv"
    source.write_text("expected_label,description\nW101,Supply\nW102,Control\n", encoding="utf-8")
    saved_path, metadata = import_reference_document(source, folder)

    report = build_inspection_report("inspection-demo")
    assert report["reference_document"]["original_filename"] == "approved-wire-list.csv"
    assert report["reference_document"]["label_count"] == 2
    assert report["reference_document"]["sha256"] == metadata["sha256"]
    html = render_inspection_report_html(report)
    assert "Reference document:" in html
    assert "approved-wire-list.csv" in html
    assert metadata["sha256"] in html

    portable = export_inspection_json(report, tmp_path / "out" / "reference-report.json")
    payload = json.loads(portable.read_text(encoding="utf-8"))
    assert payload["reference_document"]["sha256"] == metadata["sha256"]
    assert str(tmp_path) not in portable.read_text(encoding="utf-8")

    saved_path.write_text("expected_label\nCHANGED\n", encoding="utf-8")
    tampered_report = build_inspection_report("inspection-demo")
    assert tampered_report["reference_document"] is None
    assert any("could not be verified" in warning for warning in tampered_report["warnings"])


def test_json_export_is_portable_and_excludes_private_paths(tmp_path, monkeypatch):
    _folder, _photo, _results = _make_workspace(tmp_path, monkeypatch)
    report = build_inspection_report("inspection-demo")

    output = export_inspection_json(report, tmp_path / "out" / "inspection.json")
    payload = json.loads(output.read_text(encoding="utf-8"))

    assert payload["application"] == "Panel Guard AI"
    assert payload["inspection"]["title"] == "Main MCC Panel"
    assert "_source_path" not in output.read_text(encoding="utf-8")
    assert str(tmp_path) not in output.read_text(encoding="utf-8")
    assert payload["limitations"]


def test_component_suggestions_are_persisted_for_future_reports(tmp_path):
    source = tmp_path / "panel.jpg"
    output_dir = tmp_path / "results"
    source.write_bytes(b"placeholder")
    output_dir.mkdir()
    overlay = output_dir / "panel_groundingdino_review.png"
    overlay.write_bytes(b"overlay")

    saved = save_component_suggestions(
        source,
        [{"display_name": "MCB", "confidence": 0.9, "review_required": True}],
        output_dir,
        overlay,
    )
    payload = json.loads(saved.read_text(encoding="utf-8"))

    assert payload["proposal_count"] == 1
    assert payload["proposals"][0]["display_name"] == "MCB"
    assert payload["overlay_image"] == overlay.name
    assert payload["review_required"] is True


def test_simple_pdf_report_starts_with_plain_language_summary_and_photos():
    report = {
        "generated_at_utc": "2026-12-15T12:00:00+00:00",
        "inspection": {"title": "Main MCC Panel"},
        "summary": {
            "photograph_count": 1,
            "expected_labels": 3,
            "labels_found_in_ocr": 2,
            "labels_to_review": 1,
            "reference_checks_completed": 1,
        },
        "photos": [{
            "filename": "panel.jpg",
            "ocr": {"word_count": 12},
            "reference_check": {
                "summary": {"expected_count": 3, "matched_count": 2, "review_count": 1},
                "results": [
                    {"expected_label": "W101", "status": "MATCHED"},
                    {"expected_label": "W102", "status": "NOT_FOUND_IN_OCR_REVIEW"},
                ],
                "unmatched_ocr_lines": ["K1"],
            },
        }],
        "warnings": [],
    }

    html = render_simple_inspection_report_html(report)
    assert "RESULT AT A GLANCE" in html
    assert "<table class='metrics'><tr>" in html
    assert "class='metric-value'>1</b><br>Photographs" in html
    assert "<span class='metric'>" not in html
    assert "2/3" in html
    assert "CHECK PHOTO" in html
    assert "Look for this label yourself" in html
    assert "does not verify physical connections" in html


def test_simple_report_images_have_explicit_bounded_dimensions(tmp_path):
    from desktop.services.inspection_reports import _simple_report_image_tag

    image_path = tmp_path / "wide-panel.png"
    Image.new("RGB", (1600, 900), "white").save(image_path)

    html = _simple_report_image_tag(image_path)

    assert "width='676' height='380'" in html
    assert "src='file:" in html


def test_pdf_export_creates_a_real_pdf_with_report_content(tmp_path, qapp):
    report = {
        "generated_at_utc": "2026-12-15T12:00:00+00:00",
        "inspection": {"title": "Panel PDF Test", "status": "IN_PROGRESS"},
        "summary": {
            "photograph_count": 1,
            "ocr_completed_count": 1,
            "total_words_read": 2,
            "reference_checks_completed": 0,
            "labels_found_in_ocr": 0,
            "labels_to_review": 0,
            "component_scans_completed": 0,
            "component_suggestions": 0,
        },
        "photos": [{
            "filename": "cabinet.jpg",
            "dimensions": {"width": 320, "height": 200},
            "file_size_bytes": 1234,
            "ocr": {
                "engine": "Tesseract",
                "engine_version": "5.4",
                "word_count": 2,
                "text": "W101\nK1",
            },
            "_source_path": "",
            "reference_check": None,
            "component_suggestions": None,
        }],
        "warnings": [],
        "limitations": ["Human verification is required."],
    }

    output = export_inspection_pdf(report, tmp_path / "panel.pdf")

    assert output.is_file()
    assert output.read_bytes().startswith(b"%PDF")
    assert output.stat().st_size > 100


def test_batch_manifest_is_included_in_portable_inspection_report(tmp_path, monkeypatch):
    _folder, _photo, results = _make_workspace(tmp_path, monkeypatch)
    manifest = {
        "schema_version": 1,
        "summary": {
            "total": 1,
            "ocr_success_count": 1,
            "ocr_failure_count": 0,
            "comparison_success_count": 1,
            "comparison_attempted_count": 1,
            "comparison_skipped_count": 0,
            "qc_success_count": 1,
            "photo_with_stage_errors_count": 0,
            "reference_name": "wire-list.csv",
            "reference_sha256": "f" * 64,
        },
        "photos": [{
            "image_name": "photo-a.jpg",
            "ocr_completed": True,
            "reference_completed": True,
            "qc_completed": True,
            "stage_errors": [],
        }],
    }
    (results / "batch_inspection_summary.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    report = build_inspection_report("inspection-demo")

    assert report["batch_processing"]["summary"]["ocr_success_count"] == 1
    assert report["photos"][0]["batch_processing"] == {
        "ocr_completed": True,
        "reference_completed": True,
        "qc_completed": True,
        "issue_stages": [],
    }
    html = render_inspection_report_html(report)
    assert "Last full-batch processing run" in html
    assert "Photos with issues: 0" in html

    output = export_inspection_json(report, tmp_path / "out" / "batch-report.json")
    exported = json.loads(output.read_text(encoding="utf-8"))
    assert exported["batch_processing"]["summary"]["reference_name"] == "wire-list.csv"
    assert exported["batch_processing"]["summary"]["reference_sha256"] == "f" * 64
    assert str(tmp_path) not in output.read_text(encoding="utf-8")



def test_report_includes_human_visual_review_decisions(tmp_path, monkeypatch):
    from desktop.services.vision_review import vision_observation_identity

    _folder, photo, results = _make_workspace(tmp_path, monkeypatch)
    observation = {
        "category": "appearance",
        "observation": "A damaged-looking wire covering is visible.",
        "visual_evidence": "The insulation surface appears irregular.",
        "visibility": "PARTIAL",
        "visible_text": "",
        "follow_up": "Inspect the wire at close range.",
        "ocr_relation": "NOT_APPLICABLE",
        "reference_relation": "NOT_APPLICABLE",
    }
    observation_id, fingerprint = vision_observation_identity(observation, 0)
    (results / "photo-a_vision_review.json").write_text(json.dumps({
        "schema_version": 1,
        "model": "qwen3-vl:2b",
        "summary": "One possible wire appearance issue.",
        "observations": [observation],
    }), encoding="utf-8")
    sqlite_store.save_vision_observation_review(
        "inspection-demo", photo.name, observation_id, fingerprint,
        status="CONFIRMED", reviewer="Technician", note="Checked against close-up photo.",
    )

    report = build_inspection_report("inspection-demo")
    summary = report["summary"]
    saved_observation = report["photos"][0]["vision_review"]["observations"][0]

    assert summary["vision_observations"] == 1
    assert summary["vision_observations_confirmed"] == 1
    assert summary["vision_observations_open"] == 0
    assert saved_observation["review_status"] == "CONFIRMED"
    assert saved_observation["reviewer"] == "Technician"
    assert saved_observation["review_note"] == "Checked against close-up photo."
    html = render_simple_inspection_report_html(report)
    assert "Local visual AI observations" in html
    assert "CONFIRMED" in html
