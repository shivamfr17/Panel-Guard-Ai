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


def test_workspace_pages_fit_viewport_without_horizontal_scrolling(monkeypatch, qapp):
    from PySide6.QtCore import Qt
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        window.resize(1160, 760)
        window.navigate_to(1)
        window.show()
        qapp.processEvents()

        for index in range(window.pages.count()):
            scroll_area = window.pages.widget(index)
            assert scroll_area.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            assert scroll_area.horizontalScrollBar().maximum() == 0
            assert scroll_area.widget().sizePolicy().horizontalPolicy() == (
                main_window.QSizePolicy.Policy.Ignored
            )

        inspection_scroll = window.pages.widget(1)
        assert inspection_scroll.widget().width() <= inspection_scroll.viewport().width() + 1
    finally:
        window.close()
        qapp.processEvents()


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


def test_atlasos_inspired_shell_has_icon_rail_search_and_project_cards(monkeypatch, qapp):
    from desktop.app import main_window

    window = _build_window(monkeypatch, main_window)
    try:
        assert window.sidebar.width() == 202
        assert window.topbar_title.text() == "WORKSPACE  /  DASHBOARD"
        assert window.global_search.placeholderText() == "Search by inspection ID, name or date…"
        assert all(button.toolTip() for button in window.nav_buttons.values())
        assert all(not button.icon().isNull() for button in window.nav_buttons.values())
        assert window.back_button.text() == "←"
        assert window.menu_button.text() == "☰"
        assert window.global_search.isClearButtonEnabled()

        # The dashboard is an operations page, not a promotional link-card landing page.
        assert not any(
            frame.objectName() in {"home_hero", "link_card", "link_card_disabled", "favorite_card", "profile_card"}
            for frame in window.dashboard_page.findChildren(main_window.QFrame)
        )
        assert window.dashboard_page.recent_table.columnCount() == 6
        assert window.dashboard_page.inspection_metric is not None
        assert window.dashboard_page.photo_metric is not None
        assert window.dashboard_page.storage_metric is not None
        assert window.dashboard_page.review_metric is not None
        assert not window.dashboard_page.workflow_guide.isVisible()

        page = window.new_inspection_page
        assert all(
            not page.feature_tabs.tabIcon(index).isNull()
            for index in range(page.feature_tabs.count())
        )
        for button in (
            page.add_button, page.phone_button, page.original_preview_button, page.marked_preview_button,
            page.ocr_button, page.batch_ocr_button, page.full_batch_button,
            page.reference_button, page.compare_button, page.qc_button,
            page.qc_mark_reviewed_button, page.qc_reopen_button,
            page.component_button, page.vision_button, page.vision_confirm_button,
            page.vision_dismiss_button, page.vision_reopen_button,
            page.export_pdf_button, page.export_json_button,
            page.save_ocr_edits_button, page.copy_ocr_button, page.export_ocr_button,
            *page.workflow_buttons.values(),
        ):
            assert not button.icon().isNull()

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


