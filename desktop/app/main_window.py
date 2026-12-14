from __future__ import annotations

import sqlite3
from PySide6.QtCore import Qt, QThread, Signal, Slot
from PySide6.QtGui import QPixmap
from pathlib import Path
from desktop.services.image_store import create_inspection_folder, import_original_image
from desktop.services.sqlite_store import initialize_database, create_inspection, add_inspection_photo, list_inspections
from desktop.services.hardware_info import get_hardware_report
from desktop.services.runtime_check import run_ai_runtime_checks
from desktop.services.open_vocabulary_detector import detect_open_vocabulary_components, save_proposal_overlay
from desktop.services.ocr_service import run_tesseract_ocr
from desktop.services.reference_compare import compare_ocr_to_reference, save_comparison_report
from desktop.services.result_presentation import (
    render_component_result_html, render_comparison_result_html, render_ocr_result_html,
)
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QFileDialog,
    QMainWindow, QPushButton, QStackedWidget, QTabWidget, QVBoxLayout, QWidget, QMessageBox,
    QTextEdit, QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView, QGroupBox,
)

APP_STYLE = """
QMainWindow, QWidget#root { background: #F4F6F8; color: #182230; }
QWidget { font-family: "Segoe UI"; font-size: 10pt; }
QFrame#sidebar { background: #172B45; border: none; }
QLabel#brand { color: #FFFFFF; font-size: 16pt; font-weight: 750; padding: 5px 4px 2px 4px; }
QLabel#brand_sub { color: #AFC0D2; font-size: 8pt; padding: 0 4px 18px 4px; }
QLabel#nav_section { color: #8499AE; font-size: 8pt; font-weight: 700; padding: 12px 10px 5px 10px; }
QPushButton#nav_button { background: transparent; color: #D8E1EA; border: none; border-radius: 7px; text-align: left; padding: 11px 12px; font-weight: 550; }
QPushButton#nav_button:hover { background: #203B59; }
QPushButton#nav_button:checked { background: #294766; color: #FFFFFF; font-weight: 700; }
QLabel#side_note { color: #B7C6D5; background: #203B59; border: 1px solid #34516E; border-radius: 8px; padding: 12px; }
QLabel#page_title { color: #172B45; font-size: 22pt; font-weight: 720; }
QLabel#page_subtitle { color: #687789; font-size: 10pt; }
QLabel#muted { color: #687789; }
QFrame#panel, QFrame#metric, QFrame#step_card { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 9px; }
QLabel#metric_value { color: #172B45; font-size: 22pt; font-weight: 700; }
QLabel#metric_label { color: #687789; font-size: 8pt; font-weight: 700; }
QLabel#section_title { color: #172B45; font-size: 12pt; font-weight: 700; }
QLabel#step_number { color: #1F5F99; font-size: 11pt; font-weight: 800; }
QLabel#step_title { color: #172B45; font-weight: 700; }
QPushButton { background: #1F5F99; color: #FFFFFF; border: 1px solid #1F5F99; border-radius: 7px; padding: 10px 15px; font-weight: 650; }
QPushButton:hover { background: #194D7D; }
QPushButton:disabled { background: #C4CDD6; border-color: #C4CDD6; color: #687789; }
QPushButton#secondary { background: #FFFFFF; color: #1F5F99; border: 1px solid #CCD8E3; }
QPushButton#secondary:hover { background: #EEF4F8; }
QPushButton#subtle { background: #EEF3F7; color: #30465C; border: 1px solid #D9E2EA; }
QPushButton#subtle:hover { background: #E3EBF2; }
QFrame#preview_frame { background: #FFFFFF; border: 1px solid #DCE4EB; border-radius: 8px; }
QGroupBox { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 9px; margin-top: 12px; padding: 12px 10px 10px 10px; font-weight: 700; color: #30465C; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; }
QListWidget, QTableWidget, QLineEdit { background: #FFFFFF; border: 1px solid #DCE4EB; border-radius: 7px; padding: 6px; color: #26394B; }
QListWidget::item { padding: 8px; border-radius: 5px; }
QListWidget::item:selected { background: #E7F0F7; color: #174D7A; }
QHeaderView::section { background: #EEF3F7; color: #40546A; border: none; padding: 9px; font-weight: 700; }
QTextEdit { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 7px; padding: 9px; color: #26394B; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 7px; }
QTabBar::tab { background: #EAF0F5; color: #536679; padding: 9px 14px; margin-right: 4px; border-top-left-radius: 6px; border-top-right-radius: 6px; }
QTabBar::tab:selected { background: #FFFFFF; color: #174D7A; font-weight: 700; }
QLabel#status { color: #526273; padding: 7px 12px; background: #FFFFFF; border-top: 1px solid #E1E6EC; }
"""


