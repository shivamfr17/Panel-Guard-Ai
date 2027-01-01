import json
from pathlib import Path

import pytest

from scripts.ocr_benchmark import (
    edit_distance,
    evaluate_manifest,
    normalize_text,
    text_metrics,
)


def test_normalize_text_uses_unicode_and_whitespace_normalization():
    assert normalize_text("  Ｗ１０１\n  24V ") == "w101 24v"


@pytest.mark.parametrize(
    "reference,hypothesis,expected",
    [
        ("kitten", "sitting", 3),
        ("", "", 0),
        ("", "extra", 5),
        ("same words", "same words", 0),
    ],
)
def test_edit_distance(reference, hypothesis, expected):
    assert edit_distance(reference, hypothesis) == expected


def test_text_metrics_calculates_character_and_word_error_rates():
    metrics = text_metrics("K1 W101", "K1 W10I")
    assert metrics["character_errors"] == 1
    assert metrics["word_errors"] == 1
    assert metrics["cer"] > 0
    assert metrics["wer"] == 0.5


def test_evaluate_manifest_writes_json_and_csv_and_computes_label_recall(tmp_path):
    image = tmp_path / "panel.png"
    image.write_bytes(b"placeholder image bytes")
    manifest = tmp_path / "ground_truth.jsonl"
    manifest.write_text(
        json.dumps({
            "image": "panel.png",
            "expected_text": "K1 W101 24V",
            "expected_labels": ["K1", "W101", "Q2"],
        }) + "\n",
        encoding="utf-8",
    )

    def fake_runner(image_path, output_dir):
        assert Path(image_path) == image
        assert Path(output_dir).is_dir()
        return {"text": "K1 W101 24V", "engine_version": "5.4.0"}

    result = evaluate_manifest(manifest, tmp_path / "out", runner=fake_runner)

    assert result["image_count"] == 1
    assert result["cer"] == 0
    assert result["wer"] == 0
    assert result["label_recall"] == pytest.approx(2 / 3)
    assert result["results"][0]["missing_labels"] == ["q2"]
    assert (tmp_path / "out" / "ocr_benchmark.json").is_file()
    assert (tmp_path / "out" / "ocr_benchmark.csv").is_file()


@pytest.mark.parametrize(
    "manifest_text, message",
    [
        ("not json\n", "not valid JSON"),
        (json.dumps({"image": "panel.png"}) + "\n", "expected_text"),
        (json.dumps({"image": "panel.png", "expected_text": "x", "expected_labels": "K1"}) + "\n", "expected_labels"),
        ("", "no image records"),
    ],
)
def test_manifest_validation_errors_are_clear(tmp_path, manifest_text, message):
    manifest = tmp_path / "bad.jsonl"
    manifest.write_text(manifest_text, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        evaluate_manifest(manifest, tmp_path / "out", runner=lambda *_: {})


def test_labels_require_whole_identifiers_and_separate_occurrences(tmp_path):
    (tmp_path / "photo.jpg").touch()
    manifest = tmp_path / "labels.jsonl"
    manifest.write_text(json.dumps(dict(image="photo.jpg", expected_text="K1 K1 X1 W2 W3 24 V",
                                        expected_labels=["K1", "K1", "X1", "W2", "W3", "24 V"])))
    report = evaluate_manifest(manifest, tmp_path / "out",
                               runner=lambda *_: {"text": "K10 K1 X1:2 W20 W3 24 V"})
    assert report["label_recall"] == .5
    assert report["results"][0]["missing_labels"] == ["k1", "x1", "w2"]
