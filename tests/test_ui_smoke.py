import os

import pytest


@pytest.fixture(scope="module")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_main_window_constructs_and_exposes_six_navigation_pages(monkeypatch, qapp):
    from desktop.app import main_window

    monkeypatch.setattr(main_window, "initialize_database", lambda: None)
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=100: [])

    window = main_window.MainWindow()
    try:
        assert window.pages.count() == 6
        assert window.windowTitle() == "Panel Guard AI"
        assert window.dashboard_page is not None
        assert window.new_inspection_page is not None
        assert window.history_page is not None
        assert window.hardware_page is not None
        assert window.new_inspection_page.result_tabs.count() == 3
    finally:
        window.close()
        qapp.processEvents()
