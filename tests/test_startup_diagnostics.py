import pytest

from desktop.app.diagnostics import run_startup_self_check
from desktop.services import local_ai, runtime_check


@pytest.mark.parametrize("failed", [None, "grounding", "qwen", "ocr"])
def test_startup_requires_every_active_engine(tmp_path, monkeypatch, failed):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    calls = []

    def probe(model, request, timeout):
        calls.append(model)
        assert request == {"probe": True}
        if failed == model:
            raise RuntimeError("missing model")
        return True

    def ocr():
        if failed == "ocr":
            raise RuntimeError("missing language")
        return {"version": "5", "path": "private"}

    monkeypatch.setattr(local_ai, "run_model", probe)
    monkeypatch.setattr(runtime_check, "configure_tesseract", ocr)
    result = run_startup_self_check()
    assert calls == ["grounding", "qwen"]
    assert result["ok"] is (failed is None)
    checks = {item["name"]: item for item in result["checks"]}
    for name in ("user_data_directory", "user_data_writable", "sqlite_database", "qt_runtime"):
        assert checks[name]["ok"]
    assert checks["tesseract_ocr"]["ok"] is (failed != "ocr")
    assert checks["Grounding DINO"]["ok"] is (failed != "grounding")
    assert checks["Qwen3-VL 2B"]["ok"] is (failed != "qwen")