def test_main_window_uses_focused_one_feature_per_page_navigation(monkeypatch, qapp):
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
            scroll_area = window.pages.widget(index)
            assert isinstance(scroll_area, main_window.QScrollArea)
            assert scroll_area.widgetResizable()
            assert scroll_area.widget() is expected_page
        assert window.dashboard_page is not None
        assert window.new_inspection_page is not None
        assert window.history_page is not None
        assert window.hardware_page is not None
        assert window.about_page is not None
        assert set(window.nav_buttons) == {0, 1, 2, 3}
        assert window.nav_buttons[0].isChecked()
        assert "background-color: #F1F5F9" in window.styleSheet()
        assert "#0D9488" in window.styleSheet()
        assert "font-size: 10pt" in window.styleSheet()
        assert "font-size: 20pt" in window.styleSheet()
        assert "Segoe UI" in window.styleSheet()
        assert window.dashboard_page.recent_table.columnCount() == 6

        page = window.new_inspection_page
        assert page.phone_button.text() == "Send from phone"
        assert page.feature_tabs.count() == 7
        assert page.feature_tabs.tabBar().isHidden()
        assert set(page.workflow_buttons) == {
            "Read labels", "Reference comparison", "Review findings",
            "Component suggestions", "Visual AI", "Reports",
        }
        assert not page.wire_mode_button.isEnabled()
        assert "not trained" in page.wire_mode_button.text()
        assert page.photo_workspace.count() == 3
        assert len(page.feature_back_buttons) == 6
        assert not page.photos_overview.isHidden()

        # Each tool opens a separate feature page and offers a direct return to photos.
        for label, expected_index in (
            ("Read labels", 1),
            ("Reference comparison", 2),
            ("Review findings", 3),
            ("Component suggestions", 4),
            ("Visual AI", 5),
            ("Reports", 6),
        ):
            page.workflow_buttons[label].click()
            assert page.feature_tabs.currentIndex() == expected_index
            assert page.photos_overview.isHidden()
            page.feature_back_buttons[expected_index - 1].click()
            assert page.feature_tabs.currentIndex() == 0
            assert not page.photos_overview.isHidden()

        assert [page.feature_tabs.tabText(i) for i in range(7)] == [
            "01  Photos", "02  OCR", "03  Reference", "04  Review",
            "05  Components", "06  Visual AI", "07  Reports",
        ]
        assert page.file_list.count() == 0
        assert page.ocr_words_table.columnCount() == 6
        assert page.ocr_thumbnail_strip is not None
        assert page.ocr_image_scroll is not None
        assert not page.ocr_button.isEnabled()
        assert not page.batch_ocr_button.isEnabled()
        assert not page.full_batch_button.isEnabled()
        assert not page.save_ocr_edits_button.isEnabled()
        assert not page.batch_ocr_button.isEnabled()
        assert not page.full_batch_button.isEnabled()
        assert not page.compare_button.isEnabled()
        assert not page.qc_button.isEnabled()
        assert not page.vision_button.isEnabled()
        assert not page.qc_mark_reviewed_button.isEnabled()
        assert not page.qc_reopen_button.isEnabled()
        assert page.qc_review_table.columnCount() == 4
        assert "YOLO first" in page.component_button.text()
        assert "Qwen3-VL" in page.vision_button.text()
        assert not page.vision_observation_selector.isEnabled()
        assert not page.vision_confirm_button.isEnabled()
        assert not page.vision_dismiss_button.isEnabled()
        assert not page.vision_reopen_button.isEnabled()
        assert not page.export_pdf_button.isEnabled()
        assert not page.export_json_button.isEnabled()
        assert page.original_preview_button.isCheckable()
        assert page.marked_preview_button.isCheckable()
    finally:
        window.close()
        qapp.processEvents()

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
        assert page.selected_label.text().endswith("ORIGINAL PHOTOGRAPH")
        assert page.marked_preview_button.isEnabled()

        page._set_preview_mode("marked")
        assert page.selected_label.text().endswith("COLOUR-CODED COMPARISON")
        assert page.marked_preview_button.isEnabled()
        assert page.preview.pixmap() is not None
        assert not page.preview.pixmap().isNull()
    finally:
        page.close()


def test_settings_show_hardware_and_runtime_status_grid(monkeypatch, qapp):
    from desktop.app import main_window

    page = main_window.HardwareDiagnosticsPage()
    try:
        assert isinstance(page.cpu_card, main_window.RuntimeStatusCard)
        assert isinstance(page.gpu_card, main_window.RuntimeStatusCard)
        assert isinstance(page.ocr_card, main_window.RuntimeStatusCard)
        assert isinstance(page.ai_card, main_window.RuntimeStatusCard)
        assert set(page.ai_badges) == {"yolo", "grounding", "qwen"}
        assert page.details.isHidden()
        assert page.details_toggle.isCheckable()
        page.details_toggle.setChecked(True)
        assert not page.details.isHidden()
        page.details_toggle.setChecked(False)
        assert page.details.isHidden()
    finally:
        page.close()


