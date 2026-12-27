import json
import os
import stat

import pytest
from PIL import Image
import pytesseract

from desktop.services import ocr_service


def _mock_engine(monkeypatch, languages=("eng",)):
    monkeypatch.setattr(pytesseract, "get_tesseract_version", lambda: "5.4.0")
    monkeypatch.setattr(
        pytesseract, "get_languages", lambda config="": list(languages)
    )


def test_configure_tesseract_uses_explicit_environment_path(tmp_path, monkeypatch):
    executable = tmp_path / "tesseract.exe"
    executable.write_bytes(b"test executable")
    if os.name != "nt":
        executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("TESSERACT_CMD", str(executable))
    monkeypatch.setattr(ocr_service.shutil, "which", lambda name: None)
    _mock_engine(monkeypatch)

    result = ocr_service.configure_tesseract()

    assert result["path"] == str(executable)
    assert result["version"] == "5.4.0"
    assert result["language"] == "eng"
    assert pytesseract.pytesseract.tesseract_cmd == str(executable)


def test_configure_tesseract_reports_missing_english_data(tmp_path, monkeypatch):
    executable = tmp_path / "tesseract.exe"
    executable.write_bytes(b"test executable")
    if os.name != "nt":
        executable.chmod(executable.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("TESSERACT_CMD", str(executable))
    monkeypatch.setattr(ocr_service.shutil, "which", lambda name: None)
    _mock_engine(monkeypatch, languages=("osd",))

    with pytest.raises(RuntimeError, match="English language data"):
        ocr_service.configure_tesseract()


def test_configure_tesseract_gives_actionable_error_when_not_found(monkeypatch):
    monkeypatch.delenv("TESSERACT_CMD", raising=False)
    monkeypatch.setattr(ocr_service, "_candidate_tesseract_paths", lambda: [])

    with pytest.raises(RuntimeError, match="TESSERACT_CMD"):
        ocr_service.configure_tesseract()


def test_ocr_saves_json_and_annotation_without_changing_original(tmp_path, monkeypatch):
    source = tmp_path / "panel.png"
    Image.new("RGB", (120, 80), "white").save(source)
    original_bytes = source.read_bytes()
    output = tmp_path / "results"
    monkeypatch.setattr(
        ocr_service, "configure_tesseract",
        lambda: {"path": "fake-tesseract", "version": "5.4.0", "language": "eng"},
    )
    monkeypatch.setattr(
        pytesseract, "image_to_data",
        lambda *args, **kwargs: {
            "text": ["K1", ""],
            "conf": ["92.5", "-1"],
            "left": [10, 0], "top": [12, 0],
            "width": [20, 0], "height": [12, 0],
            "block_num": [1, 0], "par_num": [1, 0], "line_num": [1, 0],
        },
    )

    result = ocr_service.run_tesseract_ocr(source, output)

    payload = json.loads(result["json_path"].read_text(encoding="utf-8"))
    assert result["word_count"] == 1
    assert result["text"] == "K1"
    assert result["words"][0]["text"] == "K1"
    assert result["words"][0]["confidence"] == 92.5
    assert payload["engine_version"] == "5.4.0"
    assert result["annotated_path"].is_file()
    assert source.read_bytes() == original_bytes


def test_panel_scan_filters_noise_and_restores_original_coordinates(tmp_path, monkeypatch):
    photo = tmp_path / "cabinet.png"
    Image.new("RGB", (640, 320), "white").save(photo)
    monkeypatch.setattr(ocr_service, "configure_tesseract",
                        lambda: {"path": "test", "version": "5", "language": "eng"})

    def scan(image, **options):
        assert image.size == (1280, 640)
        assert "--psm 11" in options["config"]
        return {
            "text": ["W101", "—", "ee", "4", "L2", "24V", "K1", "®", "PE"],
            "conf": [91, 99, 95, 52, 87, 80, 30, 96, 96],
            "left": [60] * 9, "top": [120] * 9, "width": [90] * 9, "height": [24] * 9,
        }

    monkeypatch.setattr(pytesseract, "image_to_data", scan)
    result = ocr_service.run_tesseract_ocr(photo, tmp_path)
    assert result["text"] == "W101 L2 24V PE"
    assert result["words"][0]["box"] == {"x": 30, "y": 60, "width": 45, "height": 12}
    saved = json.loads(result["json_path"].read_text(encoding="utf-8"))
    assert saved["text"] == result["text"]
    assert saved["word_count"] == 4


@pytest.mark.parametrize("text", ["—", "®", "ee", "aa", "3=", "l|", "x", "eee", "!", "."])
def test_symbol_noise_is_rejected_even_with_high_confidence(text):
    assert not ocr_service.plausible_label(text, 98)


def test_locked_json_restores_previous_annotation(tmp_path, monkeypatch):
    from pathlib import Path

    source = tmp_path / "panel.png"
    Image.new("RGB", (320, 150), "white").save(source)
    monkeypatch.setattr(ocr_service, "configure_tesseract",
                        lambda: {"path": "test", "version": "5", "language": "eng"})
    monkeypatch.setattr(pytesseract, "image_to_data", lambda *_args, **_kwargs: {"text": []})
    result = tmp_path / "panel_ocr.json"
    preview = tmp_path / "panel_ocr_annotated.png"
    result.write_bytes(b"{}")
    preview.write_bytes(b"previous annotation")
    replace = Path.replace

    def locked(path, destination):
        if destination == result:
            raise PermissionError("locked")
        return replace(path, destination)

    monkeypatch.setattr(Path, "replace", locked)
    with pytest.raises(PermissionError):
        ocr_service.run_tesseract_ocr(source, tmp_path)
    assert result.read_bytes() == b"{}"
    assert preview.read_bytes() == b"previous annotation"
