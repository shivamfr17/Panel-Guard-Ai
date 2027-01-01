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
    monkeypatch.setattr(main_window.HardwareDiagnosticsPage, "refresh", lambda self: None)
    return main_window.MainWindow()


def test_workspace_pages_fit_viewport_without_horizontal_scrolling(monkeypatch, qapp):
    from PySide6.QtCore import Qt
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        window.resize(1160, 760)
        window.navigate_to(1)
        window.show()
        qapp.processEvents()

        # The inspection workflow is a stack of independent pages, not a
        # page wrapped in a vertically scrolling workflow canvas.
        inspection_page = window.pages.widget(1)
        assert isinstance(inspection_page, main_window.NewInspectionPage)
        assert isinstance(inspection_page.blueprint_stack, main_window.QStackedWidget)
        assert inspection_page.blueprint_stack.count() == 12
        assert inspection_page.width() <= window.pages.width() + 1

        for index in (0, 2, 3):
            scroll_area = window.pages.widget(index)
            assert isinstance(scroll_area, main_window.QScrollArea)
            assert scroll_area.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            assert scroll_area.horizontalScrollBar().maximum() == 0
    finally:
        window.close()
        qapp.processEvents()


def test_tinted_icons_do_not_mutate_the_shared_icon_cache(qapp):
    from desktop.app import main_window

    cached_icon = main_window.icon_pixmap("menu", 18)
    original_cache_key = cached_icon.cacheKey()
    button = main_window.QPushButton()
    main_window.set_button_icon(button, "menu", 18, color="#334155")

    assert not button.icon().isNull()
    assert main_window.icon_pixmap("menu", 18).cacheKey() == original_cache_key


def test_ctrl_mouse_wheel_is_not_treated_as_ui_zoom(qapp):
    from PySide6.QtCore import QPoint, QPointF, Qt
    from PySide6.QtGui import QWheelEvent
    from desktop.app.main_window import PreventControlWheelZoom

    guard = PreventControlWheelZoom()
    control_wheel = QWheelEvent(
        QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.ScrollUpdate, False,
    )
    normal_wheel = QWheelEvent(
        QPointF(10, 10), QPointF(10, 10), QPoint(0, 0), QPoint(0, 120),
        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.ScrollUpdate, False,
    )

    assert guard.eventFilter(qapp, control_wheel) is True
    assert control_wheel.isAccepted()
    assert guard.eventFilter(qapp, normal_wheel) is False


