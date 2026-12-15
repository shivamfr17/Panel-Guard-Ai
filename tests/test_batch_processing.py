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
