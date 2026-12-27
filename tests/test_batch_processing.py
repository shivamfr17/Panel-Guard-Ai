from pathlib import Path

import pytest

from desktop.services.batch_processing import run_batch_ocr


def test_batch_ocr_processes_every_photo_and_returns_results(tmp_path):
    images = [tmp_path / "one.jpg", tmp_path / "two.jpg"]
    calls = []

    def fake_ocr(image_path, output_dir):
        calls.append((Path(image_path).name, Path(output_dir)))
        return {"text": Path(image_path).stem, "word_count": 1}

    result = run_batch_ocr(images, tmp_path / "results", ocr_runner=fake_ocr)

    assert [name for name, _ in calls] == ["one.jpg", "two.jpg"]
    assert all(folder == tmp_path / "results" for _, folder in calls)
    assert result["total"] == 2
    assert result["success_count"] == 2
    assert result["failure_count"] == 0
    assert [item["result"]["text"] for item in result["results"]] == ["one", "two"]


def test_batch_ocr_continues_after_one_photo_fails(tmp_path):
    images = [tmp_path / "good.jpg", tmp_path / "bad.jpg", tmp_path / "also-good.jpg"]
    completed = []

    def fake_ocr(image_path, output_dir):
        name = Path(image_path).name
        if name == "bad.jpg":
            raise ValueError("corrupt image")
        completed.append(name)
        return {"word_count": 2}

    result = run_batch_ocr(images, tmp_path / "results", ocr_runner=fake_ocr)

    assert completed == ["good.jpg", "also-good.jpg"]
    assert result["success_count"] == 2
    assert result["failure_count"] == 1
    assert result["errors"] == [{
        "image_path": str(images[1]),
        "error": "ValueError: corrupt image",
    }]


def test_batch_ocr_rejects_empty_photo_list(tmp_path):
    with pytest.raises(ValueError, match="at least one photograph"):
        run_batch_ocr([], tmp_path / "results")


def test_batch_ocr_returns_failure_for_unexpected_per_photo_error(tmp_path):
    def fake_ocr(image_path, output_dir):
        raise RuntimeError("OCR engine unavailable")

    result = run_batch_ocr([tmp_path / "panel.jpg"], tmp_path / "results", ocr_runner=fake_ocr)

    assert result["success_count"] == 0
    assert result["failure_count"] == 1
    assert "OCR engine unavailable" in result["errors"][0]["error"]


def _fake_ocr_factory(output_dir, failing=()):
    def fake_ocr(image_path, _destination):
        path = Path(image_path)
        if path.name in failing:
            raise ValueError("bad image")
        payload = output_dir / f"{path.stem}_ocr.json"
        payload.write_text('{"text":"W101","words":[]}', encoding="utf-8")
        return {"json_path": str(payload), "text": "W101", "word_count": 1}
    return fake_ocr