def test_industrial_shell_has_icon_rail_search_and_simple_dashboard(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        assert window.sidebar.width() == 202
        assert window.topbar_title.text() == "WORKSPACE  /  DASHBOARD"
        assert window.global_search.placeholderText() == "Find inspection…"
        assert all(button.toolTip() for button in window.nav_buttons.values())
        assert all(not button.icon().isNull() for button in window.nav_buttons.values())
        assert not window.back_button.icon().isNull()
        assert not window.menu_button.icon().isNull()
        assert len(window.global_search.actions()) >= 1

        assert window.dashboard_page.recent_table.columnCount() == 6
        assert window.dashboard_page.inspection_metric.value_label.text() == "0"
        assert window.dashboard_page.photo_metric.value_label.text() == "0"

        page = window.new_inspection_page
        assert "Grounding DINO" in page.wire_status.text() or "Choose a photo" in page.wire_status.text()
        assert all(
            not page.feature_tabs.tabIcon(index).isNull()
            for index in range(page.feature_tabs.count())
        )
        home = window.dashboard_page
        assert home.recent_table.columnCount() == 6
        assert home.recent_table.item(0, 0).text() == "No inspections saved yet"
        assert home.workflow_toggle.isChecked()
        home.workflow_toggle.click()
        assert home.workflow_guide.isHidden()
        for key, button in page.tool_actions.items():
            button.trigger()
            assert page.blueprint_stack.currentWidget() is page._blueprint_sections[key]
            assert button.isChecked()
        page.tool_actions["vision"].trigger()
        assert page._blueprint_sections["vision"].isAncestorOf(page.vision_button)
        assert page._blueprint_sections["vision"].isAncestorOf(page.vision_results)
        assert not page.add_button.icon().isNull()
        assert not page.phone_button.icon().isNull()
        assert page.component_button.text() == "Detect components"
        assert page.component_button.parentWidget() is page._blueprint_sections["defects"]
        assert page.ocr_button.text() == "Scan labels"
        assert page._blueprint_sections["preview"].isAncestorOf(page.ocr_button)
        assert page._blueprint_sections["labels"].isAncestorOf(page.blueprint_compare_button)
        assert page.preview_photo_selector.objectName() == "preview_photo_selector"
        assert page.reference_photo_button.text() == "Reference photo (optional)"
        assert page.reference_button.text() == "Upload CSV or Excel"
        assert page.export_pdf_button.text() == "Make a PDF report"

        window.toggle_sidebar()
        assert window.sidebar.width() == 58
        assert all(button.objectName() == "nav_icon_button" for button in window.nav_buttons.values())
        window.toggle_sidebar()
        assert window.sidebar.width() == 202
        assert all(button.objectName() == "nav_text_button" for button in window.nav_buttons.values())
    finally:
        window.close()
        qapp.processEvents()


def test_topbar_search_opens_filtered_inspection_history(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        window.global_search.setText("Motor Control")
        window.search_saved_inspections()
        assert window.pages.currentIndex() == 2
        assert window.history_page.search.text() == "Motor Control"
        assert window.topbar_title.text() == "WORKSPACE  /  INSPECTION HISTORY"
    finally:
        window.close()
        qapp.processEvents()


def test_icon_assets_exist_and_render_as_svg_pixmaps(qapp):
    from desktop.app.main_window import icon_pixmap

    required_icons = (
        "archive", "arrow-left", "book-open", "boxes", "braces",
        "brain-circuit", "camera", "check", "clipboard-check",
        "clock-arrow-up", "cpu", "discord", "download", "external-link",
        "file-search", "file-spreadsheet", "file-text", "folder-open",
        "github", "heart-handshake", "house", "image", "image-plus",
        "images", "info", "kofi", "menu", "pencil", "refresh-cw",
        "rotate-ccw", "scan-line", "scan-text", "search", "settings",
        "upload", "x",
    )
    for name in required_icons:
        pixmap = icon_pixmap(name, 24)
        assert not pixmap.isNull(), f"Icon did not render: {name}"
        image = pixmap.toImage()
        painted = [
            (x, y)
            for y in range(image.height())
            for x in range(image.width())
            if image.pixelColor(x, y).alpha() > 0
        ]
        assert painted, f"Icon rendered as a fully transparent image: {name}"
        left = min(x for x, _ in painted)
        right = max(x for x, _ in painted)
        top = min(y for _, y in painted)
        bottom = max(y for _, y in painted)
        assert right - left >= 11 and bottom - top >= 11, (
            f"Icon did not fill its viewBox correctly: {name}"
        )


def test_main_window_uses_pdf_style_separate_workflow_screens(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        assert window.pages.count() == 4
        assert window.windowTitle() == "Panel Guard AI"
        assert window.minimumWidth() == 980
        assert window.minimumHeight() == 640

        expected_pages = (
            window.dashboard_page,
            window.new_inspection_page,
            window.history_page,
            window.hardware_page,
        )
        for index, expected_page in enumerate(expected_pages):
            page_container = window.pages.widget(index)
            if index == 1:
                assert page_container is expected_page
                assert isinstance(page_container, main_window.NewInspectionPage)
            else:
                assert isinstance(page_container, main_window.QScrollArea)
                assert page_container.widgetResizable()
                assert page_container.widget() is expected_page

        assert window.dashboard_page is not None
        assert window.new_inspection_page is not None
        assert window.history_page is not None
        assert window.hardware_page is not None
        assert window.about_page is not None
        assert set(window.nav_buttons) == {0, 1, 2, 3, 4, 5}
        assert window.nav_buttons[0].isChecked()
        assert "F1F5F9" in window.styleSheet()
        assert "0F172A" in window.styleSheet()
        assert "0D9488" in window.styleSheet()
        assert "font-size: 10pt" in window.styleSheet()
        assert "font-size: 23pt" in window.styleSheet()
        assert "Segoe UI" in window.styleSheet()

        page = window.new_inspection_page
        assert page.phone_button.text().splitlines() == ["Internet", "6-digit code"]
        assert page.offline_phone_button.text().splitlines() == ["Same Wi-Fi", "QR code / IP address"]
        assert page.reference_photo_button.text() == "Reference photo (optional)"
        assert page.feature_tabs.count() == 9
        assert page.feature_tabs.tabBar().isHidden()
        assert isinstance(page.blueprint_stack, main_window.QStackedWidget)
        assert page.blueprint_stack.count() == 12
        assert page.blueprint_scroll is None
        assert page.workflow_scroll.isHidden()
        assert set(page._blueprint_sections) == {
            "upload", "preview", "defects", "defect_details", "reference",
            "processing", "results", "text_values", "report", "vision", "quality", "labels",
        }
        assert set(page._section_widgets) == set(range(9))
        assert set(page.workflow_buttons) == {
            "Upload photo", "Read all text", "Component detection", "Defect detection",
            "Compare with reference", "Results", "PDF report",
        }
        assert not page.wire_scan_button.isEnabled()
        assert "Grounding DINO" in page.wire_status.text() or "Choose a photo" in page.wire_status.text()
        assert page.wire_findings_table.columnCount() == 4
        assert page.processing_progress is not None
        assert page.advanced_tools.count() == 4

        workflow_destinations = (
            ("Upload photo", 0, "upload"),
            ("Read all text", 1, "preview"),
            ("Component detection", 4, "defects"),
            ("Defect detection", 6, "defect_details"),
            ("Compare with reference", 2, "reference"),
            ("Results", 7, "results"),
            ("PDF report", 8, "report"),
        )
        for label, tab_index, page_key in workflow_destinations:
            page.workflow_buttons[label].click()
            assert page.feature_tabs.currentIndex() == tab_index
            assert page.blueprint_stack.currentWidget() is page._blueprint_sections[page_key]

        page.advanced_tools.setCurrentIndex(1)
        assert page.feature_tabs.currentIndex() == 4
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["defects"]
        assert page.advanced_tools.currentIndex() == 0
        page.advanced_tools.setCurrentIndex(2)
        assert page.feature_tabs.currentIndex() == 6
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["defect_details"]
        assert page.advanced_tools.currentIndex() == 0
        page.advanced_tools.setCurrentIndex(3)
        assert page.feature_tabs.currentIndex() == 5
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["vision"]
        assert page.advanced_tools.currentIndex() == 0

        assert [page.feature_tabs.tabText(i) for i in range(9)] == [
            "01  Photos", "02  OCR", "03  Reference", "04  Review",
            "05  Components", "06  Visual AI", "07  Wire defects",
            "08  Results", "09  Reports",
        ]
        assert page.file_list.count() == 0
        assert not page.ocr_button.isEnabled()
        assert not page.batch_ocr_button.isEnabled()
        assert not page.full_batch_button.isEnabled()
        assert not page.compare_button.isEnabled()
        assert not page.qc_button.isEnabled()
        assert not page.vision_button.isEnabled()
        assert not page.qc_mark_reviewed_button.isEnabled()
        assert not page.qc_reopen_button.isEnabled()
        assert page.qc_review_table.columnCount() == 4
        assert page.component_button.text() == "Detect components"
        assert "Qwen3-VL" in page.vision_button.text()
        assert not page.vision_observation_selector.isEnabled()
        assert not page.vision_confirm_button.isEnabled()
        assert not page.vision_dismiss_button.isEnabled()
        assert not page.vision_reopen_button.isEnabled()
        assert not page.export_pdf_button.isEnabled()
        assert not page.export_json_button.isEnabled()
        assert page.original_preview_button.isCheckable()
        assert page.marked_preview_button.isCheckable()

        page._focus_blueprint_section("defects")
        page.tool_actions["preview"].trigger()
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["preview"]
    finally:
        window.close()
        qapp.processEvents()


def test_reference_photo_upload_is_saved_and_previewed(monkeypatch, qapp, tmp_path):
    from PIL import Image
    from desktop.app import main_window

    source = tmp_path / "reference-panel.png"
    Image.new("RGB", (96, 64), (40, 90, 120)).save(source)
    folder = tmp_path / "inspection-demo"
    folder.mkdir()
    monkeypatch.setattr(
        main_window.QFileDialog, "getOpenFileName",
        lambda *args, **kwargs: (str(source), ""),
    )
    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = folder
        page.choose_reference_photo()
        assert page.reference_photo_path is not None
        assert page.reference_photo_path.is_file()
        assert page.reference_photo_path.parent == folder / "references" / "photos"
        assert "reference-panel.png" in page.reference_photo_label.text()
        assert not page.reference_photo_preview.pixmap().isNull()
    finally:
        page.close()


def test_wire_candidate_table_shows_only_wire_related_suggestions(qapp):
    from desktop.app import main_window

    page = main_window.NewInspectionPage()
    try:
        page._update_wire_findings([
            {
                "class_name": "cut_wire", "display_name": "Cut wire",
                "predicted_phrase": "cut wire", "confidence": 0.87,
                "x1": 10, "y1": 20, "x2": 110, "y2": 90,
            },
            {
                "class_name": "contactor", "display_name": "Contactor",
                "predicted_phrase": "electrical contactor", "confidence": 0.95,
                "x1": 120, "y1": 30, "x2": 220, "y2": 130,
            },
        ])
        assert page.wire_findings_table.rowCount() == 1
        assert page.wire_findings_table.item(0, 0).text() == "Cut wire"
        assert page.wire_findings_table.item(0, 2).text() == "87.0%"
        assert "10.0, 20.0, 110.0, 90.0" in page.wire_findings_table.item(0, 3).text()
    finally:
        page.close()

def test_preview_can_switch_between_original_and_colour_coded_image(tmp_path, monkeypatch, qapp):
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem
    from desktop.app import main_window

    folder = tmp_path / "inspection"
    originals = folder / "originals"
    results = folder / "results"
    originals.mkdir(parents=True)
    results.mkdir()
    photo = originals / "panel.jpg"
    overlay = results / "panel_comparison_overlay.png"
    Image.new("RGB", (160, 100), "white").save(photo)
    Image.new("RGB", (160, 100), "green").save(overlay)

    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = folder
        item = QListWidgetItem(photo.name)
        item.setData(Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.file_list.setCurrentItem(item)

        page._set_preview_mode("original")
        assert page.selected_label.text() == "Photo 1 · Original"
        assert page.marked_preview_button.isEnabled()

        page._set_preview_mode("marked")
        assert page.selected_label.text() == "Photo 1 · Marked"
        assert page.marked_preview_button.isEnabled()
        assert page.preview.pixmap() is not None
        assert not page.preview.pixmap().isNull()
    finally:
        page.close()


def test_main_window_opens_saved_inspection_and_navigates_to_workspace(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    opened = []
    monkeypatch.setattr(
        window.new_inspection_page, "load_inspection",
        lambda inspection_id: opened.append(inspection_id),
    )
    try:
        window.open_inspection("inspection-42")
        assert opened == ["inspection-42"]
        assert window.pages.currentIndex() == 1
        assert window.topbar_title.text().startswith("WORKSPACE  /  INSPECTION")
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
        assert window.topbar_title.text().startswith("WORKSPACE  /  INSPECTION")
        assert window.nav_buttons[1].isChecked()
        assert sum(button.isChecked() for button in window.nav_buttons.values()) == 1

        window.navigate_to(3)
        assert window.pages.currentIndex() == 3
        assert window.topbar_title.text() == "WORKSPACE  /  GENERAL CONFIGURATION"
        assert window.nav_buttons[3].isChecked()
        assert sum(button.isChecked() for button in window.nav_buttons.values()) == 1
    finally:
        window.close()
        qapp.processEvents()


def test_dashboard_recent_inspection_opens_on_double_click(monkeypatch, qapp):
    from desktop.app import main_window

    opened = []
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=500: [{
        "id": "inspection-recent", "title": "Recent MCC", "photo_count": 2,
        "status": "IN_PROGRESS", "created_at": "2026-12-15T10:00:00+00:00",
    }])
    page = main_window.DashboardPage(lambda: None, lambda: None, opened.append)
    try:
        assert page.recent_table.item(0, 0).data(main_window.Qt.ItemDataRole.UserRole) == "inspection-recent"
        page.recent_table.cellDoubleClicked.emit(0, 0)
        assert opened == ["inspection-recent"]
    finally:
        page.close()


def test_history_open_button_resumes_selected_inspection(monkeypatch, qapp):
    from desktop.app import main_window

    opened = []
    rows = [{
        "id": "inspection-1", "title": "Panel A", "photo_count": 1,
        "status": "IN_PROGRESS", "created_at": "2026-12-15T10:00:00+00:00",
    }]
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=500: rows)
    page = main_window.InspectionHistoryPage(lambda inspection_id: opened.append(inspection_id))
    try:
        assert not page.open_button.isEnabled()
        page.records.selectRow(0)
        assert page.open_button.isEnabled()
        page.open_button.click()
        assert opened == ["inspection-1"]
    finally:
        page.close()


def test_load_inspection_restores_photos_and_saved_analysis(tmp_path, monkeypatch, qapp):
    import json
    from desktop.app import main_window

    folder = tmp_path / "inspection-1"
    originals = folder / "originals"
    results = folder / "results"
    originals.mkdir(parents=True)
    results.mkdir()
    photo = originals / "panel-photo.jpg"
    photo.write_bytes(b"photo-placeholder")
    ocr_path = results / "panel-photo_ocr.json"
    ocr_payload = {
        "schema_version": 1, "engine": "Tesseract", "engine_version": "5",
        "word_count": 1, "text": "W101",
        "words": [{"text": "W101", "confidence": 95, "block": 1, "paragraph": 1, "line": 1}],
    }
    ocr_path.write_text(json.dumps(ocr_payload), encoding="utf-8")
    comparison_path = results / "panel-photo_ocr_reference_comparison.json"
    comparison_payload = {
        "summary": {"expected_count": 1, "matched_count": 1, "review_count": 0,
                    "unmatched_ocr_line_count": 0},
        "results": [{"expected_label": "W101", "status": "MATCHED", "ocr_lines": ["W101"]}],
        "unmatched_ocr_lines": [],
    }
    comparison_path.write_text(json.dumps(comparison_payload), encoding="utf-8")
    component_path = results / "panel-photo_component_suggestions.json"
    component_path.write_text(json.dumps({
        "proposal_count": 1, "proposals": [{"display_name": "Contactor",
        "predicted_phrase": "contactor", "confidence": 0.8}],
    }), encoding="utf-8")
    reference_path = folder / "references" / "wire-list.csv"
    reference_path.parent.mkdir()
    reference_path.write_text("expected_label\\nW101\\n", encoding="utf-8")

    monkeypatch.setattr(main_window, "list_inspections", lambda limit=500: [{
        "id": "inspection-1", "title": "Main MCC Panel", "folder_path": str(folder),
        "photo_count": 1, "status": "IN_PROGRESS",
    }])
    monkeypatch.setattr(main_window, "list_inspection_photos", lambda inspection_id: [
        {"original_path": str(photo), "filename": photo.name, "imported_at": "2026-12-15"},
    ])
    monkeypatch.setattr(
        main_window, "load_reference_document",
        lambda workspace: (reference_path, {"label_count": 1}),
    )
    vision_payload = {"schema_version": 1, "summary": "Saved visual note", "observations": []}
    qc_payload = {
        "summary": {"finding_count": 1, "reviewed_count": 0, "open_count": 1},
        "findings": [{
            "id": "QC-0001", "fingerprint": "a" * 64, "code": "LOW_OCR_CONFIDENCE",
            "title": "Low OCR score", "evidence": "W101", "guidance": "Check photo.",
            "review_status": "OPEN", "reviewer": "", "review_note": "",
        }],
    }
    monkeypatch.setattr(main_window, "load_vision_review", lambda path: vision_payload)
    monkeypatch.setattr(main_window, "list_vision_observation_reviews", lambda *args: [])
    monkeypatch.setattr(main_window, "load_qc_review", lambda path: qc_payload)
    monkeypatch.setattr(main_window, "list_qc_finding_reviews", lambda *args: [{
        "finding_id": "QC-0001", "finding_fingerprint": "a" * 64,
        "status": "REVIEWED", "reviewer": "Test reviewer",
        "note": "Checked against original", "reviewed_at": "2026-12-15T10:00:00+00:00",
    }])

    page = main_window.NewInspectionPage()
    try:
        loaded = page.load_inspection("inspection-1")
        image_key = str(photo.resolve())
        assert loaded == 1
        assert page.active_inspection_id == "inspection-1"
        assert page.current_inspection_title == "Main MCC Panel"
        assert page.title_input.text() == "Main MCC Panel"
        assert page.file_list.count() == 1
        assert page.file_list.item(0).data(main_window.Qt.ItemDataRole.UserRole) == image_key
        assert page.ocr_results_by_image[image_key] == str(ocr_path)
        assert "W101" in page.ocr_html_by_image[image_key]
        assert image_key in page.comparison_output_by_image
        assert "Contactor" in page.component_output_by_image[image_key]
        assert page.reference_path == reference_path
        assert "Saved visual note" in page.vision_review_html_by_image[image_key]
        assert page.qc_review_payload_by_image[image_key]["summary"]["reviewed_count"] == 1
        assert page.qc_review_table.rowCount() == 1
        assert page.qc_review_table.item(0, 2).text() == "REVIEWED"
        assert page.ocr_button.isEnabled()
        assert page.full_batch_button.isEnabled()
        assert page.export_json_button.isEnabled()
    finally:
        page.close()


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



def test_new_inspection_can_save_workspace_name(monkeypatch, qapp):
    from pathlib import Path
    from desktop.app import main_window

    saved = []
    monkeypatch.setattr(
        main_window,
        "update_inspection_title",
        lambda inspection_id, title: saved.append((inspection_id, title)),
    )
    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = Path("inspection-demo")
        page.current_inspection_title = "Old name"
        page.title_input.setText("Main MCC Panel")
        page._save_inspection_title()

        assert saved == [("inspection-demo", "Main MCC Panel")]
        assert page.current_inspection_title == "Main MCC Panel"
        assert "Main MCC Panel" in page.info_label.text()
    finally:
        page.close()


def test_history_rename_button_updates_selected_workspace(monkeypatch, qapp):
    from desktop.app import main_window

    rows = [{
        "id": "inspection-1",
        "title": "Old panel name",
        "photo_count": 2,
        "status": "IN_PROGRESS",
        "created_at": "2026-12-14T10:00:00+00:00",
        "updated_at": "2026-12-14T10:00:00+00:00",
    }]
    renamed = []
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=500: rows)
    monkeypatch.setattr(
        main_window,
        "update_inspection_title",
        lambda inspection_id, title: (
            renamed.append((inspection_id, title)),
            rows[0].update({"title": title.strip()}),
        ),
    )
    monkeypatch.setattr(
        main_window.QInputDialog,
        "getText",
        lambda *args, **kwargs: ("Main MCC Panel", True),
    )
    page = main_window.InspectionHistoryPage()
    try:
        assert not page.rename_button.isEnabled()
        page.records.selectRow(0)
        assert page.rename_button.isEnabled()
        page.rename_button.click()

        assert renamed == [("inspection-1", "Main MCC Panel")]
        assert page.records.item(0, 0).text() == "Main MCC Panel"
    finally:
        page.close()



def test_new_inspection_uses_entered_name_when_first_photo_is_added(tmp_path, monkeypatch, qapp):
    from pathlib import Path
    from desktop.app import main_window

    folder = tmp_path / "inspection-demo"
    copied_photos = {
        "source-panel.jpg": tmp_path / "saved-panel.jpg",
        "second-panel.png": tmp_path / "saved-panel-2.png",
    }
    created = []
    selected_paths = iter([
        (["source-panel.jpg"], ""),
        (["second-panel.png"], ""),
    ])
    monkeypatch.setattr(
        main_window.QFileDialog,
        "getOpenFileNames",
        lambda *args, **kwargs: next(selected_paths),
    )
    monkeypatch.setattr(main_window, "create_inspection_folder", lambda: folder)
    monkeypatch.setattr(
        main_window,
        "create_inspection",
        lambda inspection_id, folder_path, title=None: created.append(
            (inspection_id, folder_path, title)
        ),
    )
    monkeypatch.setattr(
        main_window,
        "import_original_image",
        lambda source, destination: copied_photos[source],
    )
    monkeypatch.setattr(main_window, "add_inspection_photo", lambda *args: None)

    page = main_window.NewInspectionPage()
    try:
        page.title_input.setText("  MCC Line 1 Control Panel  ")
        # Exercise the actual visible upload button, not only the slot method.
        page.add_button.click()

        assert created == [("inspection-demo", str(folder), "MCC Line 1 Control Panel")]
        assert page.current_inspection_title == "MCC Line 1 Control Panel"
        assert page.title_input.text() == "MCC Line 1 Control Panel"
        assert page.file_list.count() == 1
        assert page.file_list.currentRow() == 0
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["preview"]
        assert page.preview_photo_selector.count() == 1
        assert page.preview_photo_selector.currentText() == "saved-panel.jpg"
        page.tool_actions["labels"].trigger()
        assert "No OCR result yet" in page.preview_ocr_text.text()
        page.previous_tool()

        page.preview_add_button.click()
        assert page.file_list.count() == 2
        assert page.file_list.currentRow() == 1
        assert page.blueprint_stack.currentWidget() is page._blueprint_sections["preview"]
        assert page.preview_photo_selector.count() == 2
        assert page.preview_photo_selector.currentText() == "saved-panel-2.png"

        page.preview_photo_selector.setCurrentIndex(0)
        assert page.file_list.currentRow() == 0
        assert page.preview_photo_selector.currentText() == "saved-panel.jpg"
    finally:
        page.close()



def test_history_report_exports_enable_for_selected_inspection(monkeypatch, qapp, tmp_path):
    from pathlib import Path
    from desktop.app import main_window

    rows = [{
        "id": "inspection-1",
        "title": "Main MCC Panel",
        "photo_count": 1,
        "status": "IN_PROGRESS",
        "created_at": "2026-12-14T10:00:00+00:00",
        "updated_at": "2026-12-14T10:00:00+00:00",
    }]
    exported = []
    monkeypatch.setattr(main_window, "list_inspections", lambda limit=500: rows)
    monkeypatch.setattr(
        main_window.QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (str(tmp_path / "panel.pdf"), "PDF report (*.pdf)"),
    )
    monkeypatch.setattr(
        main_window,
        "build_inspection_report",
        lambda inspection_id: {"inspection": {"title": "Main MCC Panel"}},
    )
    monkeypatch.setattr(
        main_window, "export_inspection_pdf",
        lambda report, path: exported.append((report, path)) or Path(path),
    )
    page = main_window.InspectionHistoryPage()
    try:
        assert not page.export_pdf_button.isEnabled()
        assert not page.export_json_button.isEnabled()
        page.records.selectRow(0)
        assert page.export_pdf_button.isEnabled()
        assert page.export_json_button.isEnabled()
        page.export_pdf_button.click()
        assert exported and exported[0][1].endswith("panel.pdf")
    finally:
        page.close()



def test_reference_document_is_attached_to_existing_inspection(monkeypatch, qapp, tmp_path):
    from pathlib import Path
    from desktop.app import main_window

    saved = tmp_path / "inspection" / "references" / "wires.csv"
    metadata = {"label_count": 12}
    monkeypatch.setattr(
        main_window,
        "import_reference_document",
        lambda source, folder: (saved, metadata),
    )
    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = tmp_path / "inspection"
        page._pending_reference_source = Path("approved-wires.csv")
        page._attach_reference_to_workspace()

        assert page.reference_path == saved
        assert page._pending_reference_source is None
        assert "wires.csv" in page.reference_label.text()
        assert "12 labels saved" in page.reference_label.text()
    finally:
        page.close()


def test_qc_button_is_enabled_only_after_ocr_exists(monkeypatch, qapp):
    from pathlib import Path
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem
    from desktop.app import main_window

    page = main_window.NewInspectionPage()
    try:
        photo = str(Path("panel.jpg"))
        item = QListWidgetItem("panel.jpg")
        item.setData(Qt.ItemDataRole.UserRole, photo)
        page.file_list.addItem(item)
        page.file_list.setCurrentRow(0)
        page._update_photo_state()
        assert not page.qc_button.isEnabled()

        page.ocr_results_by_image[photo] = Path("panel_ocr.json")
        page._update_photo_state()
        assert page.qc_button.isEnabled()
    finally:
        page.close()



def test_qc_finding_can_be_reviewed_reopened_and_persisted(tmp_path, monkeypatch, qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem
    from desktop.services import sqlite_store
    from desktop.services.qc_review import save_qc_review
    from desktop.app import main_window

    db_file = tmp_path / "panel_guard.sqlite3"
    monkeypatch.setattr(sqlite_store, "database_path", lambda: db_file)
    sqlite_store.initialize_database()
    folder = tmp_path / "inspection-demo"
    results_dir = folder / "results"
    originals = folder / "originals"
    results_dir.mkdir(parents=True)
    originals.mkdir()
    sqlite_store.create_inspection("inspection-demo", str(folder), "Panel A")
    photo = originals / "panel.jpg"
    photo.write_bytes(b"not-a-real-image")

    review = {
        "schema_version": 1,
        "source_image": "panel.jpg",
        "summary": {"finding_count": 1, "by_code": {"LOW_OCR_CONFIDENCE": 1}},
        "findings": [{
            "id": "QC-0001",
            "fingerprint": "d" * 64,
            "code": "LOW_OCR_CONFIDENCE",
            "title": "Low OCR score",
            "evidence": "Text W10Z scored 42.",
            "guidance": "Check the source photo.",
            "review_status": "OPEN",
            "reviewer": "",
            "review_note": "",
            "reviewed_at": None,
        }],
    }
    save_qc_review(review, results_dir / "panel_qc_review.json")

    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = folder
        item = QListWidgetItem("panel.jpg")
        item.setData(Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.file_list.setCurrentRow(0)

        page._display_qc_review(str(photo), review)
        assert page.qc_review_table.rowCount() == 1
        assert page.qc_mark_reviewed_button.isEnabled()

        page.qc_reviewer_input.setText("Shivam")
        page.qc_note_input.setPlainText("Checked against original.")
        page.qc_mark_reviewed_button.click()

        decision = sqlite_store.list_qc_finding_reviews("inspection-demo", "panel.jpg")[0]
        assert decision["status"] == "REVIEWED"
        assert decision["reviewer"] == "Shivam"
        assert decision["note"] == "Checked against original."
        assert decision["reviewed_at"]
        assert page.qc_review_table.item(0, 2).text() == "REVIEWED"
        assert page.qc_reopen_button.isEnabled()

        page.qc_reopen_button.click()
        reopened = sqlite_store.list_qc_finding_reviews("inspection-demo", "panel.jpg")[0]
        assert reopened["status"] == "OPEN"
        assert reopened["reviewed_at"] is None
        assert page.qc_mark_reviewed_button.isEnabled()
    finally:
        page.close()



def test_visual_ai_observations_can_be_confirmed_dismissed_and_reopened(monkeypatch, qapp):
    from pathlib import Path
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem
    from desktop.app import main_window

    saved = []
    monkeypatch.setattr(main_window, "list_vision_observation_reviews", lambda *args: list(saved))

    def save_decision(inspection_id, filename, observation_id, fingerprint, **kwargs):
        row = {
            "observation_id": observation_id,
            "observation_fingerprint": fingerprint,
            "status": kwargs["status"],
            "reviewer": kwargs["reviewer"],
            "note": kwargs["note"],
            "reviewed_at": "2026-12-15T10:00:00+00:00" if kwargs["status"] != "OPEN" else None,
        }
        saved[:] = [row]
        return row

    monkeypatch.setattr(main_window, "save_vision_observation_review", save_decision)

    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = Path("inspection-demo")
        photo = Path("inspection-demo") / "originals" / "panel.jpg"
        item = QListWidgetItem(photo.name)
        item.setData(Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.file_list.setCurrentRow(0)

        payload = {
            "summary": "A wire marker is visible.",
            "observations": [{
                "category": "label",
                "observation": "A printed marker is visible.",
                "visual_evidence": "White marker near the terminal row.",
                "visibility": "CLEAR",
                "visible_text": "W101",
                "follow_up": "Confirm against the drawing.",
                "ocr_relation": "EXACT_MATCH",
                "reference_relation": "EXACT_MATCH",
            }],
        }
        page.vision_review_payload_by_image[str(photo)] = payload
        page._display_vision_review(str(photo), payload)

        assert page.vision_observation_selector.count() == 1
        assert page.vision_observation_selector.isEnabled()
        assert page.vision_confirm_button.isEnabled()

        page.vision_reviewer_input.setText("Technician")
        page.vision_note_input.setPlainText("Confirmed on the original photograph.")
        page.vision_confirm_button.click()

        assert saved[0]["status"] == "CONFIRMED"
        assert saved[0]["reviewer"] == "Technician"
        assert "CONFIRMED" in page.vision_review_html_by_image[str(photo)]
        assert page.vision_dismiss_button.isEnabled()
        assert page.vision_reopen_button.isEnabled()

        page.vision_dismiss_button.click()
        assert saved[0]["status"] == "DISMISSED"
        assert "DISMISSED" in page.vision_review_html_by_image[str(photo)]

        page.vision_reopen_button.click()
        assert saved[0]["status"] == "OPEN"
        assert "OPEN" in page.vision_review_html_by_image[str(photo)]
    finally:
        page.close()


def test_settings_page_exposes_backup_and_restore_controls(qapp):
    from desktop.app.main_window import HardwareDiagnosticsPage

    page = HardwareDiagnosticsPage()
    try:
        assert page.backup_button.text() == "Create backup"
        assert page.restore_button.text() == "Restore backup"
        assert "checksummed backup" in page.backup_button.toolTip()
        assert "empty app profile" in page.restore_button.toolTip()
        assert page.backup_button.isEnabled()
        assert page.restore_button.isEnabled()
    finally:
        page.close()


def test_new_inspection_reports_storage_error_without_crashing(monkeypatch, qapp):
    from desktop.app import main_window

    messages = []
    monkeypatch.setattr(
        main_window.QFileDialog, "getOpenFileNames",
        lambda *args, **kwargs: (["panel.jpg"], ""),
    )

    def fail_create():
        raise OSError("disk is full")

    monkeypatch.setattr(main_window, "create_inspection_folder", fail_create)
    monkeypatch.setattr(
        main_window.QMessageBox, "critical",
        lambda *args, **kwargs: messages.append(args[2]),
    )
    page = main_window.NewInspectionPage()
    try:
        page.add_photographs()
        assert page.inspection_folder is None
        assert messages and "disk is full" in messages[0]
        assert "available storage" in messages[0]
    finally:
        page.close()


def test_new_inspection_removes_only_empty_folder_when_database_creation_fails(
    monkeypatch, qapp, tmp_path
):
    import sqlite3
    from desktop.app import main_window

    folder = tmp_path / "inspection-new"
    folder.mkdir()
    messages = []
    monkeypatch.setattr(
        main_window.QFileDialog, "getOpenFileNames",
        lambda *args, **kwargs: (["panel.jpg"], ""),
    )
    monkeypatch.setattr(main_window, "create_inspection_folder", lambda: folder)

    def fail_database(*args, **kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(main_window, "create_inspection", fail_database)
    monkeypatch.setattr(
        main_window.QMessageBox, "critical",
        lambda *args, **kwargs: messages.append(args[2]),
    )
    page = main_window.NewInspectionPage()
    try:
        page.add_photographs()
        assert page.inspection_folder is None
        assert not folder.exists()
        assert messages and "database is locked" in messages[0]
    finally:
        page.close()


def test_switching_photos_restores_only_matching_findings(tmp_path, qapp):
    from PIL import Image
    from desktop.app import main_window as ui

    page = ui.NewInspectionPage()
    try:
        for name in ("one.png", "two.png"):
            path = tmp_path / name
            Image.new("RGB", (200, 200)).save(path)
            item = ui.QListWidgetItem(name)
            item.setData(ui.Qt.ItemDataRole.UserRole, str(path))
            page.file_list.addItem(item)
        page.proposals_by_image[str(tmp_path / "one.png")] = [
            {"display_name": "Cut wire", "class_name": "cut_wire", "confidence": 0.9}
        ]
        page.file_list.setCurrentRow(0)
        assert "Cut wire" in page.wire_findings_text.toPlainText()
        page.file_list.setCurrentRow(1)
        assert "No component scan" in page.wire_findings_text.toPlainText()
        assert page.wire_findings_table.rowCount() == 0
        page.file_list.setCurrentRow(0)
        assert "Cut wire" in page.wire_findings_text.toPlainText()
    finally:
        page.close()


def test_new_workspace_detaches_saved_inspection_and_keeps_files(monkeypatch, qapp, tmp_path):
    from desktop.app import main_window as ui

    window = _build_window(monkeypatch, ui)
    try:
        page = window.new_inspection_page
        saved = tmp_path / "old.csv"
        saved.write_text("label\nW101\n")
        page.active_inspection_id = "old"
        page.inspection_folder = tmp_path
        page.reference_path = saved
        page.proposals_by_image["old"] = [{"class_name": "wire"}]
        page.title_input.setText("Old panel")
        page._focus_blueprint_section("results")
        window.dashboard_page.on_new_inspection()
        assert page.inspection_folder is None
        assert page.active_inspection_id is None
        assert page.reference_path is None
        assert page.proposals_by_image == {}
        assert not page.title_input.text()
        assert not page.title_input.isHidden()
        assert page.tool_actions["upload"].isChecked()
        assert saved.read_text() == "label\nW101\n"
    finally:
        window.close()


def test_tool_navigation_and_label_evidence(monkeypatch, qapp, tmp_path):
    import json
    from PIL import Image
    from desktop.app import main_window as ui

    window = _build_window(monkeypatch, ui)
    try:
        window.resize(980, 640)
        window.show()
        window.start_new_inspection()
        page = window.new_inspection_page
        photo = tmp_path / ("ab12ab12_" + "opaque" * 12 + ".png")
        Image.new("RGB", (320, 240), "white").save(photo)
        item = ui.QListWidgetItem(photo.name)
        item.setData(ui.Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.file_list.setCurrentItem(item)
        page.tool_actions["preview"].trigger()
        qapp.processEvents()
        assert page.preview_photo_selector.currentText() == "Photo 1"
        assert page.tool_menu_button.isVisible()
        assert not page.tool_menu_button.menu().isVisible()
        assert page.preview_scroll.isVisible()
        assert not page.label_table.isVisible()
        assert page.preview_legend.isHidden()
        assert not page.marked_preview_button.isVisible()
        scan = tmp_path / "labels.json"
        page.ocr_results_by_image[str(photo)] = scan
        scan.write_text(json.dumps({"scan_mode": "panel-labels-v1", "words": [
            {"text": "K1", "confidence": 94, "box": {"x": 12, "y": 4, "width": 42, "height": 24}}
        ]}))
        page.tool_actions["labels"].trigger()
        assert not page.preview_scroll.isVisible()
        assert page.label_table.isVisible()
        assert page.label_table.item(0, 1).text() == "K1"
        assert not page.label_table.cellWidget(0, 0).pixmap().isNull()
        page.label_search.setText("k1")
        assert page.label_count.text() == "1 of 1"
        page.label_confidence.setCurrentIndex(1)
        assert page.label_table.isRowHidden(0)
        page.label_confidence.setCurrentIndex(0)
        page.label_search.setText("k2")
        assert page.label_count.text() == "No matches"
        window.back_button.click()
        assert page.preview_scroll.isVisible()
        scan.write_text('{"scan_mode":"panel-labels-v1","words":[]}')
        page.tool_actions["labels"].trigger()
        assert page.label_table.isHidden()
        assert page.label_filters.isHidden()
        assert "No clear labels" in page.preview_ocr_text.text()
        window.go_back()
        assert page._current_tool == "preview"
        window.go_back()
        assert page._current_tool == "upload"
        window.go_back()
        assert window.pages.currentIndex() == 0
    finally:
        window.close()
        qapp.processEvents()


def test_saved_comparison_preserves_unchanged_review(monkeypatch, qapp, tmp_path):
    import json
    from PIL import Image
    from desktop.app import main_window as ui

    monkeypatch.setattr(ui, "list_qc_finding_reviews", lambda *_: [])
    page = ui.NewInspectionPage()
    try:
        page.inspection_folder = tmp_path
        results = tmp_path / "results"
        results.mkdir()
        photo = tmp_path / "Panel 1.png"
        Image.new("RGB", (300, 150), "white").save(photo)
        scan = results / "Panel 1_ocr.json"
        scan.write_text(json.dumps({"words": [
            {"text": "K1", "confidence": 97, "box": {"x": 40, "y": 30, "width": 32, "height": 20}}
        ]}))
        reference = tmp_path / "approved.csv"
        reference.write_text("expected_label\nK1\n")
        page.reference_path, _ = ui.import_reference_document(reference, tmp_path)
        page.ocr_results_by_image[str(photo)] = scan
        item = ui.QListWidgetItem(photo.name)
        item.setData(ui.Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.file_list.setCurrentItem(item)
        monkeypatch.setattr(page, "_start_background_task",
                            lambda task, button, busy, normal, success, failure: success(task()))
        page.compare_reference()
        assert page._current_tool == "results"
        review = results / "Panel 1_qc_review.json"
        review.write_text("{}")
        page.compare_reference()
        assert review.is_file()
        page.reference_path.write_text("expected_label\nK2\n")
        with pytest.raises(ValueError, match="changed"):
            page.compare_reference()
        assert review.is_file()
    finally:
        page.close()



@pytest.mark.parametrize("outcome", ["success", "failure", "finished_before_attach"])
def test_open_workspace_during_one_required_scan(monkeypatch, qapp, outcome):
    from threading import Event
    from types import SimpleNamespace
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtTest import QTest
    from desktop.app import main_window as ui, startup
    from desktop.services.hardware_info import HardwareReport
    from desktop.services.runtime_check import RuntimeCheck

    release = Event()
    calls = []
    hardware = HardwareReport("Windows", "AMD64", 16, 8, ["Example GPU"], "Dedicated", True, True, "CPU", [])

    def run(callback):
        calls.append(1)
        results = []
        for name in startup.StartupDialog.names[1:]:
            if name == "Grounding DINO":
                if not release.wait(15):
                    raise RuntimeError("Test timed out")
                if outcome == "failure":
                    raise RuntimeError("Model check interrupted")
            item = RuntimeCheck(name, True, True, "READY", [])
            results.append(item)
            callback(item)
        return results

    def until(predicate):
        for _ in range(500):
            if predicate():
                return
            QTest.qWait(10)
        pytest.fail("Missing startup notification")

    monkeypatch.setattr(startup, "get_hardware_report", lambda: hardware)
    monkeypatch.setattr(startup, "run_ai_runtime_checks", run)
    monkeypatch.setattr(ui, "initialize_database", lambda: None)
    monkeypatch.setattr(ui, "list_inspections", lambda limit=100: [])
    monkeypatch.setattr(ui, "run_ai_runtime_checks", lambda *a: pytest.fail("Duplicate scan"))
    welcome = startup.StartupDialog()
    window = None
    try:
        welcome.show()
        until(lambda: len(welcome.scan.results) == 2)
        assert welcome.start.isEnabled() and welcome.worker.isRunning()
        welcome.start.click()
        session = welcome.report
        assert session is welcome.scan
        if outcome == "finished_before_attach":
            release.set()
            until(lambda: session.worker is None)
        window = ui.MainWindow(startup_report=session)
        welcome.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        window.show()
        window.navigate_to(1)
        page = window.new_inspection_page
        diagnostics = window.hardware_page
        if outcome != "finished_before_attach":
            assert not diagnostics.refresh_button.isEnabled()
            assert not diagnostics.restore_button.isEnabled()
            diagnostics.refresh()
            assert page.runtime_available == {"OpenCV", "Tesseract OCR"}
            assert "grounding" not in page._phone_scan_modes()
            assert "CHECKING" in window.telemetry_engine.text()
            page._mobile_receiver = SimpleNamespace(scan_modes=tuple(page._phone_scan_modes()))
        release.set()
        until(lambda: diagnostics._worker is None)
        assert diagnostics.refresh_button.isEnabled() and diagnostics.restore_button.isEnabled()
        assert calls == [1]
        if outcome == "failure":
            assert not page.runtime_available
            assert "CHECK FAILED" in window.telemetry_engine.text()
            assert "Model check interrupted" in diagnostics.details.toPlainText()
            assert "ocr" not in page._mobile_receiver.scan_modes
        else:
            assert page.runtime_available == set(startup.StartupDialog.names[1:])
            assert "SETUP READY" in window.telemetry_engine.text()
            if outcome == "success":
                assert "grounding" in page._mobile_receiver.scan_modes
    finally:
        release.set()
        if window is not None:
            window.new_inspection_page._mobile_receiver = None
            until(lambda: window.hardware_page._worker is None)
            window.close()
        else:
            until(lambda: welcome.worker is None)
            welcome.close()


def test_importing_ocr_service_does_not_load_ocr_stack():
    import subprocess
    import sys

    subprocess.run([sys.executable, "-c",
                    "import sys; from desktop.app import startup; "
                    "assert 'pytesseract' not in sys.modules"], check=True, timeout=60)


def test_startup_can_finish_at_welcome_and_reuse_results(monkeypatch, qapp):
    from PySide6.QtTest import QTest
    from desktop.app import main_window as ui, startup
    from desktop.services import hardware_info
    from desktop.services.runtime_check import RuntimeCheck

    hardware = hardware_info.HardwareReport(
        "Windows", "AMD64", 16, 8, ["Example GPU"], "Dedicated", True, True, "CPU", []
    )
    calls = []

    def check(callback):
        calls.append(1)
        results = []
        for name in startup.StartupDialog.names[1:]:
            ready = name != "Grounding DINO"
            result = RuntimeCheck(name, ready, ready, "READY" if ready else "NOT READY", [])
            callback(result)
            results.append(result)
        return results

    monkeypatch.setattr(startup, "get_hardware_report", lambda: hardware)
    monkeypatch.setattr(startup, "run_ai_runtime_checks", check)
    monkeypatch.setattr(ui, "initialize_database", lambda: None)
    monkeypatch.setattr(ui, "list_inspections", lambda limit=100: [])
    monkeypatch.setattr(ui.HardwareDiagnosticsPage, "refresh", lambda self: pytest.fail("Repeated checks"))
    dialog = startup.StartupDialog()
    dialog.show()
    for attempt in range(2):
        if attempt:
            dialog.retry.click()
        assert dialog.start.isEnabled()
        assert not dialog.retry.isEnabled()
        for _ in range(200):
            if dialog.worker is None:
                break
            QTest.qWait(10)
        assert dialog.start.isEnabled()
        assert dialog.pages.currentIndex() == 1
        dialog.details.click()
        assert dialog.pages.currentIndex() == 0
        assert dialog.states["Graphics"].text() == "Example GPU"
        assert dialog.states["Grounding DINO"].text() == "Needs setup"
        assert dialog.progress.value() == dialog.progress.maximum()
    dialog.start.click()
    assert dialog.result() == dialog.DialogCode.Accepted
    window = ui.MainWindow(startup_report=dialog.report)
    try:
        assert window.pages.currentIndex() == 0
        assert len(calls) == 2
        page = window.new_inspection_page
        assert page.runtime_available == {"Tesseract OCR", "OpenCV", "Qwen3-VL 2B"}
        assert all(not action.icon().isNull() for action in page.tool_actions.values())
        for key, button in window.dashboard_page.shortcuts_by_tool.items():
            window.navigate_to(0)
            button.click()
            assert page._current_tool == key
            assert window.pages.currentIndex() == 1
    finally:
        window.close()


def test_drag_import_zoom_pan_and_sidebar(monkeypatch, qapp, tmp_path):
    from PIL import Image
    from PySide6.QtCore import QMimeData, QPoint, QPointF, QUrl, Qt
    from PySide6.QtGui import QDropEvent, QWheelEvent
    from PySide6.QtTest import QTest
    from desktop.app import main_window as ui

    window = _build_window(monkeypatch, ui)
    try:
        window.resize(1000, 660)
        window.show()
        window.start_new_inspection()
        page = window.new_inspection_page
        page.inspection_folder = tmp_path
        (tmp_path / "originals").mkdir()
        monkeypatch.setattr(ui, "add_inspection_photo", lambda *_: None)
        photo = tmp_path / "panel.png"
        Image.new("RGB", (1200, 800), "white").save(photo)
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(photo)), QUrl("https://example.org/photo.jpg")])
        event = QDropEvent(QPointF(30, 30), Qt.DropAction.CopyAction, mime,
                           Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        page.dropEvent(event)
        QTest.qWait(100)
        assert event.isAccepted()
        assert page.file_list.count() == 1
        assert page._current_tool == "preview"
        assert page._drop_paths(event) == []
        wheel = QWheelEvent(QPointF(10, 10), QPointF(10, 10), QPoint(), QPoint(0, 120),
                            Qt.MouseButton.NoButton, Qt.KeyboardModifier.ControlModifier,
                            Qt.ScrollPhase.ScrollUpdate, False)
        qapp.sendEvent(page.preview_scroll.viewport(), wheel)
        assert page.preview_zoom == 1.2
        assert page.zoom_slider.value() == 120
        page.zoom_slider.setValue(220)
        assert page.preview_zoom == 2.2
        assert page.preview_zoom_label.text() == "220%"
        QTest.qWait(100)
        bar = page.preview_scroll.verticalScrollBar()
        bar.setValue(0)
        QTest.mousePress(page.preview, Qt.MouseButton.LeftButton, pos=QPoint(60, 90))
        QTest.mouseMove(page.preview, QPoint(60, 30))
        QTest.mouseRelease(page.preview, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        assert bar.value() > 0
        QTest.mouseDClick(page.preview, Qt.MouseButton.LeftButton)
        assert page.preview_zoom == 1.0
        assert page.zoom_slider.value() == 100
        window.menu_button.click()
        assert all(label.isHidden() for label in window.rail_labels)
    finally:
        window.close()
        qapp.processEvents()


def test_feature_artwork_keeps_multiple_colours_at_both_scales(qapp):
    from desktop.app.main_window import illustration

    for name in ("photos", "phone", "inspect", "compare", "report", "archive", "home",
                 "settings", "components", "vision", "wires", "values", "results"):
        art = illustration(name, 40)
        for size in (40, 80):
            image = art.pixmap(size, size).toImage()
            assert image.width() == size
            colours = {image.pixel(x, y) for x in range(size) for y in range(size)
                       if image.pixelColor(x, y).alpha() == 255}
            assert len(colours) >= 2, name


def test_phone_queue_continues_after_failed_scan(monkeypatch, qapp, tmp_path):
    import json
    from PIL import Image
    from PySide6.QtTest import QTest
    from desktop.app import main_window as ui

    page = ui.NewInspectionPage()
    page.inspection_folder = tmp_path
    page.active_inspection_id = "test"
    output = tmp_path / "results"
    output.mkdir()
    receiver = ui.MobileTransferServer("test", tmp_path)
    page._mobile_receiver = receiver
    scans = []

    def fake_scan(path, directory):
        scans.append(path)
        if len(scans) == 1:
            raise RuntimeError("Failed OCR")
        word = {"text": "K1", "confidence": 98, "box": {"x": 10, "y": 10, "width": 35, "height": 20}}
        result = {"words": [word], "word_count": 1, "scan_mode": "panel-labels-v1", "text": "K1"}
        saved = directory / "second_ocr.json"
        saved.write_text(json.dumps(result))
        return dict(result, json_path=saved, annotated_path=path)

    monkeypatch.setattr(ui, "run_tesseract_ocr", fake_scan)
    jobs = []
    try:
        for name in ("first.png", "second.png"):
            photo = tmp_path / name
            Image.new("RGB", (180, 90), "white").save(photo)
            jobs.append(receiver._register(photo))
            page._register_mobile_photo(str(photo), "test")
        for _ in range(300):
            if page._worker is None:
                break
            QTest.qWait(10)
        assert len(scans) == 2
        assert receiver._jobs[jobs[0]]["state"] == "failed"
        assert receiver._jobs[jobs[1]]["state"] == "ready"
        assert page._current_tool == "labels"
        assert page.label_table.item(0, 1).text() == "K1"
        assert page.file_list.currentRow() == 1
    finally:
        page.stop_phone()
        page.close()


def test_label_locator_filter_copy_and_cache(qapp, tmp_path):
    import json
    from PIL import Image
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from desktop.app import main_window as ui

    page = ui.NewInspectionPage()
    photo = tmp_path / "panel.png"
    Image.new("RGB", (400, 200), "white").save(photo)
    try:
        payload = {
            "scan_mode": "panel-labels-v1",
            "words": [
                {"text": "W101", "confidence": 96, "box": {"x": 40, "y": 20, "width": 80, "height": 30}},
                {"text": "W102", "confidence": 82, "box": {"x": 240, "y": 100, "width": 80, "height": 30}},
            ],
        }
        scan = tmp_path / "scan.json"
        scan.write_text(json.dumps(payload))
        page.ocr_results_by_image[str(photo)] = str(scan)
        page._display_scanned_labels(str(photo))
        locator = page.label_locator
        assert locator.region == pytest.approx((.1, .1, .2, .15))
        locator.resize(400, 400)
        QTest.mouseClick(locator, Qt.MouseButton.LeftButton, pos=QPoint(280, 215))
        assert page.label_table.currentRow() == 1
        page.label_table.setCurrentCell(0, 1)
        page.label_confidence.setCurrentIndex(1)
        assert page.label_table.currentRow() == 1
        page.copy_labels.click()
        assert qapp.clipboard().text() == "W102"
        page.label_search.setText("absent")
        assert locator.region is None
        assert not page.copy_labels.isEnabled()
        first = page._photo_image(photo)
        assert page._photo_image(photo) is first
        Image.new("RGB", (320, 100), "white").save(photo)
        assert page._photo_image(photo).width() == 320
        photo.unlink()
        assert page._photo_image(photo).isNull()
    finally:
        page.close()


def test_detector_controls_run_and_show_wire_results(qapp, monkeypatch, tmp_path):
    from PIL import Image
    from desktop.app import main_window as ui
    from desktop.services import component_pipeline

    path = tmp_path / "panel.png"
    Image.new("RGB", (240, 200)).save(path)
    monkeypatch.setenv("PANEL_GUARD_YOLO_MODEL", str(tmp_path / "missing.pt"))
    monkeypatch.setattr(component_pipeline, "run_model", lambda *_: [
        ["burn mark", 0.72, [10, 10, 90, 90]],
        ["contactor", 0.81, [110, 10, 150, 90]],
    ])
    page = ui.NewInspectionPage()
    try:
        page.inspection_folder = tmp_path
        item = ui.QListWidgetItem(path.name)
        item.setData(ui.Qt.ItemDataRole.UserRole, str(path))
        page.file_list.addItem(item)
        page.file_list.setCurrentRow(0)
        page.runtime_available = {"Grounding DINO"}
        page._update_photo_state()
        page.detector_choice.setCurrentIndex(1)
        assert not page.wire_scan_button.isEnabled()
        assert "Defect checkpoint unavailable" in page.wire_scan_button.toolTip()
        page.detector_choice.setCurrentIndex(0)
        assert not page.component_button.isEnabled()
        assert not page.wire_scan_button.isEnabled()
        page.detector_choice.setCurrentIndex(1)
        assert page.component_button.isEnabled()
        monkeypatch.setattr(page, "_start_background_task",
                            lambda task, button, busy, normal, success, failure: success(task()))
        page.component_button.click()
        assert page._current_tool == "defects"
        assert page.component_results.isVisibleTo(page._blueprint_sections["defects"])
        assert "Contactor" in page.component_results.toPlainText()
        assert page.marked_dialog.isVisible()
        assert page.marked_dialog.choice.currentData() == "components"
        page.marked_dialog.close()
        assert (tmp_path / "results/panel_component_suggestions.json").is_file()
        page._update_wire_findings([])
        assert "Damage may still be present" in page.wire_findings_text.toPlainText()
    finally:
        page.close()


def test_settings_opens_desktop_updates(monkeypatch, qapp):
    from desktop.app import main_window, update_dialog

    opened = []
    monkeypatch.setattr(update_dialog, "installed", lambda: None)
    monkeypatch.setattr(update_dialog.UpdateDialog, "exec", lambda dialog: opened.append(dialog.windowTitle()))
    window = _build_window(monkeypatch, main_window)
    try:
        window.navigate_to(3)
        window.show()
        qapp.processEvents()
        button = window.hardware_page.update_button
        assert button.isVisible() and button.isEnabled()
        button.click()
        assert opened == ["Software updates"]
    finally:
        window.close()
        qapp.processEvents()


def test_phone_upload_routes_per_photo_and_returns_marked_results(monkeypatch, qapp, tmp_path):
    import base64
    import io
    import json
    import urllib.request
    from PIL import Image
    import time
    from desktop.app import main_window as ui
    from desktop.services import component_pipeline, mobile_transfer

    page = ui.NewInspectionPage()
    page.inspection_folder = tmp_path
    page.active_inspection_id = "session"
    page.runtime_available = {"Tesseract OCR", "Grounding DINO"}
    weights = tmp_path / "pilot.pt"
    defect = tmp_path / "cable.pt"
    monkeypatch.setattr(ui, "panel_weights", lambda: weights)
    monkeypatch.setattr(ui, "configured_defect_model_path", lambda: defect)
    monkeypatch.setattr(component_pipeline, "panel_weights", lambda: weights)
    monkeypatch.setattr(component_pipeline, "configured_defect_model_path", lambda: defect)
    assert page._phone_scan_modes() == ["ocr", "grounding"]
    weights.touch()
    defect.touch()
    assert page._phone_scan_modes() == ["ocr", "grounding", "yolo", "defects"]
    monkeypatch.setattr(mobile_transfer, "add_inspection_photo", lambda *_: None)
    calls = []

    def model(engine, request):
        calls.append(engine)
        if engine == "grounding":
            raise RuntimeError("private model path")
        if engine == "yolo":
            return [("mccb", 0.82, (80, 60, 240, 180))]
        return [("cut_outer_insulation", 0.73, (80, 60, 240, 180))]

    monkeypatch.setattr(component_pipeline, "run_model", model)
    receiver = ui.MobileTransferServer(
        "session", tmp_path, on_photo=lambda path: page.mobile_photo_received.emit(str(path), "session"),
        scan_modes=page._phone_scan_modes(), bind_host="127.0.0.1", advertise_host="127.0.0.1",
    )
    page._mobile_receiver = receiver
    image = io.BytesIO()
    Image.new("RGB", (320, 240), "white").save(image, format="JPEG")
    try:
        base = receiver.start().split("/?")[0]
        headers = {"X-Panel-Token": receiver.token}
        jobs = []
        for mode in ("grounding", "yolo", "defects"):
            upload = urllib.request.Request(base + "/upload", data=image.getvalue(),
                                            headers={**headers, "X-Panel-Scan": mode})
            with urllib.request.urlopen(upload, timeout=5) as response:
                jobs.append(json.load(response)["job"])
        # Let the Python inference worker run between Qt event dispatches.
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline:
            qapp.processEvents()
            if page.file_list.count() == 3 and len(calls) == 3 and page._worker is None:
                break
            time.sleep(0.01)
        assert calls == ["grounding", "yolo", "defects"]
        assert page._worker is None
        results = []
        for job in jobs:
            poll = urllib.request.Request(base + "/result", headers={**headers, "X-Panel-Job": job})
            with urllib.request.urlopen(poll, timeout=5) as response:
                results.append(json.load(response))
        assert results[0]["state"] == "failed"
        assert "private" not in json.dumps(results[0])
        for index, (mode, score) in enumerate([("yolo", 82), ("defects", 73)], 1):
            result = results[index]
            assert result["photo"] == index + 1
            assert result["mode"] == mode and result["state"] == "ready"
            assert result["readings"][0]["confidence"] == score
            assert result["readings"][0]["region"] == [25, 25, 50, 50]
            with Image.open(io.BytesIO(base64.b64decode(result["preview"]))) as marked:
                assert marked.size == (320, 240)
                assert marked.getpixel((80, 100)) != (255, 255, 255)
        assert "MCCB" in results[1]["readings"][0]["text"]
        assert results[2]["detector"] == "Cable Defect YOLO"
        assert page._current_tool == "defect_details"
        assert len(page.component_overlay_by_image) == 2
        assert len(list((tmp_path / "results").glob("*_component_suggestions.json"))) == 2
        assert not getattr(page, "marked_dialog", None)
    finally:
        page.stop_phone()
        page.close()


def test_zoom_and_quarter_turns_keep_photo_corners(qapp, tmp_path):
    from PIL import Image
    from PySide6.QtWidgets import QLabel, QScrollArea
    from desktop.app.main_window import NewInspectionPage

    photo = tmp_path / "panel.png"
    source = Image.new("RGB", (1600, 800), "white")
    source.paste("red", (0, 0, 400, 200))
    source.save(photo)
    page = NewInspectionPage()
    scroll = QScrollArea()
    label = QLabel()
    scroll.setWidget(label)
    scroll.resize(480, 360)
    scroll.show()
    qapp.processEvents()
    try:
        for angle, right, bottom in [(0, False, False), (90, True, False),
                                     (180, True, True), (270, False, True)]:
            sizes = []
            for zoom in (1, 2):
                page._draw_image_in_scroll(label, scroll, photo, zoom, angle)
                preview = label.pixmap().toImage()
                assert preview.size() == label.size()
                assert (preview.width() > preview.height()) == (angle % 180 == 0)
                x = preview.width() - 5 if right else 5
                y = preview.height() - 5 if bottom else 5
                assert preview.pixelColor(x, y).name() == "#ff0000"
                sizes.append(preview.size())
            assert sizes[1] == sizes[0] * 2
        assert page._photo_image(photo).width() == 1600
    finally:
        scroll.close()
        page.close()

def test_phone_tile_uses_internet_and_offline_button_keeps_qr(qapp, monkeypatch):
    from desktop.app.main_window import NewInspectionPage

    calls = []
    monkeypatch.setattr(NewInspectionPage, "connect_internet_phone", lambda self: calls.append("internet"))
    monkeypatch.setattr(NewInspectionPage, "connect_phone", lambda self: calls.append("qr"))
    page = NewInspectionPage()
    page.phone_button.click()
    page.offline_phone_button.click()
    assert calls == ["internet", "qr"]
    page.close()


def test_qr_and_ip_picker_update_local_link(qapp, monkeypatch, tmp_path):
    from desktop.app import main_window as ui
    from desktop.services import mobile_transfer, sqlite_store

    monkeypatch.setattr(sqlite_store, "database_path", lambda: tmp_path / "test.sqlite3")
    sqlite_store.initialize_database()
    monkeypatch.setattr(ui, "create_inspection_folder", lambda: tmp_path)
    monkeypatch.setattr(ui, "discover_lan_addresses", lambda: ["192.168.1.60"])
    def receiver(*args, **kwargs):
        return mobile_transfer.MobileTransferServer(
            *args, bind_host="127.0.0.1", advertise_host="127.0.0.1", **kwargs)
    monkeypatch.setattr(ui, "MobileTransferServer", receiver)
    page = ui.NewInspectionPage()
    try:
        page.offline_phone_button.click()
        dialog = page._phone_dialog
        picker = dialog.findChild(ui.QComboBox)
        label = next(w for w in dialog.findChildren(ui.QLabel) if w.text().startswith("http://"))
        image = next(w for w in dialog.findChildren(ui.QLabel) if not w.pixmap().isNull())
        first = image.pixmap().toImage()
        picker.setCurrentIndex(1)
        assert label.text() == page._mobile_receiver.pairing_url("192.168.1.60")
        assert image.pixmap().toImage() != first
    finally:
        page.stop_phone()
        page.close()
