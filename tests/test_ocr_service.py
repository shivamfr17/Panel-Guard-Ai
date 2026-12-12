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
