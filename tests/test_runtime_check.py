from desktop.services.runtime_check import (
    EXPECTED_VLM_MODEL,
    check_ollama_runtime,
    check_tesseract_runtime,
    check_yolo_runtime,
)


def test_expected_vlm_is_the_selected_model():
    assert EXPECTED_VLM_MODEL == "qwen3-vl:2b"


def test_tesseract_check_returns_a_structured_result(monkeypatch):
    import desktop.services.runtime_check as runtime_check

    monkeypatch.setattr(
        runtime_check, "configure_tesseract",
        lambda: {"path": "tesseract", "version": "5.4.0", "language": "eng"},
    )
    result = check_tesseract_runtime()
    assert result.name == "Tesseract OCR"
    assert result.available is True
    assert result.status == "READY"


def test_yolo_check_returns_a_structured_result():
    result = check_yolo_runtime()
    assert result.name == "YOLO / PyTorch"
    assert result.status
    assert isinstance(result.details, list)


def test_ollama_unavailable_is_reported_without_crashing(monkeypatch):
    import urllib.request

    def fail(*args, **kwargs):
        raise OSError("service unavailable")

    monkeypatch.setattr(urllib.request, "urlopen", fail)
    result = check_ollama_runtime(timeout_seconds=0.01)
    assert result.name == "Ollama / Qwen3-VL 2B"
    assert result.available is False