def test_settings_do_not_mark_yolo_ready_without_a_panel_checkpoint(tmp_path, monkeypatch, qapp):
    from desktop.app import main_window
    from desktop.services.hardware_info import HardwareReport
    from desktop.services.runtime_check import RuntimeCheck

    model_path = tmp_path / "models" / "panel_components.pt"
    model_path.parent.mkdir()
    monkeypatch.setattr(main_window, "configured_model_path", lambda: model_path)
    report = HardwareReport(
        operating_system="Windows 11",
        architecture="AMD64",
        ram_gb=16.0,
        processors=8,
        graphics_adapters=["NVIDIA Quadro P620"],
        graphics_type="Dedicated",
        meets_ram_minimum=None,
        has_graphics_adapter=True,
        execution_guidance="CPU fallback remains available.",
        notes=[],
    )
    checks = [
        RuntimeCheck("Tesseract OCR", True, True, "READY", ["Version: 5.4.0"]),
        RuntimeCheck("YOLO / PyTorch", True, True, "GPU RUNTIME AVAILABLE", ["Ultralytics installed"]),
        RuntimeCheck("Grounding DINO", False, False, "SETUP INCOMPLETE", ["Local checkpoint missing"]),
        RuntimeCheck("Ollama / Qwen3-VL 2B", False, False, "OLLAMA NOT RUNNING", ["Local Ollama unavailable"]),
    ]
    page = main_window.HardwareDiagnosticsPage()
    try:
        page._show_report((report, checks))
        assert page.ai_badges["yolo"].text() == "YOLO · WEIGHTS MISSING"
        assert page.ai_badges["yolo"].objectName() == "status_warning"
        assert "trained checkpoint: missing" in page.ai_card.detail_label.text()

        model_path.write_bytes(b"test checkpoint placeholder")
        page._show_report((report, checks))
        assert page.ai_badges["yolo"].text() == "YOLO · CHECKPOINT FOUND"
        assert page.ai_badges["yolo"].objectName() == "status_warning"
    finally:
        page.close()


def test_ocr_workbench_loads_edits_and_persists_word_text(tmp_path, monkeypatch, qapp):
    import json
    from PIL import Image
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QListWidgetItem
    from desktop.app import main_window

    folder = tmp_path / "inspection-ocr"
    originals = folder / "originals"
    results = folder / "results"
    originals.mkdir(parents=True)
    results.mkdir()
    photo = originals / "panel.jpg"
    Image.new("RGB", (320, 200), "white").save(photo)
    annotated = results / "panel_ocr_annotated.png"
    Image.new("RGB", (320, 200), "white").save(annotated)
    result_path = results / "panel_ocr.json"
    result_path.write_text(json.dumps({
        "engine": "Tesseract",
        "text": "MCB 01",
        "words": [
            {"text": "MCB", "confidence": 96.4,
             "box": {"x": 10, "y": 12, "width": 50, "height": 18},
             "block": 1, "paragraph": 1, "line": 1},
            {"text": "01", "confidence": 62.5,
             "box": {"x": 66, "y": 12, "width": 20, "height": 18},
             "block": 1, "paragraph": 1, "line": 1},
        ],
    }), encoding="utf-8")

    page = main_window.NewInspectionPage()
    try:
        page.inspection_folder = folder
        item = QListWidgetItem(photo.name)
        item.setData(Qt.ItemDataRole.UserRole, str(photo))
        page.file_list.addItem(item)
        page.ocr_results_by_image[str(photo)] = str(result_path)
        page.file_list.setCurrentItem(item)

        assert page.ocr_words_table.rowCount() == 2
        assert page.ocr_words_table.item(0, 0).text() == "MCB"
        assert page.ocr_words_table.item(0, 1).text() == "96.4%"
        assert page.ocr_thumbnail_strip.count() == 1
        assert page.ocr_image_view.pixmap() is not None
        assert not page.ocr_image_view.pixmap().isNull()

        page.ocr_words_table.item(0, 0).setText("MCCB")
        assert page.save_ocr_edits_button.isEnabled()
        page.save_ocr_edits()
        saved = json.loads(result_path.read_text(encoding="utf-8"))
        assert saved["words"][0]["text"] == "MCCB"
        assert saved["text"] == "MCCB 01"
        assert not page.save_ocr_edits_button.isEnabled()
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
        assert window.topbar_title.text() == "WORKSPACE  /  NEW INSPECTION"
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
        assert window.topbar_title.text() == "WORKSPACE  /  NEW INSPECTION"
        assert window.nav_buttons[1].isChecked()
        assert sum(button.isChecked() for button in window.nav_buttons.values()) == 1

        window.new_inspection_page.workflow_buttons["Read labels"].click()
        assert window.topbar_title.text() == (
            "WORKSPACE  /  NEW INSPECTION  /  OCR WORKBENCH"
        )
        window.new_inspection_page.feature_back_buttons[0].click()
        assert window.topbar_title.text() == "WORKSPACE  /  NEW INSPECTION"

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


