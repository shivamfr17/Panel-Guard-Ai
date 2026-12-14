from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMessageBox, QPushButton, QSplitter, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from desktop.app.workers import TaskWorker
from desktop.app.widgets import PageHeader, SectionCard, action_button, page_margins
from desktop.services.image_store import create_inspection_folder, import_original_image
from desktop.services.sqlite_store import create_inspection, add_inspection_photo
from desktop.services.ocr_service import run_tesseract_ocr
from desktop.services.reference_compare import compare_ocr_to_reference, save_comparison_report
from desktop.services.open_vocabulary_detector import detect_open_vocabulary_components, save_proposal_overlay
from desktop.services.result_presentation import (
    render_component_result_html, render_comparison_result_html, render_ocr_result_html,
)


class NewInspectionPage(QWidget):
    """Guided workspace for importing, reading, comparing and reviewing panel photos."""

    def __init__(self) -> None:
        super().__init__()
        self.inspection_folder: Path | None = None
        self.reference_path: str | None = None
        self.ocr_results_by_image: dict[str, str] = {}
        self.ocr_text_by_image: dict[str, str] = {}
        self.ocr_html_by_image: dict[str, str] = {}
        self.comparison_output_by_image: dict[str, str] = {}
        self.component_output_by_image: dict[str, str] = {}
        self._worker: TaskWorker | None = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button: QPushButton | None = None
        self._normal_button_text = ""

        layout = QVBoxLayout(self)
        page_margins(layout, left=24, top=18, right=24, bottom=18)
        layout.addWidget(PageHeader(
            "New inspection",
            "Work through the steps below. You can run OCR, reference comparison and component suggestions separately.",
        ))

        steps_row = QHBoxLayout()
        steps_row.setSpacing(8)
        self.step_cards: list[QFrame] = []
        self.step_texts: list[QLabel] = []
        for number, title in enumerate(
            ("Add photos", "Read labels", "Compare list", "Review parts"), start=1
        ):
            card = QFrame()
            card.setObjectName("stepCard")
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            number_label = QLabel(f"{number:02d}")
            number_label.setObjectName("stepNumber")
            text = QLabel(title)
            text.setObjectName("muted")
            card_layout.addWidget(number_label)
            card_layout.addWidget(text, 1)
            self.step_cards.append(card)
            self.step_texts.append(text)
            steps_row.addWidget(card, 1)
        layout.addLayout(steps_row)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)

        photos_card = SectionCard("Photographs", "Select an image to preview it and view its analysis results.")
        count_row = QHBoxLayout()
        self.count_label = QLabel("No photographs added")
        self.count_label.setObjectName("muted")
        count_row.addWidget(self.count_label)
        count_row.addStretch(1)
        photos_card.body.addLayout(count_row)

        photo_content = QHBoxLayout()
        self.file_list = QListWidget()
        self.file_list.setMinimumWidth(150)
        self.file_list.setMaximumWidth(230)
        self.file_list.setToolTip("Choose a photograph from this inspection.")
        self.file_list.currentItemChanged.connect(self.show_preview)
        self.preview = QLabel("Add a panel photograph to see its preview here.")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setMinimumSize(260, 220)
        self.preview.setStyleSheet(
            "background: #F5F8FA; border: 1px dashed #B8C8D5; border-radius: 7px; color: #718394; padding: 12px;"
        )
        photo_content.addWidget(self.file_list, 1)
        photo_content.addWidget(self.preview, 3)
        photos_card.body.addLayout(photo_content, 1)
        splitter.addWidget(photos_card)

        actions_card = SectionCard(
            "Inspection actions",
            "Start at the top. Later steps become available when their inputs are ready.",
        )
        self.add_button = action_button("1. Add panel photographs", primary=True)
        self.add_button.clicked.connect(self.add_photographs)
        actions_card.body.addWidget(self.add_button)

        self.ocr_button = action_button("2. Read labels from photo")
        self.ocr_button.clicked.connect(self.run_ocr)
        self.ocr_button.setEnabled(False)
        actions_card.body.addWidget(self.ocr_button)
        ocr_note = QLabel("Uses your local Tesseract OCR installation.")
        ocr_note.setObjectName("muted")
        ocr_note.setWordWrap(True)
        actions_card.body.addWidget(ocr_note)

        divider1 = QFrame()
        divider1.setFrameShape(QFrame.Shape.HLine)
        divider1.setStyleSheet("color: #E3EAF0;")
        actions_card.body.addWidget(divider1)

        self.reference_button = action_button("Choose CSV / Excel reference")
        self.reference_button.clicked.connect(self.choose_reference)
        actions_card.body.addWidget(self.reference_button)
        self.reference_name_label = QLabel("No reference file selected")
        self.reference_name_label.setObjectName("muted")
        self.reference_name_label.setWordWrap(True)
        actions_card.body.addWidget(self.reference_name_label)

        self.compare_button = action_button("3. Compare labels")
        self.compare_button.clicked.connect(self.compare_reference)
        self.compare_button.setEnabled(False)
        actions_card.body.addWidget(self.compare_button)

        divider2 = QFrame()
        divider2.setFrameShape(QFrame.Shape.HLine)
        divider2.setStyleSheet("color: #E3EAF0;")
        actions_card.body.addWidget(divider2)

        self.component_button = action_button("4. Suggest component regions")
        self.component_button.clicked.connect(self.run_component_scan)
        self.component_button.setEnabled(False)
        actions_card.body.addWidget(self.component_button)
        component_note = QLabel("Uses the optional local Grounding DINO model. Suggestions require manual confirmation.")
        component_note.setObjectName("muted")
        component_note.setWordWrap(True)
        actions_card.body.addWidget(component_note)
        actions_card.body.addStretch(1)

        self.new_workspace_button = QPushButton("Start a different inspection")
        self.new_workspace_button.setObjectName("quietButton")
        self.new_workspace_button.clicked.connect(self.start_new_workspace)
        actions_card.body.addWidget(self.new_workspace_button)

        splitter.addWidget(actions_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([680, 360])
        layout.addWidget(splitter, 3)

        results_card = SectionCard(
            "Results and review",
            "Choose a tab to read the output for the currently selected photograph.",
        )
        self.result_tabs = QTabWidget()
        self.result_tabs.setDocumentMode(True)
        self.results = QTextEdit()
        self.results.setReadOnly(True)
        self.results.setPlaceholderText("No OCR result yet. Select a photograph and choose “Read labels from photo”.")
        self.comparison_results = QTextEdit()
        self.comparison_results.setReadOnly(True)
        self.comparison_results.setPlaceholderText("Choose a CSV or Excel reference and run OCR before comparing.")
        self.component_results = QTextEdit()
        self.component_results.setReadOnly(True)
        self.component_results.setPlaceholderText("Component suggestions will appear here when the optional local model is installed.")
        self.result_tabs.addTab(self.results, "Text read")
        self.result_tabs.addTab(self.comparison_results, "Reference check")
        self.result_tabs.addTab(self.component_results, "Component suggestions")
        self.result_tabs.setMinimumHeight(170)
        results_card.body.addWidget(self.result_tabs)
        layout.addWidget(results_card, 2)

        self.info_label = QLabel(
            "Ready. Add photographs to create a local inspection workspace. Original images are never overwritten."
        )
        self.info_label.setObjectName("hintBox")
        self.info_label.setWordWrap(True)
        layout.addWidget(self.info_label)
        self._update_steps()

    def add_photographs(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select electrical panel photographs",
            "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp)",
        )
        if not paths:
            return

        if self.inspection_folder is None:
            folder = create_inspection_folder()
            try:
                create_inspection(
                    folder.name,
                    str(folder),
                    title=f"Inspection {folder.name[-6:]}",
                )
            except sqlite3.Error as exc:
                QMessageBox.critical(
                    self,
                    "Could not create inspection",
                    f"The local workspace could not be created.\n\n{exc}",
                )
                return
            self.inspection_folder = folder

        imported, errors = 0, []
        for source in paths:
            try:
                saved = import_original_image(source, self.inspection_folder / "originals")
                add_inspection_photo(self.inspection_folder.name, str(saved))
                item = QListWidgetItem(saved.name)
                item.setData(Qt.ItemDataRole.UserRole, str(saved))
                self.file_list.addItem(item)
                imported += 1
            except (OSError, ValueError, sqlite3.Error) as exc:
                errors.append(f"{Path(source).name}: {exc}")

        self.count_label.setText(f"{self.file_list.count()} photograph(s) added")
        if self.file_list.count() and self.file_list.currentRow() < 0:
            self.file_list.setCurrentRow(0)
        self._update_controls()
        self._update_steps()
        if errors:
            QMessageBox.warning(
                self,
                "Some photographs were not imported",
                "\n".join(errors[:8]),
            )
        elif imported:
            self.info_label.setText(
                f"Imported {imported} original photograph(s). Next, select an image and read its labels."
            )

    def _start_background_task(
        self, task, busy_button, busy_text, normal_text, on_success, on_failure
    ) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        for widget in (
            self.add_button, self.ocr_button, self.reference_button,
            self.compare_button, self.component_button, self.file_list,
            self.new_workspace_button,
        ):
            widget.setEnabled(False)
        busy_button.setText(busy_text)
        self.info_label.setText("Working locally… The window will remain responsive.")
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
        if self._busy_button is not None:
            self._busy_button.setText(self._normal_button_text)
        self._worker = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button = None
        self._update_controls()

    def _update_controls(self) -> None:
        has_photos = self.file_list.count() > 0
        current_key = self._current_image_key()
        self.add_button.setEnabled(True)
        self.file_list.setEnabled(True)
        self.reference_button.setEnabled(True)
        self.ocr_button.setEnabled(has_photos)
        self.component_button.setEnabled(has_photos)
        self.compare_button.setEnabled(
            self.reference_path is not None and current_key in self.ocr_results_by_image
        )
        self.new_workspace_button.setEnabled(True)

    def run_ocr(self) -> None:
        image_key = self._current_image_key()
        if not image_key or self.inspection_folder is None:
            return
        output_dir = self.inspection_folder / "results"

        def on_success(result):
            self.ocr_results_by_image[image_key] = result["json_path"]
            self.ocr_text_by_image[image_key] = result["text"]
            self.ocr_html_by_image[image_key] = render_ocr_result_html(result)
            if self._current_image_key() == image_key:
                self.results.setHtml(self.ocr_html_by_image[image_key])
                self.compare_button.setEnabled(self.reference_path is not None)
                self.result_tabs.setCurrentWidget(self.results)
            self._update_steps()
            self.info_label.setText(
                f"Text reading complete. OCR found {result['word_count']} word(s). "
                "Check important labels against the original photograph."
            )

        def on_failure(message):
            self.results.setPlainText(message)
            QMessageBox.warning(self, "Text reading failed", message)
            self.info_label.setText("OCR did not complete. Check AI readiness for the Tesseract setup status.")

        self._start_background_task(
            lambda: run_tesseract_ocr(image_key, output_dir),
            self.ocr_button,
            "Reading labels…",
            "2. Read labels from photo",
            on_success,
            on_failure,
        )

    def choose_reference(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Choose a reference label list",
            "",
            "Reference files (*.csv *.xlsx)",
        )
        if not path:
            return
        self.reference_path = path
        self.comparison_output_by_image.clear()
        self.reference_name_label.setText(Path(path).name)
        self._update_controls()
        self._update_steps()
        self.info_label.setText("Reference selected. Read labels from a photograph, then choose Compare labels.")
        self.comparison_results.setPlainText(
            "Reference selected. Run OCR on the current photograph, then compare the extracted text."
        )

    def compare_reference(self) -> None:
        image_key = self._current_image_key()
        if not image_key or self.reference_path is None or self.inspection_folder is None:
            return
        ocr_json = self.ocr_results_by_image.get(image_key)
        if ocr_json is None:
            QMessageBox.information(
                self, "Read labels first",
                "Run text reading on the selected photograph before comparing it with the reference.",
            )
            return
        output_dir = self.inspection_folder / "results"

        def task():
            report = compare_ocr_to_reference(ocr_json, self.reference_path)
            report_path = save_comparison_report(report, output_dir)
            return report, report_path

        def on_success(result):
            report, report_path = result
            html = render_comparison_result_html(report, report_path)
            self.comparison_output_by_image[image_key] = html
            if self._current_image_key() == image_key:
                self.comparison_results.setHtml(html)
                self.result_tabs.setCurrentWidget(self.comparison_results)
            self._update_steps()
            self.info_label.setText(
                "Reference check complete. A label not found in OCR must still be checked on the photograph."
            )

        def on_failure(message):
            self.comparison_results.setPlainText(message)
            QMessageBox.warning(self, "Reference check failed", message)

        self._start_background_task(
            task,
            self.compare_button,
            "Comparing labels…",
            "3. Compare labels",
            on_success,
            on_failure,
        )

    def run_component_scan(self) -> None:
        image_key = self._current_image_key()
        if not image_key or self.inspection_folder is None:
            return
        output_dir = self.inspection_folder / "results"

        def task():
            proposals = detect_open_vocabulary_components(image_key)
            overlay_path = save_proposal_overlay(image_key, proposals, output_dir)
            return proposals, overlay_path

        def on_success(result):
            proposals, overlay_path = result
            html = render_component_result_html(proposals, overlay_path)
            self.component_output_by_image[image_key] = html
            if self._current_image_key() == image_key:
                self.component_results.setHtml(html)
                self.show_preview(self.file_list.currentItem())
                self.result_tabs.setCurrentWidget(self.component_results)
            self._update_steps()
            self.info_label.setText(
                f"The model suggested {len(proposals)} region(s). Confirm every suggestion on the original image."
            )

        def on_failure(message):
            self.component_results.setPlainText(message)
            QMessageBox.warning(self, "Component suggestions unavailable", message)
            self.info_label.setText(
                "The optional component model is not ready or could not run. Check AI readiness for details."
            )

        self._start_background_task(
            task,
            self.component_button,
            "Reviewing components…",
            "4. Suggest component regions",
            on_success,
            on_failure,
        )

    def start_new_workspace(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        if self.inspection_folder is not None:
            answer = QMessageBox.question(
                self,
                "Start a different inspection?",
                "The current inspection is already saved in local history. Start a fresh workspace?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.inspection_folder = None
        self.reference_path = None
        self.ocr_results_by_image.clear()
        self.ocr_text_by_image.clear()
        self.ocr_html_by_image.clear()
        self.comparison_output_by_image.clear()
        self.component_output_by_image.clear()
        self.file_list.clear()
        self.preview.setPixmap(QPixmap())
        self.preview.setText("Add a panel photograph to see its preview here.")
        self.results.clear()
        self.comparison_results.clear()
        self.component_results.clear()
        self.reference_name_label.setText("No reference file selected")
        self.count_label.setText("No photographs added")
        self.info_label.setText("New workspace ready. Add photographs to begin.")
        self._update_controls()
        self._update_steps()

    def _current_image_key(self) -> str | None:
        current = self.file_list.currentItem()
        return current.data(Qt.ItemDataRole.UserRole) if current else None

    def show_preview(self, current, previous=None) -> None:
        if current is None:
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Add a panel photograph to see its preview here.")
            self.results.clear()
            self.comparison_results.clear()
            self.component_results.clear()
            self._update_controls()
            return

        image_key = current.data(Qt.ItemDataRole.UserRole)
        pixmap = QPixmap(image_key)
        if pixmap.isNull():
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Preview unavailable")
        else:
            self.preview.setPixmap(pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ))
        self.results.setHtml(self.ocr_html_by_image.get(
            image_key,
            "<html><body><p>No text has been read from this photograph yet.</p></body></html>",
        ))
        self.comparison_results.setHtml(self.comparison_output_by_image.get(
            image_key,
            "<html><body><p>No reference check is available for this photograph yet.</p></body></html>",
        ))
        self.component_results.setHtml(self.component_output_by_image.get(
            image_key,
            "<html><body><p>No component suggestions are available for this photograph yet.</p></body></html>",
        ))
        self._update_controls()

    def _update_steps(self) -> None:
        has_photos = self.file_list.count() > 0
        has_ocr = bool(self.ocr_results_by_image)
        has_comparison = bool(self.comparison_output_by_image)
        has_components = bool(self.component_output_by_image)
        complete = (has_photos, has_ocr, has_comparison, has_components)
        for card, text, done in zip(self.step_cards, self.step_texts, complete):
            card.setProperty("complete", done)
            card.style().unpolish(card)
            card.style().polish(card)
            text.setText(("✓  " if done else "") + text.text().lstrip("✓  "))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        current = self.file_list.currentItem()
        if current is not None:
            self.show_preview(current)
