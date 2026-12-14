import os

import pytest


@pytest.fixture(scope="module")
def qapp():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _build_window(monkeypatch, main_window):
    monkeypatch.setattr(main_window, "initialize_database", lambda: None)
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=100: [])
    return main_window.MainWindow()


def test_main_window_uses_compact_control_center_navigation(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        assert window.pages.count() == 5
        assert window.windowTitle() == "Panel Guard AI"
        assert window.dashboard_page is not None
        assert window.new_inspection_page is not None
        assert window.history_page is not None
        assert window.hardware_page is not None
        assert window.about_page is not None
        assert set(window.nav_buttons) == {0, 1, 2, 3, 4}
        assert window.nav_buttons[0].isChecked()
        assert "171A1D" in window.styleSheet()
        assert "76B900" in window.styleSheet()
        assert "font-size: 10.5pt" in window.styleSheet()
        assert "font-size: 20pt" in window.styleSheet()
        assert window.dashboard_page.recent_table.columnCount() == 3
        assert window.new_inspection_page.result_tabs.count() == 3
        assert [
            window.new_inspection_page.result_tabs.tabText(i) for i in range(3)
        ] == ["Text read", "Reference check", "Component suggestions"]
        assert window.new_inspection_page.file_list.count() == 0
        assert not window.new_inspection_page.ocr_button.isEnabled()
        assert not window.new_inspection_page.compare_button.isEnabled()
        assert "Suggest components" in window.new_inspection_page.component_button.text()
    finally:
        window.close()
        qapp.processEvents()


def test_navigation_buttons_switch_pages_and_keep_one_selection(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    monkeypatch.setattr(window.hardware_page, "refresh", lambda: None)
    try:
        window.navigate_to(1)
        assert window.pages.currentIndex() == 1
        assert window.topbar_title.text() == "New inspection"
        assert window.nav_buttons[1].isChecked()
        assert sum(button.isChecked() for button in window.nav_buttons.values()) == 1

        window.navigate_to(3)
        assert window.pages.currentIndex() == 3
        assert window.topbar_title.text() == "Settings"
        assert window.nav_buttons[3].isChecked()
        assert sum(button.isChecked() for button in window.nav_buttons.values()) == 1
    finally:
        window.close()
        qapp.processEvents()


def test_history_search_filters_rows(monkeypatch, qapp):
    from desktop.app import main_window

    monkeypatch.setattr(main_window, "list_inspections", lambda limit=100: [])
    page = main_window.InspectionHistoryPage()
    try:
        page._rows = [
            {
                "title": "Motor Control Panel",
                "photo_count": 3,
                "status": "IN_PROGRESS",
                "created_at": "2026-12-14T10:00:00+00:00",
            },
            {
                "title": "Pump Starter Cabinet",
                "photo_count": 1,
                "status": "IN_PROGRESS",
                "created_at": "2026-12-13T10:00:00+00:00",
            },
        ]
        page.search.setText("motor")
        assert page.records.rowCount() == 1
        assert page.records.item(0, 0).text() == "Motor Control Panel"
        page.search.clear()
        assert page.records.rowCount() == 2
    finally:
        page.close()