def test_history_status_filter_and_export_menu(monkeypatch, qapp):
    from desktop.app import main_window

    monkeypatch.setattr(main_window, "list_inspections", lambda limit=100: [])
    page = main_window.InspectionHistoryPage()
    try:
        page._rows = [
            {"id": "1", "title": "Active panel", "photo_count": 1, "status": "IN_PROGRESS",
             "created_at": "2026-12-14T10:00:00+00:00"},
            {"id": "2", "title": "Completed panel", "photo_count": 2, "status": "COMPLETE",
             "created_at": "2026-12-13T10:00:00+00:00"},
            {"id": "3", "title": "Review panel", "photo_count": 3, "status": "NEEDS_REVIEW",
             "created_at": "2026-12-12T10:00:00+00:00"},
            {"id": "4", "title": "Failed panel", "photo_count": 1, "status": "FAILED",
             "created_at": "2026-12-11T10:00:00+00:00"},
        ]
        page._apply_filter()
        assert page.records.rowCount() == 4
        assert page.records.cellWidget(0, 3).objectName() == "status_warning"
        assert page.records.cellWidget(1, 3).objectName() == "status_ready"
        assert page.records.cellWidget(2, 3).objectName() == "status_warning"
        assert page.records.cellWidget(3, 3).objectName() == "status_error"

        page.status_filter.setCurrentIndex(3)
        assert page.records.rowCount() == 1
        assert page.records.item(0, 0).text() == "Review panel"

        assert page.export_button.text().startswith("Export")
        assert [action.text() for action in page.export_menu.actions()] == [
            "Export PDF…", "Export JSON…"
        ]
        assert not page.export_button.isEnabled()
        page.records.selectRow(0)
        assert page.export_button.isEnabled()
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
    copied_photo = tmp_path / "saved-panel.jpg"
    created = []
    monkeypatch.setattr(
        main_window.QFileDialog,
        "getOpenFileNames",
        lambda *args, **kwargs: (["source-panel.jpg"], ""),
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
        lambda source, destination: copied_photo,
    )
    monkeypatch.setattr(main_window, "add_inspection_photo", lambda *args: None)

    page = main_window.NewInspectionPage()
    try:
        page.title_input.setText("  MCC Line 1 Control Panel  ")
        page.add_photographs()

        assert created == [("inspection-demo", str(folder), "MCC Line 1 Control Panel")]
        assert page.current_inspection_title == "MCC Line 1 Control Panel"
        assert page.title_input.text() == "MCC Line 1 Control Panel"
        assert page.file_list.count() == 1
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