def test_full_batch_runs_ocr_reference_and_qc_and_writes_manifest(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    images = [tmp_path / "panel_a.jpg", tmp_path / "panel_b.jpg"]
    reference = tmp_path / "wires.csv"
    reference.write_text("expected_label\nW101\n", encoding="utf-8")
    compare_calls = []
    qc_calls = []
    progress = []

    def fake_compare(ocr_json, reference_path):
        compare_calls.append((Path(ocr_json).name, Path(reference_path).name))
        return {"ocr_source": Path(ocr_json).name, "summary": {"matched_count": 1}}

    def fake_qc(ocr_json, comparison_path):
        qc_calls.append((Path(ocr_json).name, Path(comparison_path).name if comparison_path else None))
        return {"summary": {"finding_count": 0}, "findings": []}

    batch = run_batch_inspection(
        images,
        results_dir,
        reference_path=reference,
        ocr_runner=_fake_ocr_factory(results_dir),
        comparison_runner=fake_compare,
        qc_runner=fake_qc,
        progress_callback=lambda stage, index, total, filename: progress.append(
            (stage, index, total, filename)
        ),
    )

    assert progress == [
        ("OCR", 1, 2, "panel_a.jpg"),
        ("Reference", 1, 2, "panel_a.jpg"),
        ("QC", 1, 2, "panel_a.jpg"),
        ("OCR", 2, 2, "panel_b.jpg"),
        ("Reference", 2, 2, "panel_b.jpg"),
        ("QC", 2, 2, "panel_b.jpg"),
    ]
    assert batch["summary"]["total"] == 2
    assert batch["summary"]["ocr_success_count"] == 2
    assert batch["summary"]["comparison_success_count"] == 2
    assert batch["summary"]["comparison_attempted_count"] == 2
    assert batch["summary"]["qc_success_count"] == 2
    import hashlib
    assert batch["summary"]["reference_sha256"] == hashlib.sha256(reference.read_bytes()).hexdigest()
    assert len(compare_calls) == len(qc_calls) == 2
    assert Path(batch["manifest_path"]).is_file()
    assert len(batch["manifest"]["photos"]) == 2
    assert (results_dir / "panel_a_ocr_reference_comparison.json").is_file()
    assert (results_dir / "panel_a_qc_review.json").is_file()


def test_full_batch_isolates_ocr_and_reference_failures_and_still_runs_qc(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    images = [tmp_path / "good.jpg", tmp_path / "bad.jpg", tmp_path / "reference_error.jpg"]
    reference = tmp_path / "reference.csv"
    reference.write_text("expected_label\nW101\n", encoding="utf-8")
    qc_calls = []

    def fake_compare(ocr_json, _reference):
        if Path(ocr_json).stem == "reference_error_ocr":
            raise ValueError("comparison failed")
        return {"ocr_source": Path(ocr_json).name}

    def fake_qc(ocr_json, comparison_path):
        qc_calls.append((Path(ocr_json).name, comparison_path is not None))
        return {"summary": {"finding_count": 0}, "findings": []}

    batch = run_batch_inspection(
        images,
        results_dir,
        reference_path=reference,
        ocr_runner=_fake_ocr_factory(results_dir, failing={"bad.jpg"}),
        comparison_runner=fake_compare,
        qc_runner=fake_qc,
    )

    assert batch["summary"]["ocr_success_count"] == 2
    assert batch["summary"]["comparison_success_count"] == 1
    assert batch["summary"]["comparison_attempted_count"] == 2
    assert batch["summary"]["qc_success_count"] == 2
    assert [row[0] for row in qc_calls] == ["good_ocr.json", "reference_error_ocr.json"]
    assert {error["stage"] for error in batch["errors"]} == {"OCR", "REFERENCE"}
    assert batch["summary"]["photo_with_stage_errors_count"] == 2


def test_full_batch_without_reference_still_runs_qc_and_removes_stale_comparison(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    image = tmp_path / "panel.jpg"
    stale = results_dir / "panel_ocr_reference_comparison.json"
    stale.write_text('{"stale": true}', encoding="utf-8")
    qc_arguments = []

    def fake_qc(ocr_json, comparison_path):
        qc_arguments.append(comparison_path)
        return {"summary": {"finding_count": 0}, "findings": []}

    batch = run_batch_inspection(
        [image],
        results_dir,
        ocr_runner=_fake_ocr_factory(results_dir),
        qc_runner=fake_qc,
    )

    assert batch["summary"]["ocr_success_count"] == 1
    assert batch["summary"]["comparison_attempted_count"] == 0
    assert batch["summary"]["comparison_skipped_count"] == 1
    assert batch["summary"]["qc_success_count"] == 1
    assert qc_arguments == [None]
    assert not stale.exists()


def test_full_batch_rejects_missing_reference_before_processing(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    with pytest.raises(ValueError, match="reference file"):
        run_batch_inspection(
            [tmp_path / "panel.jpg"],
            tmp_path / "results",
            reference_path=tmp_path / "missing.csv",
            ocr_runner=lambda *_: pytest.fail("OCR must not start"),
        )


def test_full_batch_creates_colour_coded_photo_overlay(tmp_path):
    from PIL import Image
    from desktop.services.batch_processing import run_batch_inspection

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    photo = tmp_path / "panel.jpg"
    Image.new("RGB", (120, 80), "white").save(photo)
    reference = tmp_path / "reference.csv"
    reference.write_text("expected_label\nW101\n", encoding="utf-8")

    def fake_ocr(image_path, output_dir):
        output = Path(output_dir) / "panel_ocr.json"
        output.write_text(
            '{"words":[{"text":"W101","confidence":96,"block":1,"paragraph":1,"line":1,'
            '"box":{"x":10,"y":15,"width":40,"height":14}},'
            '{"text":"K1","confidence":95,"block":1,"paragraph":1,"line":2,'
            '"box":{"x":10,"y":45,"width":20,"height":12}}]}',
            encoding="utf-8",
        )
        return {"json_path": output, "text": "W101\nK1", "word_count": 2}

    def fake_compare(_ocr_path, _reference_path):
        return {
            "summary": {"expected_count": 1, "matched_count": 1, "review_count": 0,
                        "unmatched_ocr_line_count": 1},
            "results": [{"expected_label": "W101", "status": "MATCHED", "ocr_lines": ["W101"]}],
            "unmatched_ocr_lines": ["K1"],
        }

    batch = run_batch_inspection(
        [photo], results_dir, reference_path=reference,
        ocr_runner=fake_ocr, comparison_runner=fake_compare,
        qc_runner=lambda *_: {"summary": {"finding_count": 0}, "findings": []},
    )
    overlay = results_dir / "panel_comparison_overlay.png"
    assert overlay.is_file()
    assert batch["results"][0]["comparison_overlay"] == str(overlay)


def test_full_batch_removes_stale_overlay_even_when_ocr_fails(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    results_dir = tmp_path / "results"
    results_dir.mkdir()
    photo = tmp_path / "panel.jpg"
    stale = results_dir / "panel_comparison_overlay.png"
    stale.write_bytes(b"old result")
    stale_vision = results_dir / "panel_vision_review.json"
    stale_vision.write_text('{"summary":"old visual result"}', encoding="utf-8")

    batch = run_batch_inspection(
        [photo], results_dir,
        ocr_runner=lambda *_: (_ for _ in ()).throw(ValueError("OCR failed")),
    )
    assert batch["summary"]["ocr_failure_count"] == 1
    assert not stale.exists()
    assert not stale_vision.exists()


def test_batch_preserves_previous_scan_after_failure(tmp_path):
    from desktop.services.batch_processing import run_batch_inspection

    for name in ("panel_ocr.json", "panel_comparison_overlay.png", "panel_qc_review.json"):
        (tmp_path / name).write_bytes(b"{}")

    def fail(*_):
        raise RuntimeError("engine unavailable")

    batch = run_batch_inspection([tmp_path / "panel.jpg"], tmp_path, ocr_runner=fail)
    assert batch["summary"]["ocr_success_count"] == 0
    assert batch["results"][0]["previous_scan_kept"]
    assert batch["results"][0]["ocr"] is None
    for name in ("panel_ocr.json", "panel_comparison_overlay.png", "panel_qc_review.json"):
        assert (tmp_path / name).read_bytes() == b"{}"