class TaskWorker(QThread):
    """Run slow local operations without blocking the Qt interface."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, task, parent=None) -> None:
        super().__init__(parent)
        self.task = task

    def run(self) -> None:
        try:
            self.succeeded.emit(self.task())
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class MetricCard(QFrame):
    def __init__(self, label: str, value: str, note: str) -> None:
        super().__init__()
        self.setObjectName("metric")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(5)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("metric_value")
        self.note_label = QLabel(note)
        self.note_label.setObjectName("muted")
        heading = QLabel(label)
        heading.setObjectName("metric_label")
        layout.addWidget(heading)
        layout.addWidget(self.value_label)
        layout.addWidget(self.note_label)

    def update_value(self, value: str, note: str) -> None:
        self.value_label.setText(value)
        self.note_label.setText(note)


class DashboardPage(QWidget):
    def __init__(self, on_new_inspection, on_history) -> None:
        super().__init__()
        self.on_new_inspection = on_new_inspection
        self.on_history = on_history
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(18)

        title = QLabel("Good to see you")
        title.setObjectName("page_title")
        subtitle = QLabel("Your workspace for reviewing electrical-panel photographs.")
        subtitle.setObjectName("page_subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.inspection_metric = MetricCard("INSPECTIONS", "0", "Saved on this computer")
        self.photo_metric = MetricCard("PHOTOGRAPHS", "0", "Original images stored locally")
        self.storage_metric = MetricCard("WORK MODE", "Offline", "Your inspection files stay local")
        metrics.addWidget(self.inspection_metric)
        metrics.addWidget(self.photo_metric)
        metrics.addWidget(self.storage_metric)
        layout.addLayout(metrics)

        hero = QFrame()
        hero.setObjectName("panel")
        hero_layout = QHBoxLayout(hero)
        hero_layout.setContentsMargins(24, 22, 24, 22)
        hero_layout.setSpacing(18)
        intro = QVBoxLayout()
        heading = QLabel("Start a new inspection")
        heading.setStyleSheet("font-size: 16pt; font-weight: 750; color: #172B45;")
        description = QLabel(
            "Add cabinet photos, read visible labels, compare them with your reference "
            "list and review the suggested findings."
        )
        description.setWordWrap(True)
        description.setObjectName("muted")
        intro.addWidget(heading)
        intro.addWidget(description)
        intro.addStretch(1)
        start_button = QPushButton("＋  Create inspection")
        start_button.setMinimumWidth(190)
        start_button.setMinimumHeight(44)
        start_button.clicked.connect(on_new_inspection)
        hero_layout.addLayout(intro, 1)
        hero_layout.addWidget(start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(hero)

        steps_title = QLabel("How an inspection works")
        steps_title.setObjectName("section_title")
        layout.addWidget(steps_title)
        steps = QHBoxLayout()
        steps.setSpacing(12)
        for number, heading_text, body_text in [
            ("01", "Add photographs", "Import clear photos of the cabinet and its labels."),
            ("02", "Read and compare", "Run OCR and compare text with a CSV or Excel list."),
            ("03", "Review findings", "Check every result against the original photograph."),
        ]:
            card = QFrame()
            card.setObjectName("step_card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 15, 16, 15)
            number_label = QLabel(number)
            number_label.setObjectName("step_number")
            step_heading = QLabel(heading_text)
            step_heading.setObjectName("step_title")
            body = QLabel(body_text)
            body.setObjectName("muted")
            body.setWordWrap(True)
            card_layout.addWidget(number_label)
            card_layout.addWidget(step_heading)
            card_layout.addWidget(body)
            card_layout.addStretch(1)
            steps.addWidget(card, 1)
        layout.addLayout(steps)

        recent_header = QHBoxLayout()
        recent_title = QLabel("Recent inspections")
        recent_title.setObjectName("section_title")
        history_button = QPushButton("View all")
        history_button.setObjectName("secondary")
        history_button.clicked.connect(on_history)
        recent_header.addWidget(recent_title)
        recent_header.addStretch(1)
        recent_header.addWidget(history_button)
        layout.addLayout(recent_header)
        self.recent_list = QListWidget()
        self.recent_list.setMaximumHeight(140)
        layout.addWidget(self.recent_list)
        layout.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        try:
            total_rows = list_inspections(limit=500)
            recent_rows = total_rows[:5]
            total_photos = sum(int(row.get("photo_count", 0)) for row in total_rows)
            self.inspection_metric.update_value(str(len(total_rows)), "Saved inspection workspaces")
            self.photo_metric.update_value(str(total_photos), "Imported original photographs")
            self.recent_list.clear()
            if not recent_rows:
                self.recent_list.addItem("No inspections yet. Select “Create inspection” to begin.")
            else:
                for row in recent_rows:
                    date_text = str(row.get("created_at", "")).replace("T", " ")[:16]
                    self.recent_list.addItem(
                        f"{row.get('title', 'Untitled inspection')}    •    "
                        f"{row.get('photo_count', 0)} photo(s)    •    {date_text}"
                    )
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self.inspection_metric.update_value("Unavailable", "Could not read local database")
            self.photo_metric.update_value("—", str(exc))
            self.recent_list.clear()
            self.recent_list.addItem("Recent inspections could not be loaded.")


class InspectionHistoryPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 24)
        layout.setSpacing(14)
        title = QLabel("Inspection history")
        title.setObjectName("page_title")
        subtitle = QLabel("Find previously saved inspection workspaces on this computer.")
        subtitle.setObjectName("page_subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by inspection name, status or date…")
        self.search.textChanged.connect(self._apply_filter)
        layout.addWidget(self.search)

        self.records = QTableWidget(0, 4)
        self.records.setHorizontalHeaderLabels(["INSPECTION", "PHOTOS", "STATUS", "CREATED"])
        self.records.verticalHeader().setVisible(False)
        self.records.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.records.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.records.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.records.setAlternatingRowColors(True)
        self.records.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            self.records.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        layout.addWidget(self.records, 1)

        footer = QHBoxLayout()
        self.count_label = QLabel("0 inspections")
        self.count_label.setObjectName("muted")
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("secondary")
        self.refresh_button.clicked.connect(self.refresh)
        footer.addWidget(self.count_label)
        footer.addStretch(1)
        footer.addWidget(self.refresh_button)
        layout.addLayout(footer)
        self._rows = []
        self.refresh()

    def refresh(self) -> None:
        try:
            self._rows = list_inspections(limit=500)
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self._rows = []
            self.records.setRowCount(0)
            self.count_label.setText(f"Could not load inspection history: {exc}")
            return
        self._apply_filter()

    def _apply_filter(self, _query=None) -> None:
        query = self.search.text().strip().casefold()
        rows = [
            row for row in self._rows
            if not query or query in " ".join(
                str(row.get(key, "")) for key in
                ("title", "status", "created_at", "photo_count")
            ).casefold()
        ]
        self.records.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            created = str(row.get("created_at", "")).replace("T", " ")[:16]
            values = (
                str(row.get("title", "Untitled inspection")),
                str(row.get("photo_count", 0)),
                str(row.get("status", "IN_PROGRESS")).replace("_", " ").title(),
                created,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.records.setItem(row_index, column, item)
        self.count_label.setText(f"Showing {len(rows)} of {len(self._rows)} inspections")


class HardwareDiagnosticsPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        title = QLabel("Hardware & AI diagnostics")
        title.setObjectName("page_title")
        subtitle = QLabel("Review hardware, free GPU memory and optional AI runtime readiness. CPU remains available as a fallback.")
        subtitle.setObjectName("muted")
        self.details = QTextEdit()
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(260)
        self.refresh_button = QPushButton("Refresh hardware scan")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.refresh_button, alignment=Qt.AlignmentFlag.AlignLeft)
        self.details.setPlainText("Open Settings to scan this computer's hardware.")
        layout.addWidget(self.details, 1)

    def refresh(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Scanning…")
        self.details.setPlainText("Checking hardware, Tesseract, optional AI runtimes and local model availability…")
        worker = TaskWorker(lambda: (get_hardware_report(), run_ai_runtime_checks()), self)
        self._worker = worker
        worker.succeeded.connect(self._show_report)
        worker.failed.connect(self._show_failure)
        worker.finished.connect(self._finish_refresh)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    @Slot(object)
    def _show_report(self, result) -> None:
        report, checks = result
        ram_text = "Unknown" if report.ram_gb is None else f"{report.ram_gb:.1f} GB"
        gpu_lines = report.graphics_adapters or ["No graphics adapter detected"]
        lines = [
            "SYSTEM",
            f"Operating system: {report.operating_system}",
            f"Architecture: {report.architecture}",
            f"Processor logical cores: {report.processors}",
            "",
            "MEMORY",
            f"Installed RAM: {ram_text}",
            "RAM policy: INFORMATION ONLY — no fixed RAM gate",
            "",
            "GRAPHICS",
            f"Graphics category: {report.graphics_type}",
            *[f"- {name}" for name in gpu_lines],
            "",
            "COMPATIBILITY GUIDANCE",
            report.execution_guidance,
            "",
            "IMPORTANT NOTES",
            *[f"- {note}" for note in report.notes],
            "",
            "This scan reports hardware information and optional runtime readiness. CPU mode is the baseline; GPU acceleration is optional. "
            "Free VRAM is queried when PyTorch exposes it. This is not a speed benchmark and cannot guarantee that a particular model will fit.",
            "CUDA is selected only when its runtime probe and a model-specific free-memory threshold pass; recognized CUDA out-of-memory errors trigger one CPU retry.",
            "",
            "LOCAL RUNTIME CHECKS",
        ]
        for check in checks:
            lines.extend(["", f"{check.name}: {check.status}"])
            lines.extend(f"- {detail}" for detail in check.details)
        self.details.setPlainText("\n".join(lines))

    @Slot(str)
    def _show_failure(self, message: str) -> None:
        self.details.setPlainText(f"Hardware scan could not complete: {message}")

    @Slot()
    def _finish_refresh(self) -> None:
        self._worker = None
        self.refresh_button.setEnabled(True)
        self.refresh_button.setText("Refresh hardware scan")

class PlaceholderPage(QWidget):
    def __init__(self, heading: str, description: str) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        title = QLabel(heading)
        title.setObjectName("page_title")
        body = QLabel(description)
        body.setObjectName("muted")
        body.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addStretch(1)


class NewInspectionPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.inspection_folder = None
        self.reference_path = None
        self.ocr_results_by_image = {}
        self.ocr_text_by_image = {}
        self.ocr_html_by_image = {}
        self.comparison_output_by_image = {}
        self.component_output_by_image = {}
        self._worker = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button = None
        self._normal_button_text = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        title = QLabel("New inspection")
        title.setObjectName("page_title")
        subtitle = QLabel("Follow the steps from left to right. You can run each check when you are ready.")
        subtitle.setObjectName("page_subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        steps = QHBoxLayout()
        steps.setSpacing(8)
        for number, label in [("1", "Add photos"), ("2", "Read labels"), ("3", "Review results")]:
            step = QFrame()
            step.setObjectName("step_card")
            step_layout = QHBoxLayout(step)
            step_layout.setContentsMargins(12, 8, 12, 8)
            badge = QLabel(number)
            badge.setObjectName("step_number")
            text_label = QLabel(label)
            text_label.setObjectName("step_title")
            step_layout.addWidget(badge)
            step_layout.addWidget(text_label)
            steps.addWidget(step, 1)
        layout.addLayout(steps)

        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        photo_group = QGroupBox("STEP 1  •  PHOTOGRAPHS")
        photo_layout = QVBoxLayout(photo_group)
        photo_hint = QLabel("Add one or more clear cabinet photos.")
        photo_hint.setObjectName("muted")
        photo_hint.setWordWrap(True)
        self.add_button = QPushButton("＋  Add cabinet photos")
        self.add_button.setMinimumHeight(38)
        self.add_button.clicked.connect(self.add_photographs)
        self.count_label = QLabel("No photos added yet")
        self.count_label.setObjectName("muted")
        photo_layout.addWidget(photo_hint)
        photo_layout.addWidget(self.add_button)
        photo_layout.addWidget(self.count_label)
        action_row.addWidget(photo_group, 1)

        text_group = QGroupBox("STEP 2  •  READ LABELS")
        text_layout = QVBoxLayout(text_group)
        text_hint = QLabel("Read visible text from the selected photo.")
        text_hint.setObjectName("muted")
        text_hint.setWordWrap(True)
        self.ocr_button = QPushButton("Read text (OCR)")
        self.ocr_button.setMinimumHeight(38)
        self.ocr_button.clicked.connect(self.run_ocr)
        self.ocr_button.setEnabled(False)
        text_layout.addWidget(text_hint)
        text_layout.addWidget(self.ocr_button)
        text_layout.addStretch(1)
        action_row.addWidget(text_group, 1)

        review_group = QGroupBox("STEP 3  •  CHECK AGAINST REFERENCE")
        review_layout = QVBoxLayout(review_group)
        self.reference_button = QPushButton("Choose CSV / Excel file")
        self.reference_button.setObjectName("secondary")
        self.reference_button.clicked.connect(self.choose_reference)
        self.compare_button = QPushButton("Compare labels")
        self.compare_button.setMinimumHeight(38)
        self.compare_button.clicked.connect(self.compare_reference)
        self.compare_button.setEnabled(False)
        self.reference_label = QLabel("No reference file selected")
        self.reference_label.setObjectName("muted")
        self.reference_label.setWordWrap(True)
        review_layout.addWidget(self.reference_button)
        review_layout.addWidget(self.reference_label)
        review_layout.addWidget(self.compare_button)
        action_row.addWidget(review_group, 1)
        layout.addLayout(action_row)

        optional_row = QHBoxLayout()
        optional_note = QLabel(
            "Optional AI tool: suggest possible components from the photo. "
            "Requires Grounding DINO to be installed with its local model files."
        )
        optional_note.setObjectName("muted")
        optional_note.setWordWrap(True)
        self.component_button = QPushButton("Suggest components")
        self.component_button.setObjectName("subtle")
        self.component_button.clicked.connect(self.run_component_scan)
        self.component_button.setEnabled(False)
        optional_row.addWidget(optional_note, 1)
        optional_row.addWidget(self.component_button)
        layout.addLayout(optional_row)

        gallery_header = QHBoxLayout()
        gallery_title = QLabel("Photograph preview")
        gallery_title.setObjectName("section_title")
        gallery_hint = QLabel("Select a photo from the list to review it.")
        gallery_hint.setObjectName("muted")
        gallery_header.addWidget(gallery_title)
        gallery_header.addStretch(1)
        gallery_header.addWidget(gallery_hint)
        layout.addLayout(gallery_header)

        content = QHBoxLayout()
        content.setSpacing(10)
        self.file_list = QListWidget()
        self.file_list.setMinimumWidth(220)
        self.file_list.setMaximumWidth(300)
        self.file_list.currentItemChanged.connect(self.show_preview)
        self.preview = QLabel("Your selected photograph will appear here")
        self.preview.setObjectName("preview_frame")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(380, 240)
        self.preview.setWordWrap(True)
        content.addWidget(self.file_list, 1)
        content.addWidget(self.preview, 2)
        layout.addLayout(content, 2)

        results_header = QHBoxLayout()
        results_title = QLabel("Review results")
        results_title.setObjectName("section_title")
        results_header.addWidget(results_title)
        results_header.addStretch(1)
        layout.addLayout(results_header)

        self.result_tabs = QTabWidget()
        self.result_tabs.setDocumentMode(True)
        self.results = QTextEdit()
        self.results.setReadOnly(True)
        self.results.setPlaceholderText("Text read from the selected photo will appear here.")
        self.comparison_results = QTextEdit()
        self.comparison_results.setReadOnly(True)
        self.comparison_results.setPlaceholderText("Choose a reference file and compare after running OCR.")
        self.component_results = QTextEdit()
        self.component_results.setReadOnly(True)
        self.component_results.setPlaceholderText("Optional component suggestions appear here after a model is installed.")
        self.result_tabs.addTab(self.results, "Text read")
        self.result_tabs.addTab(self.comparison_results, "Reference check")
        self.result_tabs.addTab(self.component_results, "Component suggestions")
        self.result_tabs.setMinimumHeight(190)
        layout.addWidget(self.result_tabs, 2)

        self.info_label = QLabel("Ready. Original photographs are preserved; all AI findings must be checked by a person.")
        self.info_label.setObjectName("muted")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)

    def add_photographs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Select electrical panel photographs", "", "Images (*.jpg *.jpeg *.png *.bmp *.webp)")
        if not paths:
            return
        if self.inspection_folder is None:
            self.inspection_folder = create_inspection_folder()
            try:
                # Create the parent inspection row before inserting photos.
                # inspection_photos has a foreign key to inspections(id).
                create_inspection(
                    self.inspection_folder.name,
                    str(self.inspection_folder),
                    title=f"Inspection {self.inspection_folder.name[-6:]}",
                )
            except sqlite3.Error as exc:
                QMessageBox.critical(
                    self, "Could not create inspection",
                    f"The local inspection database could not create this workspace.\\n\\n{exc}",
                )
                self.inspection_folder = None
                return

        imported, errors = 0, []
        for source in paths:
            try:
                saved = import_original_image(source, self.inspection_folder / "originals")
                # Save the photo record before adding it to the visible list so
                # the UI never shows a photo as imported when persistence failed.
                add_inspection_photo(self.inspection_folder.name, str(saved))
                item = QListWidgetItem(saved.name)
                item.setData(Qt.ItemDataRole.UserRole, str(saved))
                self.file_list.addItem(item)
                imported += 1
            except (OSError, ValueError, sqlite3.Error) as exc:
                errors.append(f"{source}: {exc}")
        self.count_label.setText(f"{self.file_list.count()} photograph(s) in this workspace")
        self.ocr_button.setEnabled(self.file_list.count() > 0)
        self.component_button.setEnabled(self.file_list.count() > 0)
        if self.file_list.count() and self.file_list.currentRow() < 0:
            self.file_list.setCurrentRow(0)
        if errors:
            QMessageBox.warning(self, "Some images were not imported", "\n".join(errors[:8]))
        elif imported:
            self.info_label.setText(f"Imported {imported} original image(s). Select one and run OCR.")

    def _start_background_task(self, task, busy_button, busy_text, normal_text, on_success, on_failure):
        if self._worker is not None and self._worker.isRunning():
            return
        for widget in (
            self.add_button, self.ocr_button, self.reference_button,
            self.compare_button, self.component_button, self.file_list,
        ):
            widget.setEnabled(False)
        busy_button.setText(busy_text)
        self.info_label.setText("Working locally in the background. The window remains responsive.")
        worker = TaskWorker(task, self)
        self._worker = worker
        self._worker_success_callback = on_success
        self._worker_failure_callback = on_failure
        self._busy_button = busy_button
        self._normal_button_text = normal_text
        worker.succeeded.connect(self._handle_task_success)
        worker.failed.connect(self._handle_task_failure)
        worker.finished.connect(self._handle_task_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    @Slot(object)
    def _handle_task_success(self, result) -> None:
        if self._worker_success_callback is not None:
            self._worker_success_callback(result)

    @Slot(str)
    def _handle_task_failure(self, message: str) -> None:
        if self._worker_failure_callback is not None:
            self._worker_failure_callback(message)

    @Slot()
    def _handle_task_finished(self) -> None:
        self._finish_background_task()

    def _finish_background_task(self) -> None:
        busy_button = self._busy_button
        self._worker = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button = None
        if busy_button is not None:
            busy_button.setText(self._normal_button_text)
        self.add_button.setEnabled(True)
        self.file_list.setEnabled(True)
        self.reference_button.setEnabled(True)
        has_images = self.file_list.count() > 0
        self.ocr_button.setEnabled(has_images)
        self.component_button.setEnabled(has_images)
        current = self.file_list.currentItem()
        current_key = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.compare_button.setEnabled(
            self.reference_path is not None and current_key in self.ocr_results_by_image
        )

    def run_ocr(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        output_dir = self.inspection_folder / "results"

        def on_success(result):
            self.ocr_results_by_image[image_key] = result["json_path"]
            self.ocr_text_by_image[image_key] = result["text"]
            self.ocr_html_by_image[image_key] = render_ocr_result_html(result)
            if self._current_image_key() == image_key:
                self.results.setHtml(self.ocr_html_by_image[image_key])
                self.compare_button.setEnabled(self.reference_path is not None)
                self.result_tabs.setCurrentWidget(self.results)
            self.info_label.setText(
                f"OCR complete: {result['word_count']} words read using "
                f"Tesseract {result['engine_version']}. Check important labels on the photo."
            )

        def on_failure(message):
            QMessageBox.warning(self, "OCR could not run", message)
            self.info_label.setText("OCR did not complete. Review the Tesseract diagnostic message.")

        self._start_background_task(
            lambda: run_tesseract_ocr(image_key, output_dir),
            self.ocr_button, "Running OCR…", "Run OCR on selected image",
            on_success, on_failure,
        )

    def run_component_scan(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        output_dir = self.inspection_folder / "results"

        def task():
            proposals = detect_open_vocabulary_components(image_key)
            overlay_path = save_proposal_overlay(image_key, proposals, output_dir)
            return proposals, overlay_path

        def on_success(result):
            proposals, overlay_path = result
            output_text = render_component_result_html(proposals, overlay_path)
            self.component_output_by_image[image_key] = output_text
            if self._current_image_key() == image_key:
                self.component_results.setHtml(output_text)
                overlay = QPixmap(str(overlay_path))
                if not overlay.isNull():
                    self.preview.setPixmap(overlay.scaled(
                        self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    ))
                self.result_tabs.setCurrentWidget(self.component_results)
            self.info_label.setText(
                f"Grounding DINO proposed {len(proposals)} region(s). Verify each against the original photo."
            )

        def on_failure(message):
            self.component_results.setPlainText(message)
            QMessageBox.warning(self, "Component scan unavailable", message)

        self._start_background_task(
            task, self.component_button, "Scanning components…",
            "Run Grounding DINO component scan", on_success, on_failure,
        )
    def choose_reference(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose wire-label reference", "",
            "Reference files (*.csv *.xlsx)"
        )
        if not path:
            return
        self.reference_path = path
        self.reference_label.setText(f"Selected: {Path(path).name}")
        self.comparison_output_by_image.clear()
        current = self.file_list.currentItem()
        current_key = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.compare_button.setEnabled(current_key in self.ocr_results_by_image)
        self.info_label.setText(f"Reference selected: {Path(path).name}. Run OCR before comparing.")
        self.comparison_results.setPlainText("Reference loaded. Select an image, run OCR, then compare.")
        self.result_tabs.setCurrentWidget(self.comparison_results)

    def compare_reference(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.reference_path is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        ocr_json = self.ocr_results_by_image.get(image_key)
        if ocr_json is None:
            QMessageBox.information(self, "Run OCR first", "Run OCR on the selected photograph before comparing it with the reference.")
            return
        try:
            report = compare_ocr_to_reference(ocr_json, self.reference_path)
            report_path = save_comparison_report(report, self.inspection_folder / "results")
            comparison_text = render_comparison_result_html(report, report_path)
            self.comparison_output_by_image[image_key] = comparison_text
            self.comparison_results.setHtml(comparison_text)
            self.result_tabs.setCurrentWidget(self.comparison_results)
            self.info_label.setText("Comparison complete. Review every item against the original panel photograph.")
        except (RuntimeError, OSError, ValueError) as exc:
            QMessageBox.warning(self, "Comparison could not run", str(exc))

    def _current_image_key(self):
        current = self.file_list.currentItem()
        return current.data(Qt.ItemDataRole.UserRole) if current else None

    def show_preview(self, current, previous=None) -> None:
        if current is None:
            self.preview.setText("Select a photograph to preview")
            self.preview.setPixmap(QPixmap())
            self.results.clear()
            self.comparison_results.clear()
            self.component_results.clear()
            self.compare_button.setEnabled(False)
            return
        image_key = current.data(Qt.ItemDataRole.UserRole)
        pixmap = QPixmap(image_key)
        if pixmap.isNull():
            self.preview.setText("Preview unavailable")
        else:
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        self.results.setHtml(
            self.ocr_html_by_image.get(
                image_key,
                "<html><body><p class='muted'>No OCR result for this photograph yet. Run OCR to read the visible labels.</p></body></html>",
            )
        )
        self.comparison_results.setHtml(
            self.comparison_output_by_image.get(
                image_key,
                "<html><body><p class='muted'>No reference check is available for this photograph yet.</p></body></html>",
            )
        )
        self.component_results.setHtml(
            self.component_output_by_image.get(
                image_key,
                "<html><body><p class='muted'>No component suggestions are available for this photograph yet.</p></body></html>",
            )
        )
        self.compare_button.setEnabled(
            self.reference_path is not None and image_key in self.ocr_results_by_image
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.show_preview(self.file_list.currentItem())


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        initialize_database()
        self.setWindowTitle("Panel Guard AI")
        self.resize(1380, 900)
        self.setMinimumSize(1040, 720)
        self.setStyleSheet(APP_STYLE)

        root = QWidget()
        root.setObjectName("root")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(242)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(15, 22, 15, 16)
        side_layout.setSpacing(5)

        brand = QLabel("PANEL GUARD AI")
        brand.setObjectName("brand")
        subtitle = QLabel("PANEL INSPECTION WORKSPACE")
        subtitle.setObjectName("brand_sub")
        side_layout.addWidget(brand)
        side_layout.addWidget(subtitle)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage(
            lambda: self.navigate_to(1),
            lambda: self.navigate_to(2),
        )
        self.new_inspection_page = NewInspectionPage()
        self.history_page = InspectionHistoryPage()
        self.hardware_page = HardwareDiagnosticsPage()
        self.about_page = PlaceholderPage(
            "About Panel Guard AI",
            "Panel Guard AI is an offline-first visual inspection aid. It helps organize cabinet "
            "photographs, read visible labels and compare extracted text with supplied references. "
            "Optional vision models can suggest regions for review. Findings are not electrical "
            "safety certification; a qualified person must verify every important result.",
        )
        for page in (
            self.dashboard_page,
            self.new_inspection_page,
            self.history_page,
            self.hardware_page,
            self.about_page,
        ):
            self.pages.addWidget(page)

        self.nav_buttons = {}
        self._add_navigation_section(
            side_layout,
            "WORKSPACE",
            [
                (0, "⌂", "Overview"),
                (1, "＋", "New inspection"),
                (2, "▤", "History"),
            ],
        )
        side_layout.addStretch(1)
        local_note = QLabel(
            "LOCAL WORKSPACE\nYour photographs and inspection records stay on this computer."
        )
        local_note.setObjectName("side_note")
        local_note.setWordWrap(True)
        side_layout.addWidget(local_note)
        self._add_navigation_section(
            side_layout,
            "APP",
            [
                (3, "⚙", "Settings"),
                (4, "ⓘ", "About"),
            ],
        )
        footer = QLabel("OFFLINE-FIRST  •  HUMAN REVIEW")
        footer.setStyleSheet("color: #8499AE; font-size: 8pt; padding: 14px 5px 2px 5px;")
        side_layout.addWidget(footer)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)

        status = QLabel(
            "●  Local workspace ready     •     CPU mode available     •     Optional GPU acceleration"
        )
        status.setObjectName("status")
        self.statusBar().addWidget(status, 1)
        self.navigate_to(0)

    def _add_navigation_section(self, layout, heading, items) -> None:
        section = QLabel(heading)
        section.setObjectName("nav_section")
        layout.addWidget(section)
        for page_index, icon, label in items:
            button = QPushButton(f"{icon}    {label}")
            button.setObjectName("nav_button")
            button.setCheckable(True)
            button.setAutoExclusive(False)
            button.clicked.connect(
                lambda _checked=False, index=page_index: self.navigate_to(index)
            )
            layout.addWidget(button)
            self.nav_buttons[page_index] = button

    def navigate_to(self, index: int) -> None:
        if not 0 <= index < self.pages.count():
            return
        self.pages.setCurrentIndex(index)
        for page_index, button in self.nav_buttons.items():
            button.setChecked(page_index == index)
        if index == 0:
            self.dashboard_page.refresh()
        elif index == 2:
            self.history_page.refresh()
        elif index == 3:
            self.hardware_page.refresh()

    def closeEvent(self, event) -> None:
        active_workers = [
            getattr(self.new_inspection_page, "_worker", None),
            getattr(self.hardware_page, "_worker", None),
        ]
        if any(worker is not None and worker.isRunning() for worker in active_workers):
            QMessageBox.information(
                self,
                "Local task still running",
                "Wait for the current OCR, component scan or diagnostics task to finish before closing Panel Guard AI.",
            )
            event.ignore()
            return
        super().closeEvent(event)

