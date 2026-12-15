from desktop.app.diagnostics import run_startup_self_check


def test_startup_self_check_initializes_local_database_and_reports_optional_ocr(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    result = run_startup_self_check()

    assert result["application"] == "Panel Guard AI"
    assert result["ok"] is True
    checks = {item["name"]: item for item in result["checks"]}
    assert checks["user_data_directory"]["ok"] is True
    assert checks["user_data_writable"]["ok"] is True
    assert checks["sqlite_database"]["ok"] is True
    assert checks["qt_runtime"]["ok"] is True
    # OCR availability depends on the host machine, but is never a blocking check.
    assert "tesseract_ocr" in checks
