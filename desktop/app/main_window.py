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
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QFileDialog,
    QMainWindow, QPushButton, QStackedWidget, QTabWidget, QVBoxLayout, QWidget, QMessageBox,
    QTextEdit,
)

APP_STYLE = """
QMainWindow, QWidget#root { background: #F4F6F8; color: #182230; }
QWidget { font-family: "Segoe UI"; font-size: 10pt; }
QFrame#sidebar { background: #172B45; border: none; }
QLabel#brand { color: #FFFFFF; font-size: 15pt; font-weight: 700; padding: 8px 4px 18px 4px; }
QLabel#brand_sub { color: #B8C7D9; font-size: 8pt; padding: 0 4px 16px 4px; }
QListWidget#navigation { background: transparent; border: none; color: #D7E0EA; outline: none; }
QListWidget#navigation::item { padding: 12px; margin: 2px 0; border-radius: 5px; }
QListWidget#navigation::item:selected { background: #294766; color: #FFFFFF; font-weight: 600; }
QListWidget#navigation::item:hover { background: #203B59; }
QLabel#page_title { color: #172B45; font-size: 21pt; font-weight: 650; }
QLabel#muted { color: #687789; }
QFrame#panel, QFrame#metric { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 7px; }
QLabel#metric_value { color: #172B45; font-size: 23pt; font-weight: 650; }
QLabel#metric_label { color: #687789; font-size: 9pt; }
QPushButton { background: #1F5F99; color: #FFFFFF; border: 1px solid #1F5F99; border-radius: 5px; padding: 9px 15px; font-weight: 600; }
QPushButton:hover { background: #194D7D; }
QPushButton:disabled { background: #AAB6C2; border-color: #AAB6C2; }
QLabel#status { color: #526273; padding: 5px 10px; background: #FFFFFF; border-top: 1px solid #E1E6EC; }
QTextEdit { background: #FFFFFF; border: 1px solid #E1E6EC; border-radius: 5px; padding: 8px; color: #26394B; }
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
    def __init__(self, on_new_inspection) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(18)
        title = QLabel("Inspection overview")
        title.setObjectName("page_title")
        subtitle = QLabel("Manage local inspection workspaces and review recent activity.")
        subtitle.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)
        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.inspection_metric = MetricCard("TOTAL INSPECTIONS", "0", "Saved locally")
        self.photo_metric = MetricCard("PHOTOGRAPHS", "0", "Imported originals")
        self.storage_metric = MetricCard("LOCAL STORAGE", "Ready", "Inspection data stays on this PC")
        metrics.addWidget(self.inspection_metric)
        metrics.addWidget(self.photo_metric)
        metrics.addWidget(self.storage_metric)
        layout.addLayout(metrics)
        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 18, 20, 18)
        panel_layout.setSpacing(10)
        heading = QLabel("Start an inspection")
        heading.setStyleSheet("font-size: 13pt; font-weight: 650; color: #172B45;")
        description = QLabel("Create an inspection workspace, add panel photographs and reference documents, then review findings before generating a report.")
        description.setObjectName("muted")
        description.setWordWrap(True)
        button = QPushButton("＋  New inspection")
        button.setFixedWidth(170)
        button.clicked.connect(on_new_inspection)
        panel_layout.addWidget(heading)
        panel_layout.addWidget(description)
        panel_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(panel)
        note = QLabel("Use local OCR to read visible labels, compare extracted text with a supplied CSV/XLSX reference, and review optional component proposals. All findings need human verification.")
        note.setObjectName("muted")
        layout.addWidget(note)
        layout.addStretch(1)
        self.refresh()

    def refresh(self) -> None:
        try:
            rows = list_inspections()
            photo_count = sum(int(row.get("photo_count", 0)) for row in rows)
            self.inspection_metric.update_value(str(len(rows)), "Saved inspection workspaces")
            self.photo_metric.update_value(str(photo_count), "Imported original photographs")
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self.inspection_metric.update_value("Unavailable", "Could not read local database")
            self.photo_metric.update_value("—", str(exc))


class InspectionHistoryPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        title = QLabel("Inspection history")
        title.setObjectName("page_title")
        subtitle = QLabel("Saved inspection workspaces stored on this computer.")
        subtitle.setObjectName("muted")
        self.records = QListWidget()
        self.refresh_button = QPushButton("Refresh history")
        self.refresh_button.clicked.connect(self.refresh)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self.refresh_button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.records, 1)
        self.refresh()

    def refresh(self) -> None:
        self.records.clear()
        try:
            rows = list_inspections()
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self.records.addItem(f"Database unavailable: {exc}")
            return
        if not rows:
            self.records.addItem("No inspections saved yet.")
            return
        for row in rows:
            created = row["created_at"].replace("T", " ").replace("+00:00", " UTC")
            self.records.addItem(
                f'{row["title"]}  |  {row["photo_count"]} photo(s)  |  '
                f'{row["status"]}  |  {created}'
            )


class HardwareDiagnosticsPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)
        title = QLabel("Hardware & AI diagnostics")
        title.setObjectName("page_title")
        subtitle = QLabel("Review this computer's detected hardware and optional AI runtime support.")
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
            "This scan reports hardware information only. CPU mode is the baseline; GPU acceleration is optional. "
            "It does not benchmark GPU support, available VRAM, model speed or guarantee that the optional VLM can run.",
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
        self.comparison_output_by_image = {}
        self.component_output_by_image = {}
        self._worker = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button = None
        self._normal_button_text = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(12)
        title = QLabel("New inspection")
        title.setObjectName("page_title")
        subtitle = QLabel("Import original panel photographs, then run local OCR on a selected image.")
        subtitle.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        toolbar = QGridLayout()
        toolbar.setHorizontalSpacing(8)
        toolbar.setVerticalSpacing(8)
        self.add_button = QPushButton("＋  Add photographs")
        self.add_button.clicked.connect(self.add_photographs)
        toolbar.addWidget(self.add_button, 0, 0)
        self.ocr_button = QPushButton("Run OCR on selected image")
        self.ocr_button.clicked.connect(self.run_ocr)
        self.ocr_button.setEnabled(False)
        toolbar.addWidget(self.ocr_button, 0, 1)
        self.reference_button = QPushButton("Choose CSV/XLSX reference")
        self.reference_button.clicked.connect(self.choose_reference)
        toolbar.addWidget(self.reference_button, 0, 2)
        self.compare_button = QPushButton("Compare with reference")
        self.compare_button.clicked.connect(self.compare_reference)
        self.compare_button.setEnabled(False)
        toolbar.addWidget(self.compare_button, 1, 0)
        self.component_button = QPushButton("Run Grounding DINO component scan")
        self.component_button.clicked.connect(self.run_component_scan)
        self.component_button.setEnabled(False)
        toolbar.addWidget(self.component_button, 1, 1, 1, 2)
        self.count_label = QLabel("No photographs added")
        self.count_label.setObjectName("muted")
        toolbar.addWidget(self.count_label, 1, 3)
        layout.addLayout(toolbar)

        content = QHBoxLayout()
        self.file_list = QListWidget()
        self.file_list.setMinimumWidth(260)
        self.file_list.currentItemChanged.connect(self.show_preview)
        self.preview = QLabel("Select a photograph to preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(360, 260)
        self.preview.setStyleSheet("background: #FFFFFF; border: 1px solid #E1E6EC; color: #687789;")
        content.addWidget(self.file_list, 1)
        content.addWidget(self.preview, 2)
        layout.addLayout(content, 3)

        self.result_tabs = QTabWidget()
        self.result_tabs.setDocumentMode(True)
        self.results = QTextEdit()
        self.results.setReadOnly(True)
        self.results.setPlaceholderText("OCR output appears here. Text extraction does not verify wiring or electrical safety.")
        self.comparison_results = QTextEdit()
        self.comparison_results.setReadOnly(True)
        self.comparison_results.setPlaceholderText("Choose a CSV/XLSX reference, run OCR, then compare. Not-found labels require human review.")
        self.component_results = QTextEdit()
        self.component_results.setReadOnly(True)
        self.component_results.setPlaceholderText("Optional Grounding DINO proposals appear here when its local code, config and weights are installed.")
        self.result_tabs.addTab(self.results, "OCR results")
        self.result_tabs.addTab(self.comparison_results, "Reference comparison")
        self.result_tabs.addTab(self.component_results, "Component proposals")
        self.result_tabs.setMinimumHeight(145)
        layout.addWidget(self.result_tabs, 1)
        self.info_label = QLabel("OCR engine status is checked when OCR starts. Original photographs are never modified.")
        self.info_label.setObjectName("muted")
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
            if self._current_image_key() == image_key:
                self.results.setPlainText(result["text"] or "(No readable text detected.)")
                self.compare_button.setEnabled(self.reference_path is not None)
                self.result_tabs.setCurrentWidget(self.results)
            self.info_label.setText(
                f"OCR complete: {result['word_count']} text item(s). "
                f"Engine {result['engine_version']} at {result['engine_path']}. "
                "Review readings against the original photograph."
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
            lines = [
                f"Proposals: {len(proposals)}",
                "All Grounding DINO proposals require human confirmation.",
                "",
            ]
            for proposal in proposals:
                lines.append(
                    f"{proposal.display_name} | {proposal.confidence:.2f} | "
                    f"box=({proposal.x1:.0f}, {proposal.y1:.0f}, {proposal.x2:.0f}, {proposal.y2:.0f})"
                )
            lines.extend(["", f"Annotated review image saved: {overlay_path.name}"])
            output_text = "\n".join(lines)
            self.component_output_by_image[image_key] = output_text
            if self._current_image_key() == image_key:
                self.component_results.setPlainText(output_text)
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
            summary = report["summary"]
            lines = [
                f"Expected labels: {summary['expected_count']}",
                f"Exact matches: {summary['matched_count']}",
                f"Needs review: {summary['review_count']}",
                "",
            ]
            for row in report["results"]:
                lines.append(f"{row['status']}  |  {row['expected_label']}")
                if row["ocr_lines"]:
                    lines.append("  OCR: " + " / ".join(row["ocr_lines"]))
                lines.append("  " + row["note"])
            if report["unmatched_ocr_lines"]:
                lines.extend(["", "OCR lines not in reference:"])
                lines.extend("  - " + value for value in report["unmatched_ocr_lines"])
            lines.extend(["", f"JSON report saved: {report_path.name}"])
            comparison_text = "\n".join(lines)
            self.comparison_output_by_image[image_key] = comparison_text
            self.comparison_results.setPlainText(comparison_text)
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
        self.results.setPlainText(
            self.ocr_text_by_image.get(image_key, "No OCR result for this photograph yet.")
        )
        self.comparison_results.setPlainText(
            self.comparison_output_by_image.get(image_key, "No reference comparison for this photograph yet.")
        )
        self.component_results.setPlainText(
            self.component_output_by_image.get(image_key, "No component proposal scan for this photograph yet.")
        )
        self.compare_button.setEnabled(
            self.reference_path is not None and image_key in self.ocr_results_by_image
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.show_preview(self.file_list.currentItem())


class MainWindow(QMainWindow):
    NAV_ITEMS = [
        ("▦", "Dashboard"), ("＋", "New inspection"), ("▤", "Inspection history"),
        ("▧", "Mobile scanner"), ("⚙", "Settings"), ("ⓘ", "About"),
    ]

    def __init__(self) -> None:
        super().__init__()
        initialize_database()
        self.setWindowTitle("Panel Guard AI")
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)
        self.setStyleSheet(APP_STYLE)
        root = QWidget()
        root.setObjectName("root")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(228)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(15, 20, 15, 14)
        brand = QLabel("PANEL GUARD AI")
        brand.setObjectName("brand")
        subtitle = QLabel("ELECTRICAL PANEL INSPECTION")
        subtitle.setObjectName("brand_sub")
        side_layout.addWidget(brand)
        side_layout.addWidget(subtitle)
        self.navigation = QListWidget()
        self.navigation.setObjectName("navigation")
        for icon, label in self.NAV_ITEMS:
            item = QListWidgetItem(f"  {icon}     {label}")
            item.setData(Qt.ItemDataRole.UserRole, label)
            self.navigation.addItem(item)
        self.navigation.setCurrentRow(0)
        self.navigation.currentRowChanged.connect(self.change_page)
        side_layout.addWidget(self.navigation, 1)
        footer = QLabel("DESKTOP  •  LOCAL MODE")
        footer.setStyleSheet("color: #9FB0C3; font-size: 8pt; padding: 8px 4px;")
        side_layout.addWidget(footer)
        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage(lambda: self.navigation.setCurrentRow(1))
        self.pages.addWidget(self.dashboard_page)
        self.new_inspection_page = NewInspectionPage()
        self.pages.addWidget(self.new_inspection_page)
        self.history_page = InspectionHistoryPage()
        self.pages.addWidget(self.history_page)
        self.pages.addWidget(PlaceholderPage("Mobile scanner", "Pair the Android companion using a temporary QR code and transfer photographs over the same local Wi-Fi network. The receiver is not active yet."))
        self.hardware_page = HardwareDiagnosticsPage()
        self.pages.addWidget(self.hardware_page)
        self.pages.addWidget(PlaceholderPage("About Panel Guard AI", "An offline-first visual inspection aid. Findings require human verification and do not certify electrical safety."))
        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        status = QLabel("●  Local workspace ready     |     CPU mode available     |     Optional AI acceleration")
        status.setObjectName("status")
        self.statusBar().addWidget(status, 1)

    def change_page(self, index: int) -> None:
        if 0 <= index < self.pages.count():
            self.pages.setCurrentIndex(index)
            if index == 0:
                self.dashboard_page.refresh()
            elif index == 2:
                self.history_page.refresh()
            elif index == 4:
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
