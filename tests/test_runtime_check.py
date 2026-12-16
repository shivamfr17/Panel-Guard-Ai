from desktop.services.runtime_check import (
    EXPECTED_VLM_MODEL,
    check_groundingdino_runtime,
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


def test_runtime_reports_torch_cuda_even_when_ultralytics_is_missing(monkeypatch):
    import sys
    from types import SimpleNamespace
    import desktop.services.runtime_check as runtime_check

    fake_torch = SimpleNamespace(
        __version__="test-cuda",
        cuda=SimpleNamespace(
            is_available=lambda: True,
            current_device=lambda: 0,
            get_device_name=lambda index: "Test GPU",
        ),
        empty=lambda shape, device: object(),
    )
    monkeypatch.setattr(
        runtime_check.importlib.util,
        "find_spec",
        lambda name: object() if name == "torch" else None,
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)

    result = check_yolo_runtime()

    assert result.available is False
    assert result.status == "PYTORCH GPU READY; YOLO MISSING"
    assert any("Test GPU" in detail for detail in result.details)
    assert any("Ultralytics is not installed" in detail for detail in result.details)



def test_yolo_runtime_reports_missing_trained_panel_checkpoint(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    import desktop.services.runtime_check as runtime_check

    fake_torch = SimpleNamespace(
        __version__="test-cpu",
        cuda=SimpleNamespace(is_available=lambda: False),
        empty=lambda shape, device: object(),
    )
    monkeypatch.setattr(
        runtime_check.importlib.util,
        "find_spec",
        lambda name: object() if name in {"torch", "ultralytics"} else None,
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setattr(
        runtime_check, "yolo_model_path",
        lambda: tmp_path / "models" / "panel_components.pt",
    )

    result = check_yolo_runtime()

    assert result.installed is True
    assert result.available is False
    assert result.status == "MODEL MISSING"
    assert any("panel_components.pt" in detail for detail in result.details)
    assert any("cannot create trained model weights" in detail for detail in result.details)


def test_groundingdino_readiness_check_reports_missing_local_setup(monkeypatch, tmp_path):
    import desktop.services.runtime_check as runtime_check

    monkeypatch.setattr(runtime_check.importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(
        runtime_check,
        "groundingdino_paths",
        lambda: (tmp_path / "config.py", tmp_path / "model.pth"),
    )

    result = check_groundingdino_runtime()

    assert result.name == "Grounding DINO"
    assert result.available is False
    assert result.status == "SETUP INCOMPLETE"
    assert any("package is not installed" in item for item in result.details)
    assert any("Checkpoint is missing" in item for item in result.details)
