from __future__ import annotations

import csv
import json
import re
import sqlite3
import sys
from functools import lru_cache
from html import escape
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QObject, QRectF, QSize, QUrl, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QImageReader, QColor, QDesktopServices, QFont, QIcon, QPainter, QPen, QPixmap, QTransform
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QMenu,
    QToolButton,
    QListView,
    QGridLayout,
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QFileDialog,
    QInputDialog,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QSplitter,
    QSlider,
    QStackedWidget,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from desktop.services.image_store import create_inspection_folder, import_original_image
from desktop.services.reference_document import import_reference_document, load_reference_document
from desktop.services.sqlite_store import (
    initialize_database,
    create_inspection,
    add_inspection_photo,
    list_inspections,
    list_inspection_photos,
    update_inspection_title,
    list_qc_finding_reviews,
    save_qc_finding_review,
    list_vision_observation_reviews,
    save_vision_observation_review,
)
from desktop.services.hardware_info import get_hardware_report
from desktop.services.runtime_check import run_ai_runtime_checks
from desktop.app.marked_preview import LEGENDS, MarkedPreview, comparison_note
from desktop.services.component_pipeline import panel_weights, scan_components, scan_defects
from desktop.services.cable_defect_detector import configured_model_path as configured_defect_model_path
from desktop.services.inspection_verdict import build_verdict, verdict_text
from desktop.services.ocr_service import plausible_label, run_tesseract_ocr
from desktop.services.comparison_overlay import create_comparison_overlay
from desktop.services.batch_processing import run_batch_ocr, run_batch_inspection
from desktop.services.reference_compare import (
    compare_ocr_to_reference, save_comparison_report, load_reference_labels,
)
from desktop.services.result_presentation import (
    STYLES as RESULT_HTML_STYLES,
    render_component_result_html,
    render_comparison_result_html,
    render_ocr_result_html,
)
from desktop.services.inspection_reports import (
    build_inspection_report,
    export_inspection_json,
    export_inspection_pdf,
    safe_report_stem,
    save_component_suggestions,
)
from desktop.services.qc_review import (
    apply_qc_review_decisions,
    build_qc_review,
    load_qc_review,
    qc_review_file_path,
    save_qc_review,
)
from desktop.services.vision_review import (
    apply_vision_review_decisions,
    load_vision_review,
    render_vision_review_html,
    run_vision_review,
    vision_review_file_path,
)
from desktop.services.backup_restore import create_backup, restore_backup
from desktop.services.mobile_transfer import MobileTransferServer, discover_lan_addresses


@lru_cache(maxsize=96)
def icon_pixmap(name: str, size: int = 20, *, artwork: bool = False) -> QPixmap:
    """Render a bundled SVG icon once and reuse its crisp transparent pixmap."""
    if not name or "/" in name or "\\" in name:
        raise ValueError(f"Invalid icon name: {name!r}")
    if getattr(sys, "frozen", False):
        resource_root = Path(sys._MEIPASS)
    else:
        resource_root = Path(__file__).resolve().parents[2]
    directory = resource_root / "desktop" / "resources" / "icons"
    if artwork:
        directory = directory / "art"
    icon_path = directory / f"{name}.svg"
    if not icon_path.is_file():
        raise FileNotFoundError(f"Bundled interface icon is missing: {icon_path}")

    renderer = QSvgRenderer(QByteArray(icon_path.read_bytes()))
    if not renderer.isValid():
        raise ValueError(f"Invalid SVG interface icon: {icon_path}")

    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    # SVG brand assets often omit intrinsic width/height and rely on viewBox.
    # Render explicitly into the target square so Qt uses the SVG viewBox rather
    # than a missing/default intrinsic size (which produced tiny/blank logos).
    renderer.setAspectRatioMode(Qt.AspectRatioMode.KeepAspectRatio)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return pixmap


def illustration(name: str, size: int) -> QIcon:
    """Supply native and high-DPI images without applying a monochrome tint."""
    image = QIcon(icon_pixmap(name, size, artwork=True))
    image.addPixmap(icon_pixmap(name, size * 2, artwork=True))
    return image


def app_icon(name: str, size: int = 20) -> QIcon:
    return QIcon(icon_pixmap(name, size))


def tinted_icon(name: str, size: int, color: str | None = None) -> QIcon:
    pixmap = icon_pixmap(name, size)
    if color:
        # Never recolour the shared cached SVG pixmap used by other controls.
        pixmap = pixmap.copy()
        painter = QPainter(pixmap)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
        painter.fillRect(pixmap.rect(), QColor(color))
        painter.end()
    return QIcon(pixmap)


def set_button_icon(
    button: QPushButton, name: str, size: int = 18, color: str | None = None
) -> None:
    button.setIcon(tinted_icon(name, size, color))
    button.setIconSize(QSize(size, size))


APP_STYLE = """
QMainWindow, QWidget#root { background: #F1F5F9; color: #111827; }
QWidget { background-color: #F1F5F9; color: #111827; font-family: "Segoe UI", Arial, sans-serif; font-size: 10pt; }
QLabel { background: transparent; }
QScrollArea#workspace_scroll_area { background: #F1F5F9; border: none; }
QScrollArea#workspace_scroll_area > QWidget > QWidget { background: #F1F5F9; }
QFrame#navigation_rail { background: #102A35; border-right: 1px solid #1E293B; }
QFrame#topbar { background: #FFFFFF; border-bottom: 1px solid #CBD5E1; }
QFrame#brand_mark { background: #0F172A; border: none; border-radius: 5px; }
QLabel#brand_initials { color: #FFFFFF; font-size: 13pt; font-weight: 800; }
QLabel#brand { color: #0F172A; font-size: 10.5pt; font-weight: 650; }
QLabel#brand_sub { color: #64748B; font-size: 8pt; letter-spacing: 0.7px; }
QLabel#topbar_title { color: #475569; font-size: 9pt; font-weight: 650; }
QLabel#topbar_hint { color: #64748B; font-size: 9pt; }
QPushButton#topbar_icon { background: transparent; color: #334155; border: none; border-radius: 4px; padding: 4px; min-width: 30px; min-height: 30px; font-size: 14pt; }
QPushButton#topbar_icon:hover { background: #F1F5F9; }
QLineEdit#global_search { background: #F8FAFC; color: #0F172A; border: 1px solid #CBD5E1; border-radius: 5px; padding: 7px 10px; min-height: 26px; font-size: 9.5pt; }
QLineEdit#global_search:focus { border: 1px solid #64748B; background: #FFFFFF; }
QPushButton#nav_icon_button { background: transparent; color: #CBD5E1; border: 1px solid transparent; border-radius: 5px; text-align: center; padding: 0; min-width: 0; min-height: 0; font-size: 9.5pt; }
QPushButton#nav_icon_button:hover { background: #1E293B; color: #FFFFFF; }
QPushButton#nav_icon_button:checked { background: #134E4A; color: #FFFFFF; border-left: 3px solid #2DD4BF; }
QPushButton#nav_text_button { background: transparent; color: #CBD5E1; border: 1px solid transparent; border-radius: 5px; text-align: left; padding: 8px 12px; min-height: 34px; font-size: 9pt; }
QPushButton#nav_text_button:hover { background: #1E293B; color: #FFFFFF; }
QPushButton#nav_text_button:checked { background: #134E4A; color: #FFFFFF; border-left: 3px solid #2DD4BF; }
QLabel#nav_section { color: #94A3B8; font-size: 8pt; font-weight: 700; padding: 12px 5px 5px; }
QFrame#rail_separator { background: #334155; border: none; max-height: 1px; }
QLabel#side_note { color: #CBD5E1; background: #1E293B; border: 1px solid #334155; border-radius: 5px; padding: 8px; font-size: 8pt; }
QLabel#page_title { color: #0F172A; font-size: 23pt; font-weight: 700; }
QLabel#page_subtitle { color: #64748B; font-size: 9.5pt; }
QLabel#muted { color: #64748B; }
QLabel#section_title { color: #1E293B; font-size: 11.5pt; font-weight: 700; }
QLabel#metric_label { color: #64748B; font-size: 8.5pt; font-weight: 700; }
QLabel#metric_value { color: #0F172A; font-size: 20pt; font-weight: 700; }
QLabel#metric_note { color: #64748B; font-size: 8.5pt; }
QFrame#panel, QFrame#metric, QFrame#surface, QFrame#tool_panel, QFrame#settings_card { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 5px; }
QFrame#panel_header { background: transparent; border: none; border-bottom: 1px solid #E2E8F0; }
QLabel#panel_heading { color: #1E293B; font-size: 10.5pt; font-weight: 700; }
QLabel#panel_hint { color: #64748B; font-size: 8.5pt; }
QPushButton { background: #FFFFFF; color: #334155; border: 1px solid #CBD5E1; border-radius: 5px; padding: 7px 11px; min-height: 28px; font-size: 9.5pt; font-weight: 650; }
QPushButton:hover { background: #F8FAFC; border-color: #94A3B8; }
QPushButton#primary { background: #0D9488; color: #FFFFFF; border: 1px solid #0D9488; }
QPushButton#primary:hover { background: #0F766E; border-color: #0F766E; }
QPushButton:disabled { background: #E2E8F0; border-color: #CBD5E1; color: #94A3B8; }
QPushButton#secondary { background: #FFFFFF; color: #334155; border: 1px solid #CBD5E1; }
QPushButton#secondary:hover { background: #F8FAFC; border-color: #94A3B8; }
QPushButton#secondary:checked { background: #E2E8F0; color: #0F172A; border-color: #94A3B8; }
QPushButton#subtle { background: #F8FAFC; color: #334155; border: 1px solid #CBD5E1; }
QPushButton#subtle:hover { background: #E2E8F0; }
QLabel#preview_frame { background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 4px; color: #64748B; }
QListWidget, QTableWidget, QLineEdit, QComboBox { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 6px; color: #0F172A; font-size: 9.5pt; selection-background-color: #E2E8F0; selection-color: #0F172A; }
QListWidget::item { padding: 7px; border-radius: 3px; }
QListWidget::item:selected { background: #E2E8F0; color: #0F172A; }
QHeaderView::section { background: #E2E8F0; color: #334155; border: none; border-bottom: 1px solid #CBD5E1; padding: 8px; font-size: 8.5pt; font-weight: 700; }
QTableWidget { gridline-color: #E2E8F0; alternate-background-color: #F8FAFC; }
QTableWidget::item { padding: 6px 5px; }
QTextEdit { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 8px; color: #0F172A; font-size: 9.5pt; }
QTabWidget::pane { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; }
QTabBar::tab { background: #E2E8F0; color: #475569; padding: 8px 12px; margin-right: 2px; border: 1px solid #CBD5E1; border-bottom: none; border-top-left-radius: 4px; border-top-right-radius: 4px; font-size: 8.5pt; }
QTabBar::tab:selected { background: #FFFFFF; color: #0F172A; font-weight: 700; }
QLabel#status { color: #334155; padding: 6px 10px; background: #FFFFFF; border-top: 1px solid #CBD5E1; font-size: 8pt; }
QLabel#status_dot { color: #64748B; font-weight: 800; }
QFrame#telemetry_strip { background: #FFFFFF; border-top: 1px solid #CBD5E1; }
QStatusBar { background: #FFFFFF; border: none; }
QLabel#mono { font-family: "Cascadia Mono", "Consolas", monospace; font-size: 8.5pt; }
QLabel#status_ready { color: #166534; background: #DCFCE7; border: 1px solid #86EFAC; border-radius: 4px; padding: 3px 7px; font-size: 8pt; font-weight: 700; }
QLabel#status_warning { color: #92400E; background: #FEF3C7; border: 1px solid #FCD34D; border-radius: 4px; padding: 3px 7px; font-size: 8pt; font-weight: 700; }
QLabel#status_error { color: #991B1B; background: #FEE2E2; border: 1px solid #FCA5A5; border-radius: 4px; padding: 3px 7px; font-size: 8pt; font-weight: 700; }
QLabel#status_neutral { color: #475569; background: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 4px; padding: 3px 7px; font-size: 8pt; font-weight: 700; }
QLineEdit { min-height: 28px; }
QSplitter::handle { background: #E2E8F0; width: 4px; }
QSplitter::handle:hover { background: #94A3B8; }
QScrollBar:vertical { background: #F1F5F9; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #CBD5E1; min-height: 28px; border-radius: 4px; }
QScrollBar:horizontal { background: #F1F5F9; height: 10px; margin: 0; }
QScrollBar::handle:horizontal { background: #CBD5E1; min-width: 28px; border-radius: 4px; }
QProgressBar { background: #E2E8F0; color: #334155; border: 1px solid #CBD5E1; border-radius: 5px; min-height: 14px; text-align: center; font-size: 8.5pt; }
QProgressBar::chunk { background: #0D9488; border-radius: 4px; }
QFrame#workflow_card { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 8px; }
QWidget#workflow_page { background: #FFFFFF; }
QLabel#workflow_meta { color: #475569; font-size: 8.5pt; font-weight: 650; }
"""


def status_pill(text: str, tone: str = "neutral") -> QLabel:
    """Create a compact semantic status badge; tone must be ready, warning, error or neutral."""
    label = QLabel(text.upper())
    label.setObjectName({
        "ready": "status_ready",
        "warning": "status_warning",
        "error": "status_error",
    }.get(tone, "status_neutral"))
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return label


def status_tone(value: str) -> str:
    normalized = str(value or "").strip().upper().replace(" ", "_")
    if any(token in normalized for token in ("ERROR", "FAILED", "DEFECT", "INITIALIZATION_FAILED")):
        return "error"
    if any(token in normalized for token in ("REVIEW", "IN_PROGRESS", "WARNING", "INCOMPLETE", "NOT_READY", "NOT_INSTALLED", "NOT_DETECTED", "NOT_RUNNING", "MISSING", "OPTIONAL")):
        return "warning"
    if any(token in normalized for token in ("READY", "COMPLETE", "PASS", "AVAILABLE", "CONNECTED", "DETECTED")):
        return "ready"
    return "neutral"


def update_status_pill(pill: QLabel, text: str, tone: str | None = None) -> None:
    selected = tone or status_tone(text)
    pill.setText(text.upper())
    pill.setObjectName({
        "ready": "status_ready",
        "warning": "status_warning",
        "error": "status_error",
    }.get(selected, "status_neutral"))
    pill.style().unpolish(pill)
    pill.style().polish(pill)


class RuntimeStatusCard(QFrame):
    """Small status tile used by the hardware and runtime configuration grid."""

    def __init__(self, title: str, detail: str = "Not checked") -> None:
        super().__init__()
        self.setObjectName("settings_card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(5)
        header = QHBoxLayout()
        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("metric_label")
        header.addWidget(self.title_label, 1)
        self.badge = status_pill("NOT CHECKED", "neutral")
        header.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignRight)
        layout.addLayout(header)
        self.detail_label = QLabel(detail)
        self.detail_label.setWordWrap(True)
        self.detail_label.setObjectName("mono")
        layout.addWidget(self.detail_label)

    def set_state(self, status: str, detail: str, tone: str | None = None) -> None:
        selected_tone = tone or status_tone(status)
        self.badge.setText(str(status).upper())
        self.badge.setObjectName({
            "ready": "status_ready",
            "warning": "status_warning",
            "error": "status_error",
        }.get(selected_tone, "status_neutral"))
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        self.detail_label.setText(detail)


class PreventControlWheelZoom(QObject):
    """Prevent accidental Ctrl+wheel font zoom; normal wheel scrolling is unchanged."""

    def eventFilter(self, watched, event) -> bool:
        if (
            event.type() == QEvent.Type.Wheel
            and event.modifiers() & Qt.KeyboardModifier.ControlModifier
            and not watched.property("photoZoom")
        ):
            event.accept()
            return True
        return super().eventFilter(watched, event)


class TaskWorker(QThread):
    """Run slow local operations without blocking the Qt interface."""

    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(str, int, int, str)

    def __init__(self, task, parent=None, *, pass_progress: bool = False) -> None:
        super().__init__(parent)
        self.task = task
        self.pass_progress = pass_progress

    def run(self) -> None:
        try:
            result = self.task(self.progress.emit) if self.pass_progress else self.task()
            self.succeeded.emit(result)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


def make_panel(title: str, hint: str = "") -> tuple[QFrame, QVBoxLayout]:
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(14, 13, 14, 14)
    layout.setSpacing(10)
    header = QFrame()
    header.setObjectName("panel_header")
    header_layout = QVBoxLayout(header)
    header_layout.setContentsMargins(0, 0, 0, 8)
    header_layout.setSpacing(2)
    heading = QLabel(title)
    heading.setObjectName("panel_heading")
    header_layout.addWidget(heading)
    if hint:
        hint_label = QLabel(hint)
        hint_label.setObjectName("panel_hint")
        hint_label.setWordWrap(True)
        header_layout.addWidget(hint_label)
    layout.addWidget(header)
    return panel, layout


class MetricCard(QFrame):
    def __init__(self, label: str, value: str, note: str, on_click=None) -> None:
        super().__init__()
        self.setObjectName("metric")
        self._on_click = on_click
        if callable(on_click):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.setToolTip("Open related work")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 12, 15, 12)
        layout.setSpacing(4)
        heading = QLabel(label.upper())
        heading.setObjectName("metric_label")
        heading.setWordWrap(True)
        self.value_label = QLabel(value)
        self.value_label.setObjectName("metric_value")
        self.value_label.setWordWrap(True)
        self.value_label.setMinimumWidth(0)
        self.note_label = QLabel(note)
        self.note_label.setObjectName("metric_note")
        self.note_label.setWordWrap(True)
        self.note_label.setMinimumWidth(0)
        layout.addWidget(heading)
        layout.addWidget(self.value_label)
        layout.addWidget(self.note_label)
        if callable(on_click):
            for child in (heading, self.value_label, self.note_label):
                child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def update_value(self, value: str, note: str) -> None:
        self.value_label.setText(value)
        self.note_label.setText(note)

    def mousePressEvent(self, event) -> None:
        if callable(self._on_click) and event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
        super().mousePressEvent(event)


class DashboardPage(QWidget):
    """Operations dashboard with actionable metrics and a compact work queue."""

    tool_requested = Signal(str)

    def __init__(
        self, on_new_inspection, on_history, on_open_inspection=None, on_settings=None,
    ) -> None:
        super().__init__()
        self.on_new_inspection = on_new_inspection
        self.on_history = on_history
        self.on_open_inspection = on_open_inspection
        self.on_settings = on_settings

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        heading = QHBoxLayout()
        titles = QVBoxLayout()
        page_title = QLabel("Home")
        page_title.setObjectName("page_title")
        subtitle = QLabel("Start a photo inspection, resume saved work, or review your local results.")
        subtitle.setWordWrap(True)
        subtitle.setObjectName("page_subtitle")
        titles.addWidget(page_title)
        titles.addWidget(subtitle)
        heading.addLayout(titles, 1)

        self.last_refresh_label = QLabel("LOCAL DATABASE")
        self.last_refresh_label.setObjectName("mono")
        heading.addWidget(self.last_refresh_label, 0, Qt.AlignmentFlag.AlignVCenter)
        history_button = QPushButton("Inspection history")
        history_button.setIcon(illustration("archive", 22))
        history_button.setIconSize(QSize(22, 22))
        history_button.setObjectName("secondary")
        history_button.clicked.connect(on_history)
        new_button = QPushButton("New inspection")
        new_button.setObjectName("primary")
        new_button.setIcon(illustration("photos", 22))
        new_button.setIconSize(QSize(22, 22))
        new_button.clicked.connect(on_new_inspection)
        heading.addWidget(history_button)
        heading.addWidget(new_button)
        layout.addLayout(heading)

        metrics = QHBoxLayout()
        metrics.setSpacing(8)
        self.inspection_metric = MetricCard("Saved inspections", "0", "Local workspaces")
        self.photo_metric = MetricCard("Photographs", "0", "Imported originals")
        self.review_metric = MetricCard(
            "Needs review", "0", "Workspaces requiring attention", on_click=on_history
        )
        self.storage_metric = MetricCard(
            "Processing", "Local", "Offline-first", on_click=on_settings
        )
        for metric in (
            self.inspection_metric, self.photo_metric, self.review_metric, self.storage_metric
        ):
            metrics.addWidget(metric)
        layout.addLayout(metrics)

        content = QVBoxLayout()
        content.setSpacing(16)
        recent_panel, recent_layout = make_panel(
            "Recent inspections", "Open a workspace to continue inspection."
        )
        self.recent_table = QTableWidget(0, 6)
        self.recent_table.setMinimumWidth(0)
        self.recent_table.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.recent_table.setHorizontalHeaderLabels(
            ["INSPECTION", "ID", "PHOTOS", "STATUS", "LAST UPDATED", "ACTION"]
        )
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.recent_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.recent_table.setAlternatingRowColors(True)
        header = self.recent_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3, 4, 5):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.setMinimumHeight(330)
        self.recent_table.cellDoubleClicked.connect(self.open_recent_inspection)
        recent_layout.addWidget(self.recent_table, 1)
        content.addWidget(recent_panel, 3)

        status_panel, status_layout = make_panel("Quick access")
        status_top = QHBoxLayout()
        status_top.addWidget(QLabel("Open a tool in the current workspace."))
        status_top.addStretch(1)
        self.workflow_toggle = QPushButton("Show shortcuts")
        self.workflow_toggle.setObjectName("secondary")
        self.workflow_toggle.setCheckable(True)
        self.workflow_toggle.setChecked(False)
        status_top.addWidget(self.workflow_toggle)
        status_layout.addLayout(status_top)

        self.workflow_guide = QFrame()
        guide_layout = QHBoxLayout(self.workflow_guide)
        guide_layout.setContentsMargins(0, 0, 0, 0)
        guide_layout.setSpacing(10)
        self.shortcuts_by_tool = {}
        for key, text, icon in (
            ("upload", "Add photos", "photos"),
            ("preview", "Photo preview", "inspect"),
            ("reference", "Compare", "compare"),
            ("report", "Export", "report"),
        ):
            item = QToolButton()
            item.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            item.setText(text)
            item.setIcon(illustration(icon, 56))
            item.setIconSize(QSize(56, 56))
            item.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            item.setCursor(Qt.CursorShape.PointingHandCursor)
            item.setStyleSheet(
                "QToolButton{background:#f8fafc;color:#193354;border:1px solid #dae4ed;"
                "border-radius:9px;padding:9px;font-weight:600}"
                "QToolButton:hover,QToolButton:focus{background:#ccfbf1;border-color:#0f766e}"
            )
            item.clicked.connect(lambda checked=False, target=key: self.tool_requested.emit(target))
            self.shortcuts_by_tool[key] = item
            guide_layout.addWidget(item)
        self.workflow_guide.setVisible(False)
        self.workflow_toggle.toggled.connect(self.workflow_guide.setVisible)
        self.workflow_toggle.toggled.connect(
            lambda shown: self.workflow_toggle.setText("Hide shortcuts" if shown else "Show shortcuts")
        )
        status_layout.addWidget(self.workflow_guide)
        note = QLabel(
            "Photographs and reports remain on this computer. "
            "AI outputs are review prompts, not electrical-safety certification."
        )
        note.setObjectName("panel_hint")
        note.setWordWrap(True)
        status_layout.addWidget(note)
        status_layout.addStretch(1)
        content.insertWidget(0, status_panel, 0)
        layout.addLayout(content, 1)

        self.refresh()
        # Keep the live metrics and recent-inspection table visible on Home.
        self.workflow_toggle.setChecked(True)

    def open_recent_inspection(self, row_index: int, _column: int = 0) -> None:
        if not callable(self.on_open_inspection):
            return
        item = self.recent_table.item(row_index, 0)
        inspection_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if inspection_id:
            self.on_open_inspection(str(inspection_id))

    def refresh(self) -> None:
        try:
            rows = list_inspections(limit=500)
            total_photos = sum(int(row.get("photo_count", 0)) for row in rows)
            review_count = sum(
                1 for row in rows
                if "REVIEW" in str(row.get("status", "")).upper()
                or "PENDING_REVIEW" in str(row.get("status", "")).upper()
            )
            self.inspection_metric.update_value(str(len(rows)), "Local workspaces")
            self.photo_metric.update_value(str(total_photos), "Imported originals")
            self.review_metric.update_value(str(review_count), "Workspaces to inspect")
            self.storage_metric.update_value("Local", "Offline-first")
            self.last_refresh_label.setText("DATABASE  ·  CONNECTED")
            self.recent_table.setRowCount(min(8, len(rows)))
            for index, row in enumerate(rows[:8]):
                updated = str(row.get("updated_at") or row.get("created_at") or "")
                updated = updated.replace("T", " ")[:16]
                inspection_id = str(row.get("id", ""))
                title_item = QTableWidgetItem(str(row.get("title", "Untitled inspection")))
                title_item.setData(Qt.ItemDataRole.UserRole, inspection_id)
                title_item.setToolTip("Double-click to open this inspection")
                self.recent_table.setItem(index, 0, title_item)

                id_item = QTableWidgetItem(inspection_id[:8].upper())
                id_item.setData(Qt.ItemDataRole.FontRole, QFont("Cascadia Mono", 8))
                id_item.setToolTip(inspection_id)
                self.recent_table.setItem(index, 1, id_item)

                photo_item = QTableWidgetItem(str(row.get("photo_count", 0)))
                photo_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                photo_item.setData(Qt.ItemDataRole.UserRole, inspection_id)
                self.recent_table.setItem(index, 2, photo_item)

                status = str(row.get("status", "IN_PROGRESS")).replace("_", " ")
                badge = status_pill(status, status_tone(status))
                self.recent_table.setCellWidget(index, 3, badge)

                time_item = QTableWidgetItem(updated or "—")
                time_item.setData(Qt.ItemDataRole.FontRole, QFont("Cascadia Mono", 8))
                time_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.recent_table.setItem(index, 4, time_item)

                open_button = QPushButton("Open")
                open_button.setObjectName("secondary")
                open_button.setFixedHeight(28)
                open_button.clicked.connect(
                    lambda _checked=False, row_number=index: self.open_recent_inspection(row_number)
                )
                self.recent_table.setCellWidget(index, 5, open_button)

            if not rows:
                self.recent_table.setRowCount(1)
                self.recent_table.setItem(0, 0, QTableWidgetItem("No inspections saved yet"))
                for column in (1, 2, 3, 4, 5):
                    self.recent_table.setItem(0, column, QTableWidgetItem("—"))
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self.inspection_metric.update_value("—", "Database unavailable")
            self.photo_metric.update_value("—", "Could not load photos")
            self.review_metric.update_value("—", "Could not load review state")
            self.last_refresh_label.setText("DATABASE  ·  ERROR")
            self.recent_table.setRowCount(1)
            self.recent_table.setItem(0, 0, QTableWidgetItem(str(exc)))


class InspectionHistoryPage(QWidget):
    def __init__(self, on_open_inspection=None) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        title = QLabel("Inspection history")
        title.setObjectName("page_title")
        subtitle = QLabel("Search and review inspection workspaces saved on this computer.")
        subtitle.setObjectName("page_subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        top = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search inspection name, status or date…")
        self.search.addAction(
            app_icon("search", 16), QLineEdit.ActionPosition.LeadingPosition
        )
        self.search.textChanged.connect(self._apply_filter)
        top.addWidget(self.search, 1)
        self.open_button = QPushButton("Open inspection")
        set_button_icon(self.open_button, "folder-open")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.open_selected)
        top.addWidget(self.open_button)
        self.rename_button = QPushButton("Rename selected")
        set_button_icon(self.rename_button, "pencil")
        self.rename_button.setObjectName("secondary")
        self.rename_button.setEnabled(False)
        self.rename_button.setToolTip("Change the name of the selected inspection workspace.")
        self.rename_button.clicked.connect(self.rename_selected)
        top.addWidget(self.rename_button)
        self.export_pdf_button = QPushButton("Export PDF")
        set_button_icon(self.export_pdf_button, "file-text")
        self.export_pdf_button.setObjectName("secondary")
        self.export_pdf_button.setEnabled(False)
        self.export_pdf_button.setToolTip("Export the selected workspace with photographs and saved findings.")
        self.export_pdf_button.clicked.connect(lambda: self.export_selected("pdf"))
        top.addWidget(self.export_pdf_button)
        self.export_json_button = QPushButton("Export JSON")
        set_button_icon(self.export_json_button, "braces")
        self.export_json_button.setObjectName("secondary")
        self.export_json_button.setEnabled(False)
        self.export_json_button.setToolTip("Export machine-readable inspection data.")
        self.export_json_button.clicked.connect(lambda: self.export_selected("json"))
        top.addWidget(self.export_json_button)
        self.refresh_button = QPushButton("Refresh")
        set_button_icon(self.refresh_button, "refresh-cw")
        self.refresh_button.setObjectName("secondary")
        self.refresh_button.clicked.connect(self.refresh)
        top.addWidget(self.refresh_button)
        layout.addLayout(top)

        panel, panel_layout = make_panel("Saved inspections")
        self.on_open_inspection = on_open_inspection
        self.records = QTableWidget(0, 4)
        self.records.setMinimumWidth(0)
        self.records.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.records.setHorizontalHeaderLabels(["INSPECTION", "PHOTOS", "STATUS", "CREATED"])
        self.records.verticalHeader().setVisible(False)
        self.records.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.records.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.records.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.records.itemSelectionChanged.connect(self._update_rename_button)
        self.records.setAlternatingRowColors(True)
        self.records.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            self.records.horizontalHeader().setSectionResizeMode(
                column, QHeaderView.ResizeMode.ResizeToContents
            )
        panel_layout.addWidget(self.records)
        layout.addWidget(panel, 1)
        self.count_label = QLabel("0 inspections")
        self.count_label.setObjectName("muted")
        layout.addWidget(self.count_label)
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
                created or "—",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, str(row.get("id", "")))
                if column == 1:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.records.setItem(row_index, column, item)
        self._update_rename_button()
        self.count_label.setText(f"Showing {len(rows)} of {len(self._rows)} inspections")

    def _update_rename_button(self) -> None:
        selected = self.records.currentRow() >= 0
        self.open_button.setEnabled(selected and callable(self.on_open_inspection))
        self.rename_button.setEnabled(selected)
        self.export_pdf_button.setEnabled(selected)
        self.export_json_button.setEnabled(selected)

    def open_selected(self) -> None:
        row_index = self.records.currentRow()
        if row_index < 0 or not callable(self.on_open_inspection):
            return
        item = self.records.item(row_index, 0)
        inspection_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if inspection_id:
            self.on_open_inspection(str(inspection_id))

    def export_selected(self, format_name: str) -> None:
        row_index = self.records.currentRow()
        if row_index < 0:
            return
        item = self.records.item(row_index, 0)
        if item is None:
            return
        inspection_id = item.data(Qt.ItemDataRole.UserRole)
        if not inspection_id:
            return
        selected_row = next(
            (row for row in self._rows if str(row.get("id")) == str(inspection_id)),
            None,
        )
        title = str((selected_row or {}).get("title") or item.text())
        extension = ".pdf" if format_name == "pdf" else ".json"
        default_name = safe_report_stem(title) + "_report" + extension
        file_filter = "PDF report (*.pdf)" if format_name == "pdf" else "JSON report (*.json)"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export inspection report", str(Path.home() / default_name), file_filter
        )
        if not path:
            return
        try:
            report = build_inspection_report(str(inspection_id))
            output = (
                export_inspection_pdf(report, path)
                if format_name == "pdf"
                else export_inspection_json(report, path)
            )
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Report export failed", str(exc))
            return
        self.count_label.setText(f"Report exported: {output.name}")

    def rename_selected(self) -> None:
        row_index = self.records.currentRow()
        if row_index < 0:
            return
        item = self.records.item(row_index, 0)
        if item is None:
            return
        inspection_id = item.data(Qt.ItemDataRole.UserRole)
        if not inspection_id:
            return
        new_title, accepted = QInputDialog.getText(
            self,
            "Rename inspection",
            "Inspection name:",
            QLineEdit.EchoMode.Normal,
            item.text(),
        )
        if not accepted:
            return
        try:
            update_inspection_title(str(inspection_id), new_title)
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not rename inspection", str(exc))
            return
        self.refresh()
        self.count_label.setText(f"Renamed inspection to: {new_title.strip()}")


class HardwareDiagnosticsPage(QWidget):
    engine_checked = Signal(object)
    diagnostics_failed = Signal(str)
    diagnostics_updated = Signal(object, object)

    def __init__(self) -> None:
        super().__init__()
        self._worker = None
        self._backup_restore_worker = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(12)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("General configuration")
        title.setObjectName("page_title")
        subtitle = QLabel("Hardware and local runtime readiness. No cloud processing is required.")
        subtitle.setObjectName("page_subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.refresh_button = QPushButton("Refresh status")
        self.refresh_button.setObjectName("secondary")
        set_button_icon(self.refresh_button, "refresh-cw", 16)
        self.refresh_button.clicked.connect(self.refresh)
        header.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)

        # Two-by-two hardware and runtime status grid.
        self.cpu_card = RuntimeStatusCard("CPU", "Not checked")
        self.gpu_card = RuntimeStatusCard("GPU", "Not checked")
        self.ocr_card = RuntimeStatusCard("Tesseract OCR", "Not checked")
        self.ai_card = RuntimeStatusCard("Required AI models", "Runtime checks not yet run")
        self.ai_badges = {}
        ai_badge_row = QHBoxLayout()
        for key, label in (
            ("grounding", "Grounding DINO"),
            ("qwen", "Qwen3-VL"),
        ):
            badge = status_pill(f"{label} · NOT CHECKED", "neutral")
            self.ai_badges[key] = badge
            ai_badge_row.addWidget(badge)
        ai_badge_row.addStretch(1)
        self.ai_card.layout().addLayout(ai_badge_row)

        status_grid = QGridLayout()
        status_grid.setHorizontalSpacing(10)
        status_grid.setVerticalSpacing(10)
        status_grid.addWidget(self.cpu_card, 0, 0)
        status_grid.addWidget(self.gpu_card, 0, 1)
        status_grid.addWidget(self.ocr_card, 1, 0)
        status_grid.addWidget(self.ai_card, 1, 1)
        layout.addLayout(status_grid)

        storage_panel = QFrame()
        storage_panel.setObjectName("settings_card")
        storage_layout = QHBoxLayout(storage_panel)
        storage_layout.setContentsMargins(14, 12, 14, 12)
        storage_layout.setSpacing(12)
        storage_icon = QLabel()
        storage_icon.setFixedSize(28, 28)
        storage_icon.setPixmap(icon_pixmap("archive", 24))
        storage_layout.addWidget(storage_icon, 0, Qt.AlignmentFlag.AlignVCenter)
        storage_copy = QVBoxLayout()
        storage_title = QLabel("Inspection data")
        storage_title.setObjectName("panel_heading")
        storage_description = QLabel(
            "Create a portable backup or restore one into an empty app profile."
        )
        storage_description.setObjectName("panel_hint")
        storage_description.setWordWrap(True)
        self.storage_status = QLabel(
            "Backups include the local database and inspection files. Restore never overwrites existing data."
        )
        self.storage_status.setObjectName("muted")
        self.storage_status.setWordWrap(True)
        storage_copy.addWidget(storage_title)
        storage_copy.addWidget(storage_description)
        storage_copy.addWidget(self.storage_status)
        storage_actions = QHBoxLayout()
        self.backup_button = QPushButton("Create backup")
        self.backup_button.setObjectName("secondary")
        set_button_icon(self.backup_button, "archive", 16)
        self.backup_button.setToolTip("Create a checksummed backup of the database, photographs and saved results.")
        self.backup_button.clicked.connect(self._choose_backup_destination)
        self.restore_button = QPushButton("Restore backup")
        self.restore_button.setObjectName("secondary")
        set_button_icon(self.restore_button, "upload", 16)
        self.restore_button.setToolTip("Restore only into an empty app profile.")
        self.restore_button.clicked.connect(self._choose_backup_source)
        storage_actions.addWidget(self.backup_button)
        storage_actions.addWidget(self.restore_button)
        storage_layout.addLayout(storage_copy, 1)
        storage_layout.addLayout(storage_actions)
        layout.addWidget(storage_panel)

        self.update_button = QPushButton("Check for updates")
        self.update_button.setObjectName("secondary")
        set_button_icon(self.update_button, "download", 16)
        self.update_button.setToolTip("Check GitHub for compatible desktop updates")
        self.update_button.clicked.connect(self.show_updates)
        layout.addWidget(self.update_button)

        self.details_toggle = QPushButton("Show technical diagnostics  ▾")
        self.details_toggle.setObjectName("secondary")
        self.details_toggle.setCheckable(True)
        self.details_toggle.setChecked(False)
        layout.addWidget(self.details_toggle)
        self.details = QTextEdit()
        self.details.setMinimumWidth(0)
        self.details.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.details.setReadOnly(True)
        self.details.setMinimumHeight(220)
        self.details.setObjectName("mono")
        self.details.setPlainText("Select Refresh status to inspect this computer.")
        self.details.setVisible(False)
        self.details_toggle.toggled.connect(self.details.setVisible)
        layout.addWidget(self.details)
        layout.addStretch(1)

    def show_updates(self):
        from desktop.app.update_dialog import UpdateDialog
        dialog = UpdateDialog(self, TaskWorker)
        dialog.exec()
        dialog.deleteLater()

    def refresh(self) -> None:
        if (
            self._worker is not None
            or (self._backup_restore_worker is not None and self._backup_restore_worker.isRunning())
        ):
            return
        self._show_checking()
        worker = TaskWorker(
            lambda: (get_hardware_report(), run_ai_runtime_checks(self.engine_checked.emit)), self
        )
        self._worker = worker
        worker.succeeded.connect(self._show_report)
        worker.failed.connect(self._show_failure)
        worker.finished.connect(self._finish_refresh)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def follow_startup(self, scan):
        """Take ownership before the bootstrap deletes the welcome dialog."""
        scan.setParent(self)
        self._startup = scan
        self._worker = scan.worker
        self._show_checking()
        scan.progress.connect(self.engine_checked)
        scan.completed.connect(self._startup_finished)
        for check in scan.results:
            self.engine_checked.emit(check)
        if scan.worker is None:
            self._startup_finished()

    @Slot()
    def _startup_finished(self):
        scan, self._startup = self._startup, None
        if scan.report is not None:
            self._show_report(scan.report)
        else:
            self._show_failure(scan.error or "The system check did not complete.")
        self._finish_refresh()
        scan.deleteLater()

    def _show_checking(self):
        self.refresh_button.setEnabled(False)
        self.backup_button.setEnabled(False)
        self.restore_button.setEnabled(False)
        self.refresh_button.setText("Checking…")
        self.cpu_card.set_state("CHECKING", "Reading processor and memory information.", "warning")
        self.gpu_card.set_state("CHECKING", "Enumerating graphics adapters.", "warning")
        self.ocr_card.set_state("CHECKING", "Checking Tesseract and English language data.", "warning")
        self.ai_card.set_state("CHECKING", "Checking required local model runtimes.", "warning")
        for key, label in (("grounding", "Grounding DINO"), ("qwen", "Qwen3-VL")):
            update_status_pill(self.ai_badges[key], f"{label} · CHECKING", "warning")
        self.details.setPlainText(
            "Checking CPU, memory, graphics adapter, Tesseract and required AI runtimes…"
        )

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
            "RAM policy: information only; no fixed RAM gate",
            "",
            "GRAPHICS",
            f"Graphics category: {report.graphics_type}",
            *[f"- {name}" for name in gpu_lines],
            "",
            "COMPATIBILITY",
            report.execution_guidance,
            "",
            *[f"- {note}" for note in report.notes],
            "",
            "LOCAL EXECUTION",
            "Bundled models use the CPU. GPU details are informational.",
            "",
            "LOCAL RUNTIME CHECKS",
        ]
        for check in checks:
            lines.extend(["", f"{check.name}: {check.status}"])
            lines.extend(f"- {detail}" for detail in check.details)

        self.cpu_card.set_state(
            "AVAILABLE" if report.processors else "NOT DETECTED",
            f"{report.processors} logical cores  ·  {ram_text} RAM  ·  {report.operating_system}",
        )
        gpu_detail = f"{report.graphics_type}  ·  " + (
            "; ".join(report.graphics_adapters) if report.graphics_adapters
            else "No adapter found; CPU fallback remains available."
        )
        self.gpu_card.set_state(
            "DETECTED" if report.graphics_adapters else "CPU FALLBACK",
            gpu_detail,
            "ready" if report.graphics_adapters else "warning",
        )
        checks_by_name = {check.name: check for check in checks}
        tesseract = checks_by_name.get("Tesseract OCR")
        if tesseract:
            self.ocr_card.set_state(
                tesseract.status,
                " · ".join(tesseract.details[:2]) if tesseract.details else tesseract.name,
            )

        models = (
            ("grounding", "Grounding DINO", checks_by_name.get("Grounding DINO")),
            ("qwen", "Qwen3-VL", checks_by_name.get("Qwen3-VL 2B")),
        )
        ready_count = 0
        ai_details = []
        for key, label, check in models:
            if check is None:
                update_status_pill(self.ai_badges[key], f"{label} · NOT CHECKED", "neutral")
                ai_details.append(f"{label}: not checked")
                continue
            ready_count += int(bool(check.available))
            short = "READY" if check.available else (
                "ERROR" if "FAILED" in check.status or "ERROR" in check.status else "NOT READY"
            )
            update_status_pill(
                self.ai_badges[key], f"{label} · {short}",
                "ready" if check.available else status_tone(check.status),
            )
            ai_details.append(f"{label}: {check.status}")

        ai_state = f"{ready_count}/{len(models)} SETUP READY"
        self.ai_card.set_state(ai_state, "  ·  ".join(ai_details), "ready" if ready_count == len(models) else "warning")
        self.diagnostics_updated.emit(report, checks)
        self.details.setPlainText("\n".join(lines))

    @Slot(str)
    def _show_failure(self, message: str) -> None:
        self.diagnostics_failed.emit(message)
        self.cpu_card.set_state("CHECK FAILED", message, "error")
        self.gpu_card.set_state("CHECK FAILED", message, "error")
        self.ocr_card.set_state("CHECK FAILED", message, "error")
        self.ai_card.set_state("CHECK FAILED", message, "error")
        for key, label in (("grounding", "Grounding DINO"), ("qwen", "Qwen3-VL")):
            update_status_pill(self.ai_badges[key], f"{label} · CHECK FAILED", "error")
        self.details.setPlainText(f"System check could not complete:\n{message}")

    @Slot()
    def _finish_refresh(self) -> None:
        self._worker = None
        self.refresh_button.setEnabled(True)
        self.refresh_button.setText("Refresh system check")
        self.backup_button.setEnabled(True)
        self.restore_button.setEnabled(True)

    def _choose_backup_destination(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Create Panel Guard AI backup",
            str(Path.home() / "PanelGuardAI_backup.zip"),
            "Panel Guard AI backup (*.zip)",
        )
        if not path:
            return
        if not path.lower().endswith(".zip"):
            path += ".zip"
        self._start_backup_restore_task(
            lambda: create_backup(path), "backup",
        )

    def _choose_backup_source(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Restore Panel Guard AI backup", "",
            "Panel Guard AI backup (*.zip)",
        )
        if not path:
            return
        answer = QMessageBox.question(
            self,
            "Restore inspection data",
            "Restore is allowed only when this app profile is empty. "
            "Existing inspections and files will never be overwritten. Continue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._start_backup_restore_task(
            lambda: restore_backup(path), "restore",
        )

    def _start_backup_restore_task(self, task, action: str) -> None:
        if (
            (self._worker is not None and self._worker.isRunning())
            or (self._backup_restore_worker is not None and self._backup_restore_worker.isRunning())
        ):
            return
        self.backup_button.setEnabled(False)
        self.restore_button.setEnabled(False)
        self.refresh_button.setEnabled(False)
        self.storage_status.setText(
            "Creating and verifying the backup…" if action == "backup"
            else "Validating and restoring the backup…"
        )
        worker = TaskWorker(task, self)
        self._backup_restore_worker = worker
        worker.succeeded.connect(
            lambda result, selected_action=action: self._backup_restore_succeeded(
                result, selected_action
            )
        )
        worker.failed.connect(self._backup_restore_failed)
        worker.finished.connect(self._finish_backup_restore_task)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    @Slot(object)
    def _backup_restore_succeeded(self, result, action: str) -> None:
        if action == "backup":
            message = f"Backup created successfully:\n{result}"
        else:
            message = (
                "Backup restored successfully. Open Inspection history to view the restored workspaces.\n"
                f"Restored files: {result.get('restored_file_count', 0)}"
            )
        self.storage_status.setText(message.replace("\n", " · "))
        QMessageBox.information(
            self, "Backup complete" if action == "backup" else "Restore complete", message
        )

    @Slot(str)
    def _backup_restore_failed(self, message: str) -> None:
        self.storage_status.setText(f"Backup / restore failed: {message}")
        QMessageBox.warning(self, "Backup / restore failed", message)

    @Slot()
    def _finish_backup_restore_task(self) -> None:
        self._backup_restore_worker = None
        self.backup_button.setEnabled(True)
        self.restore_button.setEnabled(True)
        self.refresh_button.setEnabled(True)


class AboutPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)
        title = QLabel("About Panel Guard AI")
        title.setObjectName("page_title")
        subtitle = QLabel("Offline-first visual inspection for electrical control panels.")
        subtitle.setObjectName("page_subtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        purpose, purpose_layout = make_panel("What the application does")
        purpose_text = QLabel(
            "Panel Guard AI organizes panel photographs, reads visible labels, compares "
            "extracted text with a supplied reference list and can show component "
            "suggestions. Original photographs are preserved and review outputs are saved locally."
        )
        purpose_text.setWordWrap(True)
        purpose_text.setObjectName("muted")
        purpose_layout.addWidget(purpose_text)
        layout.addWidget(purpose)

        safety, safety_layout = make_panel("Safety and review")
        safety_text = QLabel(
            "This application is an inspection aid, not electrical safety certification. "
            "A photograph or model result cannot establish electrical continuity, terminal "
            "torque, live/dead state or safe wiring. A qualified person must verify every important finding."
        )
        safety_text.setWordWrap(True)
        safety_text.setObjectName("muted")
        safety_layout.addWidget(safety_text)
        layout.addWidget(safety)
        layout.addStretch(1)


class LabelLocator(QWidget):
    """Show a selected OCR box at its actual position in the source photo."""

    def __init__(self):
        super().__init__()
        self.photo = QPixmap()
        self.region = None
        self.setMinimumSize(150, 90)
        self.setAccessibleName("Location of the selected label")

    def set_photo(self, image=None):
        self.region = None
        self.photo = QPixmap() if image is None else QPixmap.fromImage(image.scaled(
            1440, 1080, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
        ))
        self.update()

    regionClicked = Signal(float, float)

    def _photo_frame(self):
        size = self.photo.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                       size.width(), size.height())

    def mousePressEvent(self, event):
        if not self.photo.isNull() and event.button() == Qt.MouseButton.LeftButton:
            frame = self._photo_frame()
            point = event.position()
            if not frame.isEmpty() and frame.contains(point):
                self.regionClicked.emit((point.x() - frame.x()) / frame.width(),
                                        (point.y() - frame.y()) / frame.height())
                return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#102b39"))
        if self.photo.isNull():
            return
        frame = self._photo_frame()
        painter.drawPixmap(frame, self.photo, QRectF(self.photo.rect()))
        if self.region:
            x, y, w, h = self.region
            box = QRectF(frame.x() + x * frame.width(), frame.y() + y * frame.height(),
                         w * frame.width(), h * frame.height()).adjusted(-3, -3, 3, 3)
            painter.fillRect(frame, QColor(7, 27, 44, 86))
            painter.save()
            painter.setClipRect(box)
            painter.drawPixmap(frame, self.photo, QRectF(self.photo.rect()))
            painter.restore()
            for color, width in (("#102b39", 5), ("#ffcd48", 3)):
                painter.setPen(QPen(QColor(color), width))
                painter.drawRect(box)


class NewInspectionPage(QWidget):
    mobile_photo_received = Signal(str, str)
    homeRequested = Signal()
    toolChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.inspection_folder = None
        self.current_inspection_title = ""
        self.reference_path = None
        self.reference_photo_path = None
        self._pending_reference_source = None
        self.active_inspection_id = None
        self.ocr_results_by_image = {}
        self.ocr_text_by_image = {}
        self._tool_history = []
        self._current_tool = None
        self.ocr_html_by_image = {}
        self.comparison_output_by_image = {}
        self.comparison_payload_by_image = {}
        self.component_output_by_image = {}
        self.component_overlay_by_image = {}
        self.component_count_by_image = {}
        self.proposals_by_image = {}
        self.result_overlay_mode_by_image = {}
        self.vision_review_html_by_image = {}
        self.vision_review_payload_by_image = {}
        self.qc_review_payload_by_image = {}
        self._worker = None
        self._worker_success_callback = None
        self._worker_failure_callback = None
        self._busy_button = None
        self._normal_button_text = ""
        self.preview_mode = "marked"
        self._preview_image_key = None
        self.preview_zoom = 1.0
        self.preview_rotation = 0
        self.result_zoom = 1.0
        self.result_rotation = 0
        self.wire_preview_zoom = 1.0
        self.wire_preview_rotation = 0
        self._mobile_receiver = None
        self._phone_dialog = None
        self._mobile_queue = []
        self._photo_cache = None
        self.mobile_photo_received.connect(self._register_mobile_photo)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 14)
        root.setSpacing(10)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        title = QLabel("Panel inspection workspace")
        title.setObjectName("page_title")
        subtitle = QLabel("Upload panel photographs, inspect visible findings, compare approved references and export a report.")
        subtitle.setObjectName("page_subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        self.session_label = QLabel("READY FOR PHOTOS")
        self.session_label.setStyleSheet(
            "color: #A9D76A; background: #27351E; border: 1px solid #465C31; "
            "border-radius: 4px; padding: 6px 9px; font-size: 8pt; font-weight: 800;"
        )
        header.addWidget(self.session_label, 0, Qt.AlignmentFlag.AlignVCenter)
        root.addLayout(header)

        name_row = QHBoxLayout()
        name_label = QLabel("INSPECTION NAME")
        name_label.setObjectName("metric_label")
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("e.g. Main MCC Panel - Plant 1")
        self.title_input.setMaxLength(120)
        self.title_input.setMinimumWidth(0)
        self.title_input.setToolTip("Give this inspection workspace a clear name.")
        self.title_input.editingFinished.connect(self._save_inspection_title)
        name_row.addWidget(name_label)
        name_row.addWidget(self.title_input, 1)
        root.addLayout(name_row)

        summary = QHBoxLayout()
        summary.setSpacing(7)
        self.count_label = QLabel("0 photographs")
        self.count_label.setObjectName("muted")
        self.reference_label = QLabel("No reference selected")
        self.reference_label.setObjectName("muted")
        summary.addWidget(self.count_label)
        summary.addSpacing(12)
        summary.addWidget(self.reference_label)
        summary.addStretch(1)
        root.addLayout(summary)

        # Workflow-first workspace: task pages stay internal and users navigate with a short action bar.
        self.feature_tabs = QTabWidget()
        self.feature_tabs.setDocumentMode(True)
        self.feature_tabs.setMovable(False)
        self.feature_tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.feature_tabs.setMinimumWidth(0)
        self.feature_tabs.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.feature_tabs.tabBar().setUsesScrollButtons(False)

        workflow_bar = QHBoxLayout()
        workflow_bar.setSpacing(8)
        workflow_actions = (
            ("Upload photo", 0, "image-plus"),
            ("Read all text", 1, "scan-text"),
            ("Component detection", 4, "boxes"),
            ("Defect detection", 6, "scan-line"),
            ("Compare with reference", 2, "file-spreadsheet"),
            ("Results", 7, "clipboard-check"),
            ("PDF report", 8, "file-text"),
        )
        self.workflow_buttons = {}
        for label, page_index, icon_name in workflow_actions:
            action = QPushButton(label)
            action.setObjectName("primary" if label == "Upload photo" else "secondary")
            set_button_icon(action, icon_name, 16)
            action.clicked.connect(
                lambda _checked=False, target=page_index: self._focus_section(target)
            )
            workflow_bar.addWidget(action)
            self.workflow_buttons[label] = action
        self.advanced_tools = QComboBox()
        self.advanced_tools.addItems(["More tools…", "Component detection", "Defect detection", "Local visual AI"])
        self.advanced_tools.setToolTip("Model-assisted tools. Their output always needs human review.")
        self.advanced_tools.currentIndexChanged.connect(self._open_advanced_tool)
        workflow_bar.addWidget(self.advanced_tools)
        root.addLayout(workflow_bar)

        def feature_page(title: str, description: str):
            page = QWidget()
            page.setMinimumWidth(0)
            page.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(18, 16, 18, 16)
            page_layout.setSpacing(12)
            heading = QLabel(title)
            heading.setObjectName("page_title")
            subtitle = QLabel(description)
            subtitle.setObjectName("page_subtitle")
            subtitle.setWordWrap(True)
            page_layout.addWidget(heading)
            page_layout.addWidget(subtitle)
            return page, page_layout

        def add_feature_action(layout, button, hint: str = ""):
            button.setMinimumHeight(42)
            button.setMaximumWidth(420)
            layout.addWidget(button)
            if hint:
                note = QLabel(hint)
                note.setObjectName("muted")
                note.setWordWrap(True)
                note.setMaximumWidth(760)
                layout.addWidget(note)

        # 1. Photos: import and choose the photograph. No analysis controls here.
        photos_page, photos_layout = feature_page(
            "Upload panel photographs", "Add photos locally or from a phone, then zoom and inspect the original evidence."
        )
        photo_workspace = QSplitter(Qt.Orientation.Horizontal)
        photo_workspace.setChildrenCollapsible(True)
        photo_panel, photo_layout = make_panel("Your photographs", "Select an image from this list.")
        self.file_list = QListWidget()
        self.file_list.setMinimumWidth(0)
        self.file_list.currentItemChanged.connect(self.show_preview)
        self.add_button = QToolButton()
        self.add_button.clicked.connect(self.add_photographs)
        self.phone_button = QToolButton()
        self.phone_button.setObjectName("secondary")
        self.phone_button.setToolTip("Pair with a six-digit code, even on different networks.")
        self.phone_button.clicked.connect(self.connect_internet_phone)
        photo_layout.addWidget(self.file_list, 1)
        photo_workspace.addWidget(photo_panel)

        preview_panel, preview_layout = make_panel(
            "Original image preview", "The original photo is preserved. Zoom, rotate and fit the evidence before reviewing marked results."
        )
        self.selected_label = QLabel("No photograph selected")
        self.selected_label.setObjectName("muted")
        self.preview = QLabel("Add a cabinet photograph to begin.")
        self.preview.setObjectName("preview_frame")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(0, 220)
        self.preview.setWordWrap(True)
        preview_layout.addWidget(self.selected_label)
        preview_modes = QHBoxLayout()
        self.original_preview_button = QPushButton("Original")
        set_button_icon(self.original_preview_button, "image")
        self.original_preview_button.setObjectName("secondary")
        self.original_preview_button.setCheckable(True)
        self.original_preview_button.clicked.connect(lambda: self._set_preview_mode("original"))
        self.marked_preview_button = QPushButton("Marked result")
        set_button_icon(self.marked_preview_button, "scan-line")
        self.marked_preview_button.setObjectName("secondary")
        self.marked_preview_button.setCheckable(True)
        self.marked_preview_button.clicked.connect(lambda: self._set_preview_mode("marked"))
        preview_modes.addWidget(self.original_preview_button)
        preview_modes.addWidget(self.marked_preview_button)
        self.preview_hint = QLabel("Ctrl + scroll to zoom  ·  Drag to pan")
        self.preview_hint.setObjectName("muted")
        self.preview_hint.setWordWrap(True)
        preview_modes.addWidget(self.preview_hint, 1)
        preview_layout.addLayout(preview_modes)
        preview_tools = QHBoxLayout()
        self.preview_zoom_out_button = QPushButton("−")
        self.preview_zoom_out_button.setObjectName("secondary")
        self.preview_zoom_out_button.setFixedWidth(36)
        self.preview_zoom_out_button.setToolTip("Zoom out")
        self.preview_zoom_out_button.clicked.connect(lambda: self._change_preview_zoom(-0.2))
        self.preview_zoom_label = QLabel("100%")
        self.preview_zoom_label.setObjectName("muted")
        self.preview_zoom_label.setMinimumWidth(42)
        self.preview_zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.zoom_slider = QSlider(Qt.Orientation.Horizontal)
        self.zoom_slider.setRange(40, 300)
        self.zoom_slider.setValue(100)
        self.zoom_slider.setSingleStep(5)
        self.zoom_slider.setPageStep(20)
        self.zoom_slider.setMinimumWidth(76)
        self.zoom_slider.setMaximumWidth(180)
        self.zoom_slider.setTracking(False)
        self.zoom_slider.setAccessibleName("Photo zoom percentage")
        self.zoom_slider.setToolTip("Zoom from 40% to 300%")
        self.zoom_slider.setStyleSheet(
            "QSlider::groove:horizontal {height:6px;border-radius:3px;background:#cad7e5}"
            "QSlider::sub-page:horizontal {background:#0f9488;border-radius:3px}"
            "QSlider::handle:horizontal {background:white;border:2px solid #0f766e;"
            "width:14px;margin:-6px 0;border-radius:9px}"
        )
        self.zoom_slider.sliderMoved.connect(lambda value: self.preview_zoom_label.setText(f"{value}%"))
        self.zoom_slider.valueChanged.connect(lambda value: self._change_preview_zoom(value / 100 - self.preview_zoom))
        self.preview_zoom_in_button = QPushButton("+")
        self.preview_zoom_in_button.setObjectName("secondary")
        self.preview_zoom_in_button.setFixedWidth(36)
        self.preview_zoom_in_button.setToolTip("Zoom in")
        self.preview_zoom_in_button.clicked.connect(lambda: self._change_preview_zoom(0.2))
        self.preview_rotate_button = QPushButton("Rotate")
        self.preview_rotate_button.setObjectName("secondary")
        set_button_icon(self.preview_rotate_button, "rotate-ccw", 16, "#334155")
        self.preview_rotate_button.clicked.connect(self._rotate_preview)
        self.preview_fit_button = QPushButton("Fit")
        self.preview_fit_button.setObjectName("secondary")
        self.preview_fit_button.clicked.connect(self._reset_preview_transform)
        for control in (
            self.preview_zoom_out_button, self.preview_zoom_label,
            self.preview_zoom_in_button, self.preview_rotate_button, self.preview_fit_button,
        ):
            preview_tools.addWidget(control)
        preview_tools.addStretch(1)
        preview_layout.addLayout(preview_tools)
        self.preview_legend = QLabel(LEGENDS["comparison"])
        self.preview_legend.setTextFormat(Qt.TextFormat.RichText)
        self.preview_legend.setWordWrap(True)
        preview_layout.addWidget(self.preview_legend)
        self.preview_scroll = QScrollArea()
        self.preview_scroll.setWidgetResizable(False)
        self.preview_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.preview_scroll.setWidget(self.preview)
        preview_layout.addWidget(self.preview_scroll, 1)
        photo_workspace.addWidget(preview_panel)
        photo_workspace.setStretchFactor(0, 1)
        photo_workspace.setStretchFactor(1, 3)
        photo_workspace.setSizes([260, 760])
        upload_sources = QHBoxLayout()
        upload_sources.setSpacing(10)
        local_upload_panel, local_upload_layout = make_panel(
            "Upload from this device", "Choose one or more JPG, PNG, WEBP or BMP panel photographs."
        )
        self.add_button.setObjectName("primary")
        self.add_button.setMinimumHeight(42)
        local_upload_layout.addWidget(self.add_button)
        phone_upload_panel, phone_upload_layout = make_panel(
            "Upload from a phone camera", "Scan a temporary QR code to send photos over the same trusted Wi-Fi."
        )
        self.phone_button.setMinimumHeight(42)
        phone_upload_layout.addWidget(self.phone_button)
        upload_sources.addWidget(local_upload_panel, 1)
        upload_sources.addWidget(phone_upload_panel, 1)
        photos_layout.addLayout(upload_sources)
        photos_layout.addWidget(photo_workspace, 1)
        tab = self.feature_tabs.addTab(photos_page, "01  Photos")
        self.feature_tabs.setTabIcon(tab, app_icon("image", 18))

        # 2. OCR: one task, one result area.
        ocr_page, ocr_layout = feature_page(
            "Read text (OCR)", "Extract visible text from the selected photograph, or process every photograph."
        )
        self.ocr_button = QPushButton("Read selected photo")
        self.ocr_button.setIcon(illustration("inspect", 22))
        self.ocr_button.setIconSize(QSize(22, 22))
        self.ocr_button.clicked.connect(self.run_ocr)
        self.ocr_button.setEnabled(False)
        self.batch_ocr_button = QPushButton("Read all photos")
        set_button_icon(self.batch_ocr_button, "images")
        self.batch_ocr_button.setObjectName("secondary")
        self.batch_ocr_button.setToolTip("Run OCR on every imported photograph.")
        self.batch_ocr_button.setEnabled(False)
        self.batch_ocr_button.clicked.connect(self.run_batch_ocr)
        self.full_batch_button = QPushButton("Process entire inspection")
        set_button_icon(self.full_batch_button, "clipboard-check")
        self.full_batch_button.setToolTip("Run OCR, reference comparison when configured, and QC across every photo.")
        self.full_batch_button.clicked.connect(self.run_full_batch_inspection)
        self.full_batch_button.setEnabled(False)
        add_feature_action(ocr_layout, self.ocr_button, "Reads text and saves word positions and OCR confidence.")
        add_feature_action(ocr_layout, self.batch_ocr_button, "Use this when you want OCR on every imported photograph.")
        add_feature_action(ocr_layout, self.full_batch_button, "Runs the complete available workflow for all photographs.")
        self.results = QTextEdit()
        self.results.setMinimumWidth(0)
        self.results.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.results.setReadOnly(True)
        self.results.setPlaceholderText("OCR results will appear here after you run text recognition.")
        ocr_results_panel, ocr_results_layout = make_panel("Extracted text", "Results for the selected photograph.")
        ocr_results_layout.addWidget(self.results)
        ocr_layout.addWidget(ocr_results_panel, 1)
        tab = self.feature_tabs.addTab(ocr_page, "02  OCR")
        self.feature_tabs.setTabIcon(tab, app_icon("scan-text", 18))

        # 3. Reference comparison.
        reference_page, reference_layout = feature_page(
            "Reference inspection", "Upload a reference panel photo for human visual context and a CSV / Excel file for label matching."
        )
        self.reference_button = QPushButton("Upload CSV / Excel reference")
        set_button_icon(self.reference_button, "file-spreadsheet")
        self.reference_button.setObjectName("secondary")
        self.reference_button.clicked.connect(self.choose_reference)
        self.compare_button = QPushButton("Compare selected photo")
        set_button_icon(self.compare_button, "file-search")
        self.compare_button.setObjectName("secondary")
        self.compare_button.clicked.connect(self.compare_reference)
        self.compare_button.setEnabled(False)

        reference_photo_panel, reference_photo_layout = make_panel(
            "Reference panel photograph", "Saved with this inspection for manual visual comparison; automated label matching uses the CSV / Excel reference."
        )
        self.reference_photo_button = QPushButton("Upload reference photo")
        set_button_icon(self.reference_photo_button, "image-plus")
        self.reference_photo_button.setObjectName("secondary")
        self.reference_photo_button.clicked.connect(self.choose_reference_photo)
        self.reference_photo_label = QLabel("No reference photograph uploaded.")
        self.reference_photo_label.setObjectName("muted")
        self.reference_photo_label.setWordWrap(True)
        self.reference_photo_preview = QLabel("Reference photograph preview")
        self.reference_photo_preview.setObjectName("preview_frame")
        self.reference_photo_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.reference_photo_preview.setMinimumHeight(145)
        self.reference_photo_preview.setMaximumHeight(210)
        reference_photo_layout.addWidget(self.reference_photo_button, 0, Qt.AlignmentFlag.AlignLeft)
        reference_photo_layout.addWidget(self.reference_photo_label)
        reference_photo_layout.addWidget(self.reference_photo_preview)
        reference_layout.addWidget(reference_photo_panel)
        add_feature_action(reference_layout, self.reference_button, "The CSV / Excel file is copied into this inspection and checked for integrity.")
        add_feature_action(reference_layout, self.compare_button, "Run OCR first, then compare extracted labels with the approved CSV / Excel list.")
        self.comparison_results = QTextEdit()
        self.comparison_results.setMinimumWidth(0)
        self.comparison_results.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.comparison_results.setReadOnly(True)
        self.comparison_results.setPlaceholderText("Choose a reference file to begin.")
        ref_results_panel, ref_results_layout = make_panel("Comparison result", "Matched, unmatched and uncertain labels.")
        ref_results_layout.addWidget(self.comparison_results)
        reference_layout.addWidget(ref_results_panel, 1)
        tab = self.feature_tabs.addTab(reference_page, "03  Reference")
        self.feature_tabs.setTabIcon(tab, app_icon("file-spreadsheet", 18))

        # 4. QC review.
        review_page, review_layout = feature_page(
            "Quality review", "Review automated prompts. A prompt is not a confirmed defect."
        )
        self.qc_button = QPushButton("Run quality review")
        self.qc_button.setIcon(illustration("results", 22))
        self.qc_button.setIconSize(QSize(22, 22))
        self.qc_button.setObjectName("secondary")
        self.qc_button.setToolTip("Apply transparent review rules to saved OCR and reference results.")
        self.qc_button.clicked.connect(self.run_qc_review)
        self.qc_button.setEnabled(False)
        add_feature_action(review_layout, self.qc_button, "Checks low OCR scores, repeated lines and reference mismatches.")
        self.qc_review_widget = QWidget()
        qc_layout = QVBoxLayout(self.qc_review_widget)
        qc_layout.setContentsMargins(0, 0, 0, 0)
        qc_layout.setSpacing(8)
        self.qc_review_summary = QLabel("Run quality review after OCR to see review prompts.")
        self.qc_review_summary.setObjectName("muted")
        self.qc_review_summary.setWordWrap(True)
        qc_layout.addWidget(self.qc_review_summary)
        self.qc_review_table = QTableWidget(0, 4)
        self.qc_review_table.setMinimumWidth(0)
        self.qc_review_table.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.qc_review_table.setHorizontalHeaderLabels(["FINDING", "RULE", "REVIEW STATE", "EVIDENCE"])
        self.qc_review_table.verticalHeader().setVisible(False)
        self.qc_review_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.qc_review_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.qc_review_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.qc_review_table.setAlternatingRowColors(True)
        self.qc_review_table.setWordWrap(True)
        self.qc_review_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.qc_review_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.qc_review_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.qc_review_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.qc_review_table.setColumnWidth(0, 96)
        self.qc_review_table.setColumnWidth(1, 190)
        self.qc_review_table.setColumnWidth(2, 118)
        self.qc_review_table.itemSelectionChanged.connect(self._on_qc_finding_selected)
        qc_layout.addWidget(self.qc_review_table, 1)
        review_meta = QHBoxLayout()
        self.qc_reviewer_input = QLineEdit()
        self.qc_reviewer_input.setPlaceholderText("Reviewer name (optional)")
        self.qc_reviewer_input.setMaxLength(100)
        review_meta.addWidget(QLabel("REVIEWER"))
        review_meta.addWidget(self.qc_reviewer_input, 1)
        qc_layout.addLayout(review_meta)
        self.qc_note_input = QTextEdit()
        self.qc_note_input.setMinimumWidth(0)
        self.qc_note_input.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.qc_note_input.setPlaceholderText("Reviewer note (optional)")
        self.qc_note_input.setFixedHeight(62)
        qc_layout.addWidget(self.qc_note_input)
        review_actions = QHBoxLayout()
        self.qc_mark_reviewed_button = QPushButton("Mark as reviewed")
        set_button_icon(self.qc_mark_reviewed_button, "check")
        self.qc_mark_reviewed_button.setObjectName("secondary")
        self.qc_mark_reviewed_button.setEnabled(False)
        self.qc_mark_reviewed_button.clicked.connect(lambda: self._save_selected_qc_decision("REVIEWED"))
        self.qc_reopen_button = QPushButton("Reopen finding")
        set_button_icon(self.qc_reopen_button, "rotate-ccw")
        self.qc_reopen_button.setObjectName("secondary")
        self.qc_reopen_button.setEnabled(False)
        self.qc_reopen_button.clicked.connect(lambda: self._save_selected_qc_decision("OPEN"))
        review_actions.addWidget(self.qc_mark_reviewed_button)
        review_actions.addWidget(self.qc_reopen_button)
        review_actions.addStretch(1)
        qc_layout.addLayout(review_actions)
        review_panel, review_panel_layout = make_panel("Findings", "Select a finding to record a review decision.")
        review_panel_layout.addWidget(self.qc_review_widget, 1)
        review_layout.addWidget(review_panel, 1)
        tab = self.feature_tabs.addTab(review_page, "04  Review")
        self.feature_tabs.setTabIcon(tab, app_icon("clipboard-check", 18))

        # 5. Optional component proposal.
        component_page, component_layout = feature_page(
            "Component detection", "Review Grounding DINO suggestions."
        )
        self.component_button = QPushButton("Detect components")
        self.component_button.setIcon(illustration("components", 22))
        self.component_button.setIconSize(QSize(22, 22))
        self.component_button.setObjectName("subtle")
        self.component_button.clicked.connect(self.run_component_scan)
        self.component_button.setEnabled(False)
        add_feature_action(component_layout, self.component_button, "Every box needs human confirmation.")
        self.component_results = QTextEdit()
        self.component_results.setMinimumWidth(0)
        self.component_results.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.component_results.setReadOnly(True)
        self.component_results.setPlaceholderText("Component suggestions will appear here.")
        component_panel, component_panel_layout = make_panel("Suggested regions", "Candidate boxes are not confirmed detections.")
        component_panel_layout.addWidget(self.component_results)
        component_layout.addWidget(component_panel, 1)
        tab = self.feature_tabs.addTab(component_page, "05  Components")
        self.feature_tabs.setTabIcon(tab, app_icon("boxes", 18))

        # 6. Optional visual AI review.
        vision_page, vision_layout = feature_page(
            "Visual AI review", "Use the locally installed vision model to describe visible evidence in one photograph."
        )
        self.vision_button = QPushButton("Review selected photo with Qwen3-VL")
        self.vision_button.setIcon(illustration("vision", 22))
        self.vision_button.setIconSize(QSize(22, 22))
        self.vision_button.setObjectName("subtle")
        self.vision_button.setToolTip("Uses local processing only. No cloud inference or automatic model download.")
        self.vision_button.clicked.connect(self.run_vision_review)
        self.vision_button.setEnabled(False)
        add_feature_action(vision_layout, self.vision_button, "Runs locally with the bundled Qwen3-VL model.")
        self.vision_results = QTextEdit()
        self.vision_results.setMinimumWidth(0)
        self.vision_results.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.vision_results.setReadOnly(True)
        self.vision_results.setPlaceholderText("Visual observations will appear here.")
        vision_panel, vision_panel_layout = make_panel("Visual observations", "All observations require human confirmation.")
        vision_panel_layout.addWidget(self.vision_results, 1)
        self.vision_observation_selector = QComboBox()
        self.vision_observation_selector.setEnabled(False)
        self.vision_observation_selector.currentIndexChanged.connect(
            self._on_vision_observation_selected
        )
        vision_panel_layout.addWidget(QLabel("SELECT AN OBSERVATION TO RECORD A HUMAN DECISION"))
        vision_panel_layout.addWidget(self.vision_observation_selector)
        vision_reviewer_row = QHBoxLayout()
        self.vision_reviewer_input = QLineEdit()
        self.vision_reviewer_input.setPlaceholderText("Reviewer name (optional)")
        self.vision_reviewer_input.setMaxLength(100)
        vision_reviewer_row.addWidget(QLabel("REVIEWER"))
        vision_reviewer_row.addWidget(self.vision_reviewer_input, 1)
        vision_panel_layout.addLayout(vision_reviewer_row)
        self.vision_note_input = QTextEdit()
        self.vision_note_input.setMinimumWidth(0)
        self.vision_note_input.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.vision_note_input.setPlaceholderText("Reviewer note (optional)")
        self.vision_note_input.setFixedHeight(62)
        vision_panel_layout.addWidget(self.vision_note_input)
        vision_review_actions = QHBoxLayout()
        self.vision_confirm_button = QPushButton("Confirm visible observation")
        set_button_icon(self.vision_confirm_button, "check")
        self.vision_confirm_button.setObjectName("secondary")
        self.vision_confirm_button.setEnabled(False)
        self.vision_confirm_button.clicked.connect(
            lambda: self._save_selected_vision_decision("CONFIRMED")
        )
        self.vision_dismiss_button = QPushButton("Dismiss observation")
        set_button_icon(self.vision_dismiss_button, "x")
        self.vision_dismiss_button.setObjectName("secondary")
        self.vision_dismiss_button.setEnabled(False)
        self.vision_dismiss_button.clicked.connect(
            lambda: self._save_selected_vision_decision("DISMISSED")
        )
        self.vision_reopen_button = QPushButton("Reopen")
        set_button_icon(self.vision_reopen_button, "rotate-ccw")
        self.vision_reopen_button.setObjectName("secondary")
        self.vision_reopen_button.setEnabled(False)
        self.vision_reopen_button.clicked.connect(
            lambda: self._save_selected_vision_decision("OPEN")
        )
        vision_review_actions.addWidget(self.vision_confirm_button)
        vision_review_actions.addWidget(self.vision_dismiss_button)
        vision_review_actions.addWidget(self.vision_reopen_button)
        vision_review_actions.addStretch(1)
        vision_panel_layout.addLayout(vision_review_actions)
        review_note = QLabel(
            "Confirm means the visible observation is supported by the photo; it does not confirm a defect or electrical safety."
        )
        review_note.setObjectName("muted")
        review_note.setWordWrap(True)
        vision_panel_layout.addWidget(review_note)
        vision_layout.addWidget(vision_panel, 1)
        tab = self.feature_tabs.addTab(vision_page, "06  Visual AI")
        self.feature_tabs.setTabIcon(tab, app_icon("brain-circuit", 18))

        # 7. Wire inspection shares the detector and per-photo results.
        wire_page, wire_layout = feature_page(
            "Scan for defects",
            "Review wire-condition candidates and their image coordinates."
        )
        wire_panel, wire_panel_layout = make_panel(
            "Wire condition scan",
            "Review visible signs of damage. All findings need human confirmation."
        )
        self.wire_status = QLabel("Choose a photo to begin.")
        self.wire_status.setWordWrap(True)
        self.wire_status.setObjectName("muted")
        wire_panel_layout.addWidget(self.wire_status)

        wire_evidence_panel, wire_evidence_layout = make_panel(
            "Defect image preview",
            "Zoom the original photo or inspect a saved model-candidate overlay. A candidate box is not a confirmed defect."
        )
        self.wire_preview_mode_label = QLabel("No photograph selected")
        self.wire_preview_mode_label.setObjectName("muted")
        wire_evidence_layout.addWidget(self.wire_preview_mode_label)
        wire_preview_toolbar = QHBoxLayout()
        self.wire_preview_zoom_out = QPushButton("−")
        self.wire_preview_zoom_out.setObjectName("secondary")
        self.wire_preview_zoom_out.setFixedWidth(36)
        self.wire_preview_zoom_out.clicked.connect(lambda: self._change_wire_preview_zoom(-0.2))
        self.wire_preview_zoom_label = QLabel("100%")
        self.wire_preview_zoom_label.setObjectName("muted")
        self.wire_preview_zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wire_preview_zoom_label.setMinimumWidth(44)
        self.wire_preview_zoom_in = QPushButton("+")
        self.wire_preview_zoom_in.setObjectName("secondary")
        self.wire_preview_zoom_in.setFixedWidth(36)
        self.wire_preview_zoom_in.clicked.connect(lambda: self._change_wire_preview_zoom(0.2))
        self.wire_preview_rotate = QPushButton("Rotate")
        self.wire_preview_rotate.setObjectName("secondary")
        self.wire_preview_rotate.clicked.connect(self._rotate_wire_preview)
        self.wire_preview_fit = QPushButton("Fit")
        self.wire_preview_fit.setObjectName("secondary")
        self.wire_preview_fit.clicked.connect(self._reset_wire_preview)
        for control in (
            self.wire_preview_zoom_out, self.wire_preview_zoom_label,
            self.wire_preview_zoom_in, self.wire_preview_rotate, self.wire_preview_fit,
        ):
            wire_preview_toolbar.addWidget(control)
        wire_preview_toolbar.addStretch(1)
        wire_evidence_layout.addLayout(wire_preview_toolbar)
        self.wire_preview_label = QLabel("Select a panel photo to preview it.")
        self.wire_preview_label.setObjectName("preview_frame")
        self.wire_preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wire_preview_label.setMinimumSize(0, 260)
        self.wire_preview_label.setWordWrap(True)
        self.wire_preview_scroll = QScrollArea()
        self.wire_preview_scroll.setWidgetResizable(False)
        self.wire_preview_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wire_preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.wire_preview_scroll.setWidget(self.wire_preview_label)
        wire_evidence_layout.addWidget(self.wire_preview_scroll, 1)
        wire_panel_layout.addWidget(wire_evidence_panel, 1)

        self.wire_scan_button = QPushButton("Scan for visible damage")
        self.wire_scan_button.setObjectName("primary")
        self.wire_scan_button.setEnabled(False)
        self.wire_scan_button.clicked.connect(lambda: self.run_component_scan(wire_review=True))
        self.wire_findings_table = QTableWidget(0, 4)
        self.wire_findings_table.setHorizontalHeaderLabels(
            ["WIRE / LOCATION", "TYPE OF DEFECT", "CONFIDENCE", "IMAGE COORDINATES"]
        )
        self.wire_findings_table.verticalHeader().setVisible(False)
        self.wire_findings_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.wire_findings_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.wire_findings_table.setAlternatingRowColors(True)
        self.wire_findings_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.wire_findings_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.wire_findings_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.wire_findings_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.wire_findings_table.setMinimumHeight(120)
        wire_panel_layout.addWidget(self.wire_findings_table)
        wire_panel_layout.addWidget(self.wire_scan_button, 0, Qt.AlignmentFlag.AlignLeft)
        wire_hint = QLabel(
            "You can still use Compare for reference-label checking. It compares OCR text and does not verify physical connections."
        )
        wire_hint.setWordWrap(True)
        wire_hint.setObjectName("muted")
        wire_panel_layout.addWidget(wire_hint)
        wire_layout.addWidget(wire_panel)
        wire_layout.addStretch(1)
        tab = self.feature_tabs.addTab(wire_page, "07  Wire defects")
        self.feature_tabs.setTabIcon(tab, app_icon("scan-line", 18))

        # 8. Consolidated result screen with the annotated photo and saved findings.
        result_page, result_layout = feature_page(
            "Inspection results", "Review the marked image and saved findings for the selected photograph."
        )
        processing_panel, processing_layout = make_panel(
            "Inspection processing · GPU hardware",
            "Local processing status for OCR, reference comparison and required visual models."
        )
        processing_meta = QHBoxLayout()
        self.processing_status_label = QLabel("READY · WAITING FOR INSPECTION")
        self.processing_status_label.setObjectName("workflow_meta")
        self.processing_cpu_label = QLabel("CPU FALLBACK AVAILABLE")
        self.processing_cpu_label.setObjectName("workflow_meta")
        self.processing_gpu_label = QLabel("CPU INFERENCE")
        self.processing_gpu_label.setObjectName("workflow_meta")
        processing_meta.addWidget(self.processing_status_label, 2)
        processing_meta.addWidget(self.processing_cpu_label, 1)
        processing_meta.addWidget(self.processing_gpu_label, 1)
        processing_layout.addLayout(processing_meta)
        self.processing_progress = QProgressBar()
        self.processing_progress.setRange(0, 100)
        self.processing_progress.setValue(0)
        self.processing_progress.setFormat("Waiting for a local task")
        processing_layout.addWidget(self.processing_progress)
        result_layout.addWidget(processing_panel)

        result_metrics = QHBoxLayout()
        result_metrics.setSpacing(8)
        self.result_match_metric = MetricCard("Reference matches", "—", "Run reference inspection")
        self.result_mismatch_metric = MetricCard("Not in reference", "—", "OCR lines needing attention")
        self.result_review_metric = MetricCard("Needs review", "—", "Uncertain reference readings")
        self.result_suggestion_metric = MetricCard("Visual suggestions", "—", "Candidate regions for review")
        for metric in (
            self.result_match_metric, self.result_mismatch_metric,
            self.result_review_metric, self.result_suggestion_metric,
        ):
            result_metrics.addWidget(metric, 1)
        result_layout.addLayout(result_metrics)
        self.result_colour_legend = QLabel(
            "<span style='color:#15803D;font-weight:700'>■ GREEN · MATCHED</span> &nbsp; "
            "<span style='color:#B91C1C;font-weight:700'>■ RED · NOT IN REFERENCE</span> &nbsp; "
            "<span style='color:#B45309;font-weight:700'>■ ORANGE · MANUAL CHECK</span>"
        )
        self.result_colour_legend.setTextFormat(Qt.TextFormat.RichText)
        self.result_colour_legend.setWordWrap(True)
        result_layout.addWidget(self.result_colour_legend)

        result_splitter = QSplitter(Qt.Orientation.Horizontal)
        result_splitter.setChildrenCollapsible(True)
        result_image_panel, result_image_layout = make_panel(
            "Annotated output image", "Zoomable result image. Green boxes are matches, red boxes are not in the reference and orange boxes need manual checking."
        )
        result_toolbar = QHBoxLayout()
        result_toolbar.addStretch(1)
        self.result_zoom_out_button = QPushButton("−")
        self.result_zoom_out_button.setObjectName("secondary")
        self.result_zoom_out_button.setFixedWidth(36)
        self.result_zoom_out_button.setToolTip("Zoom out")
        self.result_zoom_out_button.clicked.connect(lambda: self._change_result_zoom(-0.2))
        self.result_zoom_label = QLabel("100%")
        self.result_zoom_label.setObjectName("muted")
        self.result_zoom_label.setMinimumWidth(42)
        self.result_zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_zoom_in_button = QPushButton("+")
        self.result_zoom_in_button.setObjectName("secondary")
        self.result_zoom_in_button.setFixedWidth(36)
        self.result_zoom_in_button.setToolTip("Zoom in")
        self.result_zoom_in_button.clicked.connect(lambda: self._change_result_zoom(0.2))
        self.result_rotate_button = QPushButton("Rotate")
        self.result_rotate_button.setObjectName("secondary")
        self.result_rotate_button.clicked.connect(self._rotate_result_image)
        self.result_fit_button = QPushButton("Fit")
        self.result_fit_button.setObjectName("secondary")
        self.result_fit_button.clicked.connect(self._reset_result_image)
        for control in (
            self.result_zoom_out_button, self.result_zoom_label,
            self.result_zoom_in_button, self.result_rotate_button, self.result_fit_button,
        ):
            result_toolbar.addWidget(control)
        result_image_layout.addLayout(result_toolbar)
        self.result_image_label = QLabel("Add a photograph to view its inspection results.")
        self.result_image_label.setObjectName("preview_frame")
        self.result_image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_image_label.setMinimumSize(0, 280)
        self.result_image_label.setWordWrap(True)
        self.result_image_scroll = QScrollArea()
        self.result_image_scroll.setWidgetResizable(False)
        self.result_image_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.result_image_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.result_image_scroll.setWidget(self.result_image_label)
        result_image_layout.addWidget(self.result_image_scroll, 1)
        result_splitter.addWidget(result_image_panel)

        result_detail_panel, result_detail_layout = make_panel(
            "All text values, findings and coordinates", "Review extracted labels, reference status, model suggestions and available image coordinates."
        )
        self.result_details = QTextEdit()
        self.result_details.setReadOnly(True)
        self.result_details.setMinimumWidth(0)
        self.result_details.setPlaceholderText("Run an inspection tool to populate findings.")
        result_detail_layout.addWidget(self.result_details, 1)
        result_splitter.addWidget(result_detail_panel)
        result_splitter.setStretchFactor(0, 3)
        result_splitter.setStretchFactor(1, 2)
        result_splitter.setSizes([700, 460])
        result_layout.addWidget(result_splitter, 1)
        result_note = QLabel(
            "OCR and model suggestions are review prompts. They do not verify physical wire connections or electrical safety."
        )
        result_note.setObjectName("muted")
        result_note.setWordWrap(True)
        result_layout.addWidget(result_note)
        tab = self.feature_tabs.addTab(result_page, "08  Results")
        self.feature_tabs.setTabIcon(tab, app_icon("scan-line", 18))

        # 9. Reports are kept on their own page, away from inspection actions.
        reports_page, reports_layout = feature_page(
            "Inspection report", "Create a photo-first PDF report or a detailed JSON record from saved inspection results."
        )
        self.export_pdf_button = QPushButton("Make PDF report")
        set_button_icon(self.export_pdf_button, "file-text")
        self.export_pdf_button.setObjectName("secondary")
        self.export_pdf_button.setEnabled(False)
        self.export_pdf_button.clicked.connect(lambda: self.export_active_report("pdf"))
        self.export_json_button = QPushButton("Export JSON report")
        set_button_icon(self.export_json_button, "braces")
        self.export_json_button.setObjectName("secondary")
        self.export_json_button.setEnabled(False)
        self.export_json_button.clicked.connect(lambda: self.export_active_report("json"))
        add_feature_action(reports_layout, self.export_pdf_button, "A photo-first report with a plain-language summary.")
        add_feature_action(reports_layout, self.export_json_button, "A detailed machine-readable inspection record.")
        reports_layout.addStretch(1)
        tab = self.feature_tabs.addTab(reports_page, "09  Reports")
        self.feature_tabs.setTabIcon(tab, app_icon("file-text", 18))

        # Keep the hidden stack as a lightweight navigation/breadcrumb state model.
        # The real feature pages are displayed together in one PDF-style workflow.
        self.feature_tabs.tabBar().setVisible(False)
        self.feature_tabs.hide()
        self.feature_tabs.setParent(self)

        original_pages = [
            (self.feature_tabs.widget(index), self.feature_tabs.tabText(index), self.feature_tabs.tabIcon(index))
            for index in range(self.feature_tabs.count())
        ]
        for index in reversed(range(self.feature_tabs.count())):
            self.feature_tabs.removeTab(index)
        for _page, tab_title, tab_icon in original_pages:
            placeholder_index = self.feature_tabs.addTab(QWidget(), tab_title)
            self.feature_tabs.setTabIcon(placeholder_index, tab_icon)

        self._section_widgets = {}
        self.workflow_scroll = QScrollArea()
        self.workflow_scroll.setObjectName("inspection_workflow_scroll")
        self.workflow_scroll.setWidgetResizable(True)
        self.workflow_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.workflow_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.workflow_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.workflow_canvas = QWidget()
        self.workflow_canvas.setObjectName("inspection_workflow_canvas")
        flow_layout = QVBoxLayout(self.workflow_canvas)
        flow_layout.setContentsMargins(2, 4, 10, 18)
        flow_layout.setSpacing(14)

        # Match the supplied wireframe: upload, read text, defect review, reference,
        # supporting checks, results and finally the PDF report.
        display_order = (0, 1, 6, 2, 4, 3, 5, 7, 8)
        page_lookup = {index: page for index, (page, _title, _icon) in enumerate(original_pages)}
        for index in display_order:
            page = page_lookup[index]
            card = QFrame()
            card.setObjectName("workflow_card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(6, 4, 6, 4)
            card_layout.setSpacing(0)
            page.setParent(card)
            page.setObjectName("workflow_page")
            page.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            page_layout = page.layout()
            if page_layout is not None:
                page_layout.setContentsMargins(14, 12, 14, 14)
                page_layout.setSpacing(10)
            card_layout.addWidget(page)
            flow_layout.addWidget(card)
            self._section_widgets[index] = card

        self.info_label = QLabel(
            "Local inspection workspace · Review every model suggestion against the original photograph. "
            "A photo or AI output does not certify electrical safety."
        )
        self.info_label.setObjectName("muted")
        self.info_label.setWordWrap(True)
        flow_layout.addWidget(self.info_label)
        flow_layout.addStretch(1)
        self.workflow_scroll.setWidget(self.workflow_canvas)
        self._build_pdf_blueprint_workspace(root)

    def _build_pdf_blueprint_workspace(self, root) -> None:
        """Build one compact, independent screen for every step in the supplied PDF."""
        def clear_layout(target_layout):
            while target_layout.count():
                item = target_layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().hide()
                elif item.layout() is not None:
                    clear_layout(item.layout())

        clear_layout(root)
        self.workflow_scroll.hide()
        root.setContentsMargins(18, 12, 18, 12)
        root.setSpacing(0)

        self.blueprint_stack = QStackedWidget()
        self.blueprint_stack.setObjectName("inspection_page_stack")
        self.blueprint_stack.setMinimumSize(0, 0)
        self.blueprint_stack.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.blueprint_stack.setStyleSheet(
            "QStackedWidget#inspection_page_stack { background: #FFFFFF; border: none; }"
        )

        self._blueprint_tab_for_key = {
            "upload": 0,
            "preview": 1,
            "labels": 1,
            "defects": 6,
            "defect_details": 3,
            "reference": 2,
            "processing": 2,
            "results": 7,
            "text_values": 1,
            "vision": 5,
            "quality": 3,
            "report": 8,
        }
        self._blueprint_sections = {}

        page_title_style = (
            "background: transparent; color: #090909; "
            "font-size: 29px; font-weight: 750; padding: 2px 0 8px 0;"
        )
        muted_style = "background: transparent; color: #4B5563; font-size: 12px;"
        tile_style = """
            QPushButton {
                color: #0F172A; background: #F0FDFA; border: 2px solid #99F6E4;
                border-radius: 12px; padding: 16px;
                font-size: 17px; font-weight: 550;
            }
            QPushButton:hover { background: #CCFBF1; border-color: #0D9488; }
            QPushButton:disabled { color: #77808B; background: #D8DDE3; }
        """
        action_style = """
            QPushButton {
                color: #080808; background: transparent; border: none;
                padding: 8px 12px; font-size: 22px; font-weight: 700;
            }
            QPushButton:hover { color: #334155; }
            QPushButton:disabled { color: #929292; }
        """
        zoom_style = """
            QPushButton {
                background: transparent; color: #111827; border: none;
                padding: 4px 10px; min-width: 28px; min-height: 28px;
                font-size: 18px; font-weight: 600;
            }
            QLabel { background: transparent; color: #333333; }
        """
        image_area_style = (
            "QScrollArea { background: #CBD3DC; border: none; border-radius: 24px; }"
            "QScrollArea > QWidget > QWidget { background: #CBD3DC; }"
        )
        image_label_style = (
            "QLabel#preview_frame { background: #CBD3DC; border: none; "
            "border-radius: 22px; color: #1F2937; }"
        )
        def add_section(key: str, title_text: str):
            page = QWidget()
            page.setObjectName("blueprint_page")
            page.setStyleSheet(
                "QWidget#blueprint_page { background: #FFFFFF; color: #111111; }"
            )
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(22, 16, 22, 16)
            page_layout.setSpacing(12)

            title = QLabel(title_text)
            title.setAlignment(Qt.AlignmentFlag.AlignLeft)
            title.setStyleSheet(page_title_style)
            page_layout.addWidget(title)

            content = QVBoxLayout()
            content.setContentsMargins(0, 2, 0, 2)
            content.setSpacing(12)
            page_layout.addLayout(content, 1)

            if key == "reference":
                self.reference_run_button = QPushButton("Scan and compare all")
                self.reference_run_button.setObjectName("primary")
                self.reference_run_button.setEnabled(False)
                self.reference_run_button.clicked.connect(self._start_blueprint_reference_check)
                actions = QHBoxLayout()
                actions.addStretch()
                self.compare_button.setText("Compare saved scan")
                self.compare_button.setToolTip("Use the selected photo’s saved labels without scanning again.")
                actions.addWidget(self.compare_button)
                actions.addWidget(self.reference_run_button)
                page_layout.addLayout(actions)
            self.blueprint_stack.addWidget(page)
            self._blueprint_sections[key] = page
            return content

        # 1. Upload image.
        upload = add_section("upload", "Upload panel photographs")
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Inspection name"))
        name_row.addWidget(self.title_input, 1)
        self.title_input.show()
        self.fresh_button = QPushButton("Start new inspection")
        self.fresh_button.setObjectName("secondary")
        self.fresh_button.clicked.connect(self.start_fresh)
        name_row.addWidget(self.fresh_button)
        upload.addLayout(name_row)

        upload_row = QHBoxLayout()
        upload_row.setSpacing(22)
        self.add_button.setText("Choose photos\nFrom this computer")
        self.add_button.setToolTip("Choose one or more panel photos from this computer.")
        self.phone_button.setText("Internet\n6-digit code")
        self.phone_button.setToolTip("Send a photo from your browser using a temporary six-digit code.")
        self.offline_phone_button = QToolButton()
        self.offline_phone_button.setText("Same Wi-Fi\nQR code / IP address")
        self.offline_phone_button.setToolTip("Scan a QR code or copy the local link. No internet required.")
        self.offline_phone_button.clicked.connect(self.connect_phone)
        for button, name in ((self.add_button, "photos"), (self.offline_phone_button, "phone-qr"),
                             (self.phone_button, "phone")):
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setIcon(app_icon(name, 104) if name == "phone-qr" else illustration(name, 104))
            button.setIconSize(QSize(104, 104))
            button.setAccessibleName(button.text().splitlines()[0])
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(
                "QToolButton {color:#17395a; background:#f7faff; border:1px solid #cfdef0;"
                "border-radius:16px; padding:10px; font-size:15px; font-weight:600}"
                "QToolButton:hover,QToolButton:focus {background:#edf6ff; border:2px solid #4183cf}"
                "QToolButton:pressed {background:#d7ebff}"
                "QToolButton:disabled {background:#f1f5f9; color:#64748b}"
            )
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            button.setMaximumSize(470, 280)
            upload_row.addWidget(button, 1)
        upload.addLayout(upload_row, 1)
        self.setAcceptDrops(True)
        self.upload_status_label = QLabel("Drop photos here  ·  JPG, PNG, WEBP or BMP")
        self.upload_status_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.upload_status_label.setWordWrap(True)
        self.upload_status_label.setStyleSheet(
            "background: transparent; color: #475569; font-size: 12px; padding: 8px;"
        )
        upload.addWidget(self.upload_status_label)

        # 2. Image preview: photo workspace on the left, readable OCR panel on the right.
        preview_layout = add_section("preview", "Photo preview")

        preview_toolbar = QHBoxLayout()
        self.tool_menu_button = QPushButton("Choose tool")
        self.tool_menu_button.setObjectName("primary")
        self.tool_menu_button.setIcon(illustration("components", 22))
        self.tool_menu_button.setIconSize(QSize(22, 22))
        self.tool_menu_button.setAccessibleName("Choose inspection tool")
        preview_toolbar.addWidget(self.tool_menu_button)
        preview_toolbar.addStretch(1)
        preview_toolbar.setSpacing(10)
        self.preview_photo_selector = QComboBox()
        self.preview_photo_selector.setObjectName("preview_photo_selector")
        self.preview_photo_selector.setMinimumWidth(140)
        self.preview_photo_selector.setMaximumWidth(290)
        self.preview_photo_selector.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.preview_photo_selector.setToolTip("Switch between photographs in this inspection.")
        self.preview_photo_selector.currentIndexChanged.connect(self._select_preview_photo)

        self.preview_add_button = QPushButton("Add photos")
        self.preview_add_button.setIcon(illustration("photos", 24))
        self.preview_add_button.setIconSize(QSize(24, 24))
        self.preview_add_button.setObjectName("secondary")
        self.preview_add_button.setToolTip("Open the file picker to add more panel photographs.")
        self.preview_add_button.clicked.connect(self.add_photographs)

        self.stop_phone_button = QPushButton("Stop phone")
        self.stop_phone_button.setObjectName("secondary")
        self.stop_phone_button.setToolTip("End this phone session and disable its link")
        self.stop_phone_button.setIcon(illustration("phone", 20))
        self.stop_phone_button.clicked.connect(self.stop_phone)
        self.stop_phone_button.hide()
        preview_toolbar.addWidget(self.stop_phone_button)
        preview_toolbar.addWidget(self.preview_photo_selector)
        preview_toolbar.addWidget(self.preview_add_button)
        self.preview_photo_selector.setPlaceholderText("No photos")
        self.preview_photo_selector.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.preview_photo_selector.setMinimumContentsLength(14)

        image_card = QFrame()
        image_card.setObjectName("preview_image_card")
        image_card.setStyleSheet(
            "QFrame#preview_image_card { background: #F1F5F9; border: 1px solid #D7DEE7; border-radius: 12px; }"
        )
        image_card_layout = QVBoxLayout(image_card)
        image_card_layout.setContentsMargins(14, 12, 14, 12)
        image_card_layout.setSpacing(10)

        self.selected_label = QLabel("No photograph selected")
        self.selected_label.setObjectName("muted")
        self.selected_label.setTextFormat(Qt.TextFormat.PlainText)

        preview_modes = QHBoxLayout()
        self.original_preview_button = QPushButton("Original")
        set_button_icon(self.original_preview_button, "image", 16, "#334155")
        self.original_preview_button.setObjectName("secondary")
        self.original_preview_button.setCheckable(True)
        self.original_preview_button.clicked.connect(lambda: self._set_preview_mode("original"))
        self.marked_preview_button = QPushButton("Marked result")
        set_button_icon(self.marked_preview_button, "scan-line", 16, "#334155")
        self.marked_preview_button.setObjectName("secondary")
        self.marked_preview_button.setCheckable(True)
        self.marked_preview_button.clicked.connect(lambda: self._set_preview_mode("marked"))
        preview_modes.addWidget(self.original_preview_button)
        preview_modes.addWidget(self.marked_preview_button)
        self.preview_hint = QLabel("Ctrl + scroll to zoom  ·  Drag to pan")
        self.preview_hint.setObjectName("muted")
        self.preview_hint.setWordWrap(True)
        preview_modes.addWidget(self.preview_hint, 1)
        preview_modes.addWidget(self.ocr_button)
        self.ocr_button.setObjectName("primary")
        self.ocr_button.setText("Scan labels")
        image_card_layout.addLayout(preview_modes)

        self.preview_scroll.setWidgetResizable(False)
        self.preview_scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.preview_scroll.setMinimumHeight(100)
        self.preview_scroll.setMaximumHeight(16777215)
        self.preview_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.preview_scroll.setStyleSheet(
            "QScrollArea { background: #D8E0E8; border: none; border-radius: 9px; }"
            "QScrollArea > QWidget > QWidget { background: #D8E0E8; }"
        )
        self.preview.setStyleSheet(
            "QLabel#preview_frame { background: #D8E0E8; border: none; border-radius: 9px; color: #334155; }"
        )
        image_card_layout.addWidget(self.preview_scroll, 1)

        preview_image_footer = QHBoxLayout()
        self.preview_legend = QLabel(
            "<span style='color:#16834A;font-weight:700'>■ MATCHED</span> &nbsp; "
            "<span style='color:#C43D3D;font-weight:700'>■ NOT IN LIST</span> &nbsp; "
            "<span style='color:#B66B0A;font-weight:700'>■ CHECK</span>"
        )
        self.preview_legend.setTextFormat(Qt.TextFormat.RichText)
        self.preview_legend.setWordWrap(True)
        self.preview_legend.hide()
        self.marked_preview_button.hide()
        self.original_preview_button.hide()
        image_card_layout.addWidget(self.preview_legend)
        preview_image_footer.addWidget(self.selected_label, 1)

        preview_zoom = QHBoxLayout()
        self.preview_zoom_out_button.setToolTip("Zoom out")
        self.preview_zoom_in_button.setToolTip("Zoom in")
        for control in (
            self.preview_zoom_out_button, self.zoom_slider, self.preview_zoom_in_button,
            self.preview_zoom_label, self.preview_rotate_button, self.preview_fit_button,
        ):
            control.setMinimumHeight(32)
            preview_zoom.addWidget(control)
        preview_image_footer.addLayout(preview_zoom)
        image_card_layout.addLayout(preview_image_footer)
        preview_layout.addWidget(image_card, 1)

        labels = add_section("labels", "Scanned labels")
        self.preview_ocr_text = QLabel("Choose a photo to scan its labels.")
        self.preview_ocr_text.setTextFormat(Qt.TextFormat.PlainText)
        self.preview_ocr_text.setWordWrap(True)
        self.preview_ocr_text.setStyleSheet("color: #475569; font-size: 14px; padding: 8px;")
        self.preview_ocr_text.setObjectName("muted")
        labels.addWidget(self.preview_ocr_text)
        labels.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.label_filters = QWidget()
        filters = QHBoxLayout(self.label_filters)
        filters.setContentsMargins(0, 0, 0, 0)
        self.label_search = QLineEdit()
        self.label_search.setPlaceholderText("Find a label, e.g. W101")
        self.label_search.setClearButtonEnabled(True)
        self.label_search.setAccessibleName("Search scanned labels")
        self.label_confidence = QComboBox()
        self.label_confidence.addItems(["All readings", "Below 90% confidence"])
        self.label_count = QLabel()
        self.copy_labels = QPushButton("Copy list")
        self.copy_labels.setObjectName("secondary")
        self.copy_labels.setToolTip("Copy the visible readings, one per line")
        self.copy_labels.clicked.connect(self._copy_readings)
        self.copy_reset = QTimer(self)
        self.copy_reset.setSingleShot(True)
        self.copy_reset.timeout.connect(lambda: self.copy_labels.setText("Copy list"))
        filters.addWidget(self.label_search, 1)
        filters.addWidget(self.label_confidence)
        filters.addWidget(self.label_count)
        filters.addWidget(self.copy_labels)
        labels.addWidget(self.label_filters)
        self.label_filters.hide()
        self.label_search.textChanged.connect(self._filter_scanned_labels)
        self.label_confidence.currentIndexChanged.connect(self._filter_scanned_labels)
        self.label_table = QTableWidget(0, 3)
        self.label_table.setHorizontalHeaderLabels(["Detail", "Reading", "Confidence"])
        self.label_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.label_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.label_table.verticalHeader().hide()
        self.label_table.verticalHeader().setDefaultSectionSize(60)
        self.label_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.label_table.setAlternatingRowColors(True)
        self.label_table.setShowGrid(False)
        self.label_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.label_table.setStyleSheet(
            "QTableWidget {border:1px solid #d4e0eb; padding:0; selection-background-color:#ccfbf1;"
            "selection-color:#134e4a; alternate-background-color:#f6f9fc;}"
            "QTableWidget::item {padding:2px; font-weight:600;}"
        )
        self.label_table.setCursor(Qt.CursorShape.PointingHandCursor)
        self.label_locator = LabelLocator()
        self.label_locator.setCursor(Qt.CursorShape.CrossCursor)
        self.label_locator.regionClicked.connect(self._pick_label_at)
        self.label_split = QSplitter(Qt.Orientation.Horizontal)
        self.label_split.setChildrenCollapsible(False)
        self.label_split.setHandleWidth(8)
        self.label_split.addWidget(self.label_locator)
        self.label_split.addWidget(self.label_table)
        self.label_table.setMinimumWidth(300)
        self.label_split.setSizes([440, 380])
        self.label_split.hide()
        self.label_table.currentCellChanged.connect(self._locate_reading)
        labels.addWidget(self.label_split, 1)
        label_actions = QHBoxLayout()
        self.return_photo_button = QPushButton("View photo")
        self.return_photo_button.clicked.connect(lambda: self._focus_blueprint_section("preview"))
        self.rescan_button = QPushButton("Scan labels")
        self.rescan_button.setObjectName("primary")
        self.rescan_button.setEnabled(False)
        self.rescan_button.clicked.connect(self.ocr_button.click)
        self.blueprint_compare_button = QPushButton("Compare with reference")
        self.blueprint_compare_button.setEnabled(False)
        self.blueprint_compare_button.clicked.connect(lambda: self._focus_blueprint_section("reference"))
        label_actions.addWidget(self.return_photo_button)
        label_actions.addStretch(1)
        label_actions.addWidget(self.blueprint_compare_button)
        label_actions.addWidget(self.rescan_button)
        self.sideways_labels = QCheckBox("Include sideways labels on single-photo scans (slower)")
        self.sideways_labels.setToolTip("Also read labels rotated 90° in either direction.")
        labels.addWidget(self.sideways_labels)
        labels.addLayout(label_actions)

        # 3. Defects image view.
        defects_layout = add_section("defects", "Component detection")
        self.wire_preview_mode_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.wire_preview_mode_label.setStyleSheet(
            "background: transparent; color: #444444; font-size: 12px;"
        )
        defects_layout.addWidget(self.wire_preview_mode_label)
        self.wire_status.setText("Choose a photo to scan for components and visible damage.")
        self.wire_status.setWordWrap(True)
        self.wire_status.setStyleSheet(muted_style)
        defects_layout.addWidget(self.wire_status)
        detector_bar = QHBoxLayout()
        self.detector_choice = QComboBox()
        self.detector_choice.setAccessibleName("Panel detector")
        self.detector_choice.addItem("Panel YOLO (Fuse pilot)", "yolo")
        self.detector_choice.addItem("Grounding DINO (General, untrained)", "grounding")
        self.detector_choice.currentIndexChanged.connect(self._update_detector_state)
        detector_bar.addWidget(self.detector_choice)
        self.component_confidence = QSlider(Qt.Orientation.Horizontal)
        self.component_confidence.setAccessibleName("Detection confidence")
        self.component_confidence.setToolTip("Minimum score for components and cable damage. Lower scores can add false alarms.")
        self.component_confidence.setRange(20, 80)
        self.component_confidence.setValue(35)
        self.component_confidence.setFixedWidth(150)
        self.component_confidence_label = QLabel("35%")
        self.component_confidence_label.setObjectName("muted")
        self.component_confidence.valueChanged.connect(
            lambda value: self.component_confidence_label.setText(f"{value}%")
        )
        detector_bar.addWidget(QLabel("Confidence"))
        detector_bar.addWidget(self.component_confidence)
        detector_bar.addWidget(self.component_confidence_label)
        detector_bar.addWidget(self.component_button)
        findings = QPushButton("Wire findings")
        findings.clicked.connect(lambda: self._focus_blueprint_section("defect_details"))
        detector_bar.addWidget(findings)
        defects_layout.addLayout(detector_bar)
        self.wire_preview_scroll.setMaximumHeight(470)
        self.wire_preview_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.wire_preview_scroll.setStyleSheet(image_area_style)
        self.wire_preview_label.setStyleSheet(image_label_style)
        review_split = QSplitter(Qt.Orientation.Vertical)
        review_split.setChildrenCollapsible(False)
        self.wire_preview_scroll.setMinimumHeight(100)
        review_split.addWidget(self.wire_preview_scroll)
        self.component_results.setMinimumHeight(90)
        review_split.addWidget(self.component_results)
        review_split.setSizes([300, 160])
        defects_layout.addWidget(review_split, 1)

        defect_zoom = QHBoxLayout()
        defect_zoom.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        for control in (
            self.wire_preview_zoom_out, self.wire_preview_zoom_label,
            self.wire_preview_zoom_in, self.wire_preview_fit,
        ):
            control.setStyleSheet(zoom_style)
            defect_zoom.addWidget(control)
        self.component_preview_button = QPushButton("Preview marks")
        self.component_preview_button.clicked.connect(lambda: self._open_marks("components"))
        defect_zoom.addWidget(self.component_preview_button)
        defects_layout.addLayout(defect_zoom)

        # 4. Defect details.
        detail_layout = add_section("defect_details", "Wire and defect review")
        self.wire_hint = QLabel("Choose a photo to scan for visible damage.")
        self.wire_hint.setWordWrap(True)
        detail_layout.addWidget(self.wire_hint)
        wire_actions = QHBoxLayout()
        wire_actions.addWidget(self.wire_scan_button)
        view_overlay = QPushButton("Photo and detector")
        view_overlay.clicked.connect(lambda: self._focus_blueprint_section("defects"))
        wire_actions.addWidget(view_overlay)
        detail_layout.addLayout(wire_actions)
        self.wire_preview_button = QPushButton("Preview marks")
        self.wire_preview_button.clicked.connect(lambda: self._open_marks("components"))
        wire_actions.addWidget(self.wire_preview_button)
        self.wire_findings_text = QTextEdit()
        self.wire_findings_text.setReadOnly(True)
        self.wire_findings_text.setMinimumHeight(180)
        self.wire_findings_text.setPlaceholderText(
            "Defect location, wire and type of defect will appear here."
        )
        self.wire_findings_text.setStyleSheet(
            "QTextEdit { background: #CBD3DC; color: #111827; border: none; "
            "border-radius: 24px; padding: 22px; font-size: 14px; }"
        )
        self.wire_findings_text.setPlainText("No component scan for this photograph yet.")
        detail_layout.addWidget(self.wire_findings_text, 1)

        # 5. Reference inspection.
        reference_layout = add_section("reference", "Reference comparison")
        self.reference_button.setText("Upload CSV or Excel")
        self.reference_photo_button.setText("Reference photo (optional)")
        set_button_icon(self.compare_button, "file-search", 16, "#334155")
        for button, icon, status, hint in (
            (self.reference_button, "compare", self.reference_label,
             "Use a file with an expected_label column to check scanned labels."),
            (self.reference_photo_button, "photos", self.reference_photo_label,
             "Use a reference photo for manual review only."),
        ):
            row = QHBoxLayout()
            row.setSpacing(16)
            button.setIcon(illustration(icon, 28))
            button.setIconSize(QSize(28, 28))
            button.setMinimumWidth(245)
            status.setWordWrap(True)
            status.setTextFormat(Qt.TextFormat.PlainText)
            status.setStyleSheet(muted_style)
            row.addWidget(button)
            row.addWidget(status, 1)
            reference_layout.addLayout(row)
            description = QLabel(hint)
            description.setWordWrap(True)
            description.setStyleSheet(muted_style)
            reference_layout.addWidget(description)
        self.reference_label.show()
        self.reference_photo_preview.setMinimumHeight(90)
        self.reference_photo_preview.hide()
        reference_layout.addWidget(self.reference_photo_preview)
        reference_layout.addStretch(1)
        guide = QLabel("Compare the selected photo’s saved labels, or scan every photo again and replace its readings.")
        guide.setWordWrap(True)
        guide.setStyleSheet(muted_style)
        reference_layout.addWidget(guide)

        # 6. Processing.
        processing_layout = add_section("processing", "Processing")
        processing_box = QFrame()
        processing_box.setObjectName("blueprint_processing_box")
        processing_box.setStyleSheet(
            "QFrame#blueprint_processing_box { background: #CBD3DC; border: none; "
            "border-radius: 24px; }"
        )
        processing_box.setMinimumHeight(220)
        processing_box_layout = QVBoxLayout(processing_box)
        processing_box_layout.setContentsMargins(24, 24, 24, 24)
        processing_box_layout.setSpacing(16)
        self.processing_status_label.setText("INSPECTION PROCESSING")
        self.processing_status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.processing_status_label.setStyleSheet(
            "background: transparent; color: #111827; font-size: 16px; font-weight: 650;"
        )
        self.processing_gpu_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.processing_gpu_label.setStyleSheet(
            "background: transparent; color: #374151; font-size: 12px;"
        )
        self.processing_progress.setStyleSheet(
            "QProgressBar { background: #E8EBEF; color: #111827; border: none; "
            "border-radius: 7px; min-height: 16px; text-align: center; }"
            "QProgressBar::chunk { background: #64748B; border-radius: 7px; }"
        )
        processing_box_layout.addStretch(1)
        processing_box_layout.addWidget(self.processing_status_label)
        processing_box_layout.addWidget(self.processing_gpu_label)
        processing_box_layout.addWidget(self.processing_progress)
        processing_box_layout.addStretch(1)
        processing_layout.addStretch(1)
        processing_layout.addWidget(processing_box)
        processing_layout.addStretch(1)

        # 7. Results.
        results_layout = add_section("results", "Results")
        self.result_image_scroll.setMinimumHeight(230)
        self.result_image_scroll.setMaximumHeight(470)
        self.result_image_scroll.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        self.result_image_scroll.setStyleSheet(image_area_style)
        self.result_image_label.setStyleSheet(image_label_style)
        results_layout.addWidget(self.result_image_scroll, 1)

        result_zoom = QHBoxLayout()
        result_zoom.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        for control in (
            self.result_zoom_out_button, self.result_zoom_label,
            self.result_zoom_in_button, self.result_fit_button,
        ):
            control.setStyleSheet(zoom_style)
            result_zoom.addWidget(control)
        self.result_preview_button = QPushButton("Preview marks")
        self.result_preview_button.clicked.connect(lambda: self._open_marks())
        result_zoom.addWidget(self.result_preview_button)
        results_layout.addLayout(result_zoom)
        self.result_colour_legend.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.result_colour_legend.setStyleSheet(
            "background: transparent; color: #111827; font-size: 13px; padding: 8px;"
        )
        results_layout.addWidget(self.result_colour_legend)

        # 8. All text values.
        values_layout = add_section("text_values", "All text values")
        self.result_details.setMinimumHeight(220)
        self.result_details.setStyleSheet(
            "QTextEdit { background: #CBD3DC; color: #111827; border: none; "
            "border-radius: 24px; padding: 20px; font-size: 13px; }"
        )
        values_layout.addWidget(self.result_details, 1)

        # 9. PDF report.
        report_layout = add_section("report", "PDF report")
        self.export_pdf_button.setText("Make a PDF report")
        self.export_pdf_button.setIcon(illustration("report", 72))
        self.export_pdf_button.setIconSize(QSize(72, 72))
        self.export_pdf_button.setStyleSheet(tile_style)
        self.export_pdf_button.setMinimumSize(250, 180)
        self.export_pdf_button.setMaximumSize(420, 230)
        report_layout.addStretch(1)
        report_layout.addWidget(self.export_pdf_button, 0, Qt.AlignmentFlag.AlignHCenter)
        report_layout.addWidget(self.export_json_button, 0, Qt.AlignmentFlag.AlignHCenter)
        report_layout.addStretch(1)

        for key, index in (("vision", 5), ("quality", 3)):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(self._section_widgets[index])
            self.blueprint_stack.addWidget(scroll)
            self._blueprint_sections[key] = scroll

        menu = QMenu(self.tool_menu_button)
        menu.setStyleSheet(
            "QMenu { background: white; border: 1px solid #CBD5E1; padding: 5px; }"
            "QMenu::item { padding: 8px 36px 8px 18px; color: #0F172A; }"
            "QMenu::item:selected { background: #CCFBF1; color: #115E59; }"
            "QMenu::separator { background: #E2E8F0; height: 1px; margin: 4px; }"
        )
        self.tool_menu_button.setMenu(menu)
        self.tool_actions = {}
        groups = (
            (("upload", "Upload photos", "photos"), ("preview", "Photo preview", "inspect"),
             ("labels", "Scanned labels", "values")),
            (("defects", "Component detection", "components"), ("vision", "Visual AI", "vision"),
             ("defect_details", "Defect detection", "wires"), ("reference", "Reference comparison", "compare"),
             ("quality", "Quality review", "inspect")),
            (("results", "Results", "results"), ("text_values", "Text values", "values"),
             ("report", "Export report", "report")),
        )
        for group in groups:
            if self.tool_actions:
                menu.addSeparator()
            for key, label, art in group:
                action = menu.addAction(illustration(art, 20), label)
                action.setCheckable(True)
                action.triggered.connect(lambda _checked=False, target=key: self._focus_blueprint_section(target))
                self.tool_actions[key] = action
        root.addLayout(preview_toolbar)
        root.addSpacing(10)
        self.blueprint_stack.currentChanged.connect(self._sync_feature_navigation)
        self._fit_timer = QTimer(self)
        self._fit_timer.setSingleShot(True)
        self._fit_timer.timeout.connect(self._fit_visible_photo)
        self.preview_scroll.viewport().installEventFilter(self)
        self.preview.installEventFilter(self)
        self.preview.setProperty("photoZoom", True)
        self.preview_scroll.viewport().setProperty("photoZoom", True)
        self.preview.setToolTip("Ctrl + scroll to zoom · Drag to pan · Double-click to fit")
        self._drag_anchor = None
        for button, shortcut, hint in (
            (self.preview_zoom_in_button, "Ctrl++", "Zoom in"),
            (self.preview_zoom_out_button, "Ctrl+-", "Zoom out"),
            (self.preview_fit_button, "Ctrl+0", "Fit photo and reset rotation"),
        ):
            button.setShortcut(shortcut)
            button.setToolTip(f"{hint} ({shortcut})")
        root.addWidget(self.blueprint_stack, 1)
        self.info_label.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.info_label)
        self.blueprint_scroll = None
        self._focus_section(0)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.Resize and watched is self.preview_scroll.viewport():
            self._fit_timer.start(35)
        elif event.type() == QEvent.Type.Wheel and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            delta = event.angleDelta().y()
            if delta and self.file_list.currentItem():
                self._change_preview_zoom(0.2 if delta > 0 else -0.2)
            event.accept()
            return True
        elif watched is self.preview and self.file_list.currentItem():
            if event.type() == QEvent.Type.MouseButtonDblClick and event.button() == Qt.MouseButton.LeftButton:
                self._reset_preview_transform()
                return True
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_anchor = event.globalPosition()
                self.preview.setCursor(Qt.CursorShape.ClosedHandCursor)
                return True
            if event.type() == QEvent.Type.MouseMove and self._drag_anchor is not None:
                shift = (self._drag_anchor - event.globalPosition()).toPoint()
                self._drag_anchor = event.globalPosition()
                for bar, distance in ((self.preview_scroll.horizontalScrollBar(), shift.x()),
                                      (self.preview_scroll.verticalScrollBar(), shift.y())):
                    bar.setValue(bar.value() + distance)
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                self._drag_anchor = None
                self.preview.unsetCursor()
        return super().eventFilter(watched, event)

    def _fit_visible_photo(self):
        item = self.file_list.currentItem()
        if item is None:
            return
        if self._current_tool == "preview":
            self._render_current_preview(item)
        elif self._current_tool == "defects":
            self._refresh_wire_preview()
        elif self._current_tool == "results":
            self._refresh_results_view()

    def _sync_feature_navigation(self, *_args):
        current = self.blueprint_stack.currentWidget()
        key = next(k for k, page in self._blueprint_sections.items() if current is page)
        if key != self._current_tool:
            if self._current_tool and self._current_tool != "processing":
                self._tool_history = (self._tool_history + [self._current_tool])[-20:]
            self._current_tool = key
            self._fit_timer.start(0)
        for name, action in self.tool_actions.items():
            action.setChecked(name == key or (name == "reference" and key == "processing"))
        self.preview_add_button.setVisible(key != "upload")
        self.preview_photo_selector.setVisible(key != "upload")
        self.info_label.setVisible(key != "labels")
        if key == "labels":
            self._display_scanned_labels(self._current_image_key())
        self.toolChanged.emit()

    def previous_tool(self):
        if not self._tool_history:
            return False
        target = self._tool_history.pop()
        self._current_tool = None
        self._focus_blueprint_section(target)
        return True

    def _start_blueprint_reference_check(self) -> None:
        """Run OCR and reference comparison from the comparison action on page 3."""
        if not self.full_batch_button.isEnabled():
            return
        if self.reference_path is None:
            self._focus_section(2)
            QMessageBox.information(
                self, "Reference files required",
                "Choose a CSV or Excel file to compare labels. A photo is only needed for manual visual review."
            )
            return
        self._focus_blueprint_section("processing")
        self.full_batch_button.click()

    def _focus_blueprint_section(self, key: str) -> None:
        page = self._blueprint_sections.get(key)
        if page is None:
            return
        if page is self.blueprint_stack.currentWidget():
            self._sync_feature_navigation()
        else:
            self.blueprint_stack.setCurrentWidget(page)
        tab_index = self._blueprint_tab_for_key.get(key)
        if tab_index is not None and self.feature_tabs.currentIndex() != tab_index:
            self.feature_tabs.setCurrentIndex(tab_index)

    def _focus_section(self, index: int) -> None:
        """Map existing task callbacks onto their standalone workflow screen."""
        section_map = {
            0: "upload",
            1: "preview",
            2: "reference",
            3: "quality",
            4: "defects",
            5: "vision",
            6: "defect_details",
            7: "results",
            8: "report",
        }
        key = section_map.get(index)
        if key is None:
            return
        if 0 <= index < self.feature_tabs.count():
            self.feature_tabs.setCurrentIndex(index)
        page = self._blueprint_sections.get(key)
        if page is self.blueprint_stack.currentWidget():
            self._sync_feature_navigation()
        elif page is not None:
            self.blueprint_stack.setCurrentWidget(page)

    def _show_reference_photo(self, path: Path | None) -> None:
        self.reference_photo_path = Path(path) if path is not None else None
        if self.reference_photo_path is None or not self.reference_photo_path.is_file():
            self.reference_photo_preview.hide()
            self.reference_photo_label.setText("No reference photograph uploaded.")
            self.reference_photo_preview.setPixmap(QPixmap())
            self.reference_photo_preview.setText("Reference photograph preview")
            return
        self.reference_photo_label.setText(
            f"Saved reference photograph: {self.reference_photo_path.name}"
        )
        self.reference_photo_preview.show()
        reader = QImageReader(str(self.reference_photo_path))
        reader.setAutoTransform(True)
        pixmap = QPixmap.fromImage(reader.read())
        if pixmap.isNull():
            self.reference_photo_preview.setPixmap(QPixmap())
            self.reference_photo_preview.setText("Reference preview unavailable")
            return
        self.reference_photo_preview.setText("")
        self.reference_photo_preview.setPixmap(
            pixmap.scaled(
                420, 128, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def choose_reference_photo(self) -> None:
        self._activate_for_file_dialog()
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose reference panel photograph", "",
            "Images (*.jpg *.jpeg *.png *.bmp *.webp)"
        )
        if not path:
            return
        if not self._ensure_inspection_workspace():
            return
        try:
            saved = import_original_image(
                path, self.inspection_folder / "references" / "photos"
            )
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Reference photograph could not be saved", str(exc))
            return
        self._show_reference_photo(saved)
        self.info_label.setText(
            f"Reference photograph saved: {saved.name}. It is available for manual visual comparison."
        )

    def _refresh_wire_preview(self, image_key: str | None = None) -> None:
        image_key = image_key or self._current_image_key()
        if image_key is None:
            self.wire_preview_mode_label.setText("No photograph selected")
            self.wire_preview_label.setPixmap(QPixmap())
            self.wire_preview_label.setText("Select a panel photo to preview it.")
            self.wire_preview_label.setMinimumSize(0, 260)
            return
        source = Path(image_key)
        overlay_value = self.component_overlay_by_image.get(image_key)
        overlay = Path(overlay_value) if overlay_value else None
        if overlay is not None and overlay.is_file():
            display_path = overlay
            self.wire_preview_mode_label.setText(
                "MODEL SUGGESTIONS · VERIFY EACH BOX AGAINST THE PHOTO"
            )
        else:
            display_path = source
            self.wire_preview_mode_label.setText(
                "ORIGINAL PHOTO"
            )
        self.wire_preview_zoom_label.setText(f"{int(self.wire_preview_zoom * 100)}%")
        self._draw_image_in_scroll(
            self.wire_preview_label, self.wire_preview_scroll, display_path,
            self.wire_preview_zoom, self.wire_preview_rotation,
        )

    def _change_wire_preview_zoom(self, amount: float) -> None:
        self.wire_preview_zoom = min(3.0, max(0.4, self.wire_preview_zoom + amount))
        self._refresh_wire_preview()

    def _rotate_wire_preview(self) -> None:
        self.wire_preview_rotation = (self.wire_preview_rotation + 90) % 360
        self._refresh_wire_preview()

    def _reset_wire_preview(self) -> None:
        self.wire_preview_zoom = 1.0
        self.wire_preview_rotation = 0
        self._refresh_wire_preview()

    def _update_wire_findings(self, proposals) -> None:
        """Show wire-related model candidates with their image-space coordinates."""
        self.wire_findings_table.setRowCount(0)
        if proposals is None:
            self.wire_findings_text.setPlainText("No component scan for this photograph yet.")
            return
        wire_terms = ("wire", "cable", "conductor", "insulation", "exposed", "cut", "damaged", "burn", "scorch", "frayed")
        for proposal in proposals:
            def value(name, default=""):
                return proposal.get(name, default) if isinstance(proposal, dict) else getattr(proposal, name, default)
            class_name = str(value("class_name", "") or "")
            display_name = str(value("display_name", "") or class_name or "Candidate region")
            phrase = str(value("predicted_phrase", "") or class_name or display_name)
            combined = f"{class_name} {display_name} {phrase}".lower()
            if not any(term in combined for term in wire_terms):
                continue
            try:
                confidence = float(value("confidence", 0.0))
                score_text = f"{confidence * 100:.1f}%" if confidence <= 1 else f"{confidence:.1f}%"
            except (TypeError, ValueError):
                score_text = "Not available"
            coordinates = []
            for key in ("x1", "y1", "x2", "y2"):
                try:
                    coordinates.append(str(round(float(value(key)), 1)))
                except (TypeError, ValueError):
                    coordinates.append("?")
            row_values = [
                display_name,
                phrase,
                score_text,
                "x1, y1, x2, y2 = " + ", ".join(coordinates),
            ]
            row = self.wire_findings_table.rowCount()
            self.wire_findings_table.insertRow(row)
            for column, text in enumerate(row_values):
                self.wire_findings_table.setItem(row, column, QTableWidgetItem(text))
        details = []
        for row in range(self.wire_findings_table.rowCount()):
            label, phrase, score, bounds = (
                self.wire_findings_table.item(row, col).text() for col in range(4)
            )
            details.append(f"{label}   ·   {score} model score\n{phrase}\n{bounds}")
        self.wire_findings_text.setPlainText(
            "Visual candidates only. Verify each region in the photo.\n\n" + "\n\n".join(details)
            if details else "No wire or damage candidates suggested. Damage may still be present. Review a close-up manually."
        )

    def _open_advanced_tool(self, index: int) -> None:
        if index in (1, 2, 3):
            target = {1: 4, 2: 6, 3: 5}[index]
            self._focus_section(target)
        self.advanced_tools.blockSignals(True)
        self.advanced_tools.setCurrentIndex(0)
        self.advanced_tools.blockSignals(False)

    @staticmethod
    def _read_saved_json(path: Path) -> dict | None:
        if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return None
        return payload if isinstance(payload, dict) else None

    def _clear_photo_data(self):
        self.file_list.clear()
        self.ocr_results_by_image.clear()
        self.ocr_text_by_image.clear()
        self._tool_history.clear()
        self._current_tool = None
        self.ocr_html_by_image.clear()
        self.comparison_output_by_image.clear()
        self.comparison_payload_by_image.clear()
        self.component_output_by_image.clear()
        self.component_overlay_by_image.clear()
        self.component_count_by_image.clear()
        self.proposals_by_image.clear()
        self.result_overlay_mode_by_image.clear()
        self.vision_review_html_by_image.clear()
        self.vision_review_payload_by_image.clear()
        self.qc_review_payload_by_image.clear()
        self._photo_cache = None
        self.preview_mode = "marked"
        self.preview_zoom = self.result_zoom = self.wire_preview_zoom = 1.0
        self.preview_rotation = self.result_rotation = self.wire_preview_rotation = 0

    def start_fresh(self):
        """Detach the saved inspection without deleting its files or records."""
        if self._worker is not None or self._mobile_receiver is not None:
            QMessageBox.information(self, "Inspection busy", "Finish the current task or phone transfer first.")
            return False
        self._clear_photo_data()
        self.active_inspection_id = self.inspection_folder = None
        self.current_inspection_title = ""
        self.title_input.clear()
        self._pending_reference_source = self.reference_path = None
        self._show_reference_photo(None)
        self.reference_label.setText("No reference selected")
        self.upload_status_label.setText("Drop photos here  ·  JPG, PNG, WEBP or BMP")
        self.show_preview(None)
        self._focus_blueprint_section("upload")
        self.info_label.clear()
        return True

    def load_inspection(self, inspection_id: str) -> int:
        """Restore a saved workspace and its locally persisted results into this page."""
        if self._worker is not None and self._worker.isRunning():
            raise RuntimeError("Wait for the current task to finish before opening another inspection.")
        if self._mobile_receiver is not None:
            raise RuntimeError("Choose Stop phone in Inspection tools before opening another inspection.")
        row = next(
            (item for item in list_inspections(limit=500) if str(item.get("id")) == str(inspection_id)),
            None,
        )
        if row is None:
            raise ValueError("The selected inspection no longer exists.")
        folder = Path(str(row.get("folder_path") or "")).expanduser()
        if not folder.is_dir():
            raise ValueError("The saved inspection folder is missing. Its records were not changed.")
        originals_root = (folder / "originals").resolve()
        photo_rows = list_inspection_photos(inspection_id)

        self._clear_photo_data()
        self.inspection_folder = folder
        self.active_inspection_id = str(inspection_id)
        self.current_inspection_title = str(row.get("title") or "Untitled inspection")
        self.title_input.setText(self.current_inspection_title)

        warnings = []
        loaded = 0
        for photo in photo_rows:
            photo_path = Path(str(photo.get("original_path") or "")).expanduser()
            try:
                resolved = photo_path.resolve(strict=True)
                resolved.relative_to(originals_root)
            except (OSError, ValueError):
                warnings.append(f"{photo.get('filename') or 'A photo'} is missing or outside this inspection's originals folder.")
                continue
            if not resolved.is_file():
                warnings.append(f"{photo_path.name} is not a file.")
                continue
            item = QListWidgetItem(resolved.name)
            item.setData(Qt.ItemDataRole.UserRole, str(resolved))
            self.file_list.addItem(item)
            loaded += 1

            results_dir = folder / "results"
            stem = resolved.stem
            ocr_path = results_dir / f"{stem}_ocr.json"
            ocr_payload = self._read_saved_json(ocr_path)
            if ocr_payload is not None and isinstance(ocr_payload.get("words", []), list):
                self.ocr_results_by_image[str(resolved)] = str(ocr_path)
                self.ocr_text_by_image[str(resolved)] = str(ocr_payload.get("text") or "") if ocr_payload.get("scan_mode") else ""
                self.ocr_html_by_image[str(resolved)] = render_ocr_result_html(ocr_payload)
                self.result_overlay_mode_by_image[str(resolved)] = "ocr"

            comparison_path = results_dir / f"{stem}_ocr_reference_comparison.json"
            comparison_payload = self._read_saved_json(comparison_path)
            if comparison_payload is not None:
                self.comparison_payload_by_image[str(resolved)] = comparison_payload
                self.comparison_output_by_image[str(resolved)] = render_comparison_result_html(
                    comparison_payload, comparison_path, ocr_path
                )
                self.result_overlay_mode_by_image[str(resolved)] = "comparison"

            component_path = results_dir / f"{stem}_component_suggestions.json"
            component_payload = self._read_saved_json(component_path)
            if component_payload is not None and isinstance(component_payload.get("proposals"), list):
                overlay_name = Path(str(component_payload.get("overlay_image") or "")).name
                overlay_path = results_dir / overlay_name if overlay_name else None
                if overlay_path is not None and overlay_path.is_file():
                    self.component_overlay_by_image[str(resolved)] = str(overlay_path)
                proposals = component_payload["proposals"]
                self.proposals_by_image[str(resolved)] = proposals
                self.component_count_by_image[str(resolved)] = len(proposals)
                self.component_output_by_image[str(resolved)] = render_component_result_html(
                    proposals,
                    overlay_path if overlay_path and overlay_path.is_file() else None,
                    str(component_payload.get("detector") or "Unknown"),
                )
                if str(resolved) not in self.result_overlay_mode_by_image:
                    self.result_overlay_mode_by_image[str(resolved)] = "components"

            try:
                vision_payload = load_vision_review(
                    vision_review_file_path(resolved, results_dir)
                )
                if vision_payload is not None:
                    self.vision_review_payload_by_image[str(resolved)] = vision_payload
                    self.vision_review_html_by_image[str(resolved)] = render_vision_review_html(
                        apply_vision_review_decisions(
                            vision_payload,
                            list_vision_observation_reviews(inspection_id, resolved.name),
                        )
                    )
            except (OSError, ValueError, sqlite3.Error) as exc:
                warnings.append(f"Visual review for {resolved.name} could not be loaded: {exc}")

            try:
                qc_payload = load_qc_review(qc_review_file_path(resolved, results_dir))
                if qc_payload is not None:
                    decisions = list_qc_finding_reviews(inspection_id, resolved.name)
                    self.qc_review_payload_by_image[str(resolved)] = apply_qc_review_decisions(
                        qc_payload, decisions
                    )
            except (OSError, ValueError, sqlite3.Error) as exc:
                warnings.append(f"QC review for {resolved.name} could not be loaded: {exc}")

        self.reference_path = None
        self._pending_reference_source = None
        self._show_reference_photo(None)
        saved_reference_photo_dir = folder / "references" / "photos"
        if saved_reference_photo_dir.is_dir():
            saved_reference_photos = [
                path for path in saved_reference_photo_dir.iterdir()
                if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
            ]
            if saved_reference_photos:
                latest_reference_photo = max(saved_reference_photos, key=lambda path: path.stat().st_mtime)
                self._show_reference_photo(latest_reference_photo)
        try:
            saved_reference = load_reference_document(folder)
            if saved_reference is not None:
                self.reference_path, metadata = saved_reference
                self.reference_label.setText(
                    f"Reference: {self.reference_path.name} · {metadata['label_count']} labels saved"
                )
            else:
                self.reference_label.setText("No saved reference in this inspection")
        except (OSError, ValueError) as exc:
            self.reference_label.setText("Saved reference needs attention")
            warnings.append(f"Reference document: {exc}")

        self.comparison_results.setHtml(
            "<html><body><p>Select a photograph to view its saved reference result.</p></body></html>"
        )
        self.results.setHtml(
            "<html><body><p>Select a photograph to view its saved OCR result.</p></body></html>"
        )
        self.component_results.clear()
        self.vision_results.clear()
        self._display_qc_review(None, None)
        self.upload_status_label.setText(f"Photos in this inspection · {loaded}")
        if loaded:
            self.file_list.setCurrentRow(0)
        self._focus_blueprint_section("preview" if loaded else "upload")
        self._update_photo_state()
        self.info_label.setText(
            f"Resumed inspection: {self.current_inspection_title} · "
            f"Photos restored · {loaded}"
        )
        if warnings:
            QMessageBox.warning(
                self, "Inspection opened with warnings",
                "Some saved files could not be restored. Available photos and results remain usable.\n\n"
                + "\n".join(warnings[:10]),
            )
        return loaded

    def _save_inspection_title(self) -> None:
        if self.inspection_folder is None:
            return
        title = self.title_input.text().strip()
        if not title:
            self.title_input.setText(self.current_inspection_title)
            self.info_label.setText("Inspection name cannot be empty. The previous name was kept.")
            return
        try:
            update_inspection_title(self.inspection_folder.name, title)
        except (ValueError, sqlite3.Error) as exc:
            self.title_input.setText(self.current_inspection_title)
            QMessageBox.warning(self, "Could not save inspection name", str(exc))
            return
        self.current_inspection_title = title
        self.info_label.setText(f"Inspection name saved: {title}")

    def _ensure_inspection_workspace(self) -> bool:
        if self.inspection_folder is not None:
            return True
        new_folder = None
        try:
            new_folder = create_inspection_folder()
            title = self.title_input.text().strip()
            if not title:
                title = f"Inspection {new_folder.name[-6:]}"
            create_inspection(new_folder.name, str(new_folder), title=title)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            if new_folder is not None:
                try:
                    new_folder.rmdir()
                except OSError:
                    pass
            self.inspection_folder = None
            QMessageBox.critical(
                self, "Could not create inspection",
                "The local workspace could not be created. Check available storage "
                "and folder permissions, then try again.\n\n"
                f"{type(exc).__name__}: {exc}",
            )
            return False

        self.inspection_folder = new_folder
        self.current_inspection_title = title
        self.active_inspection_id = new_folder.name
        self.title_input.setText(title)
        if self._pending_reference_source is not None:
            try:
                self._attach_reference_to_workspace()
            except (OSError, RuntimeError, ValueError) as exc:
                self.reference_path = None
                self.reference_label.setText("Reference could not be saved")
                QMessageBox.warning(
                    self, "Reference was not saved",
                    "The inspection was created, but the reference could not be copied. "
                    "Choose it again.\n\n" f"{exc}",
                )
        return True

    def _register_mobile_photo(self, saved_path: str, inspection_id: str) -> None:
        if inspection_id != self.active_inspection_id:
            return
        path = Path(saved_path)
        if not path.is_file():
            return
        item = QListWidgetItem(path.name)
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        self.file_list.addItem(item)
        if self._phone_dialog is not None:
            self._phone_dialog.hide()
        self.upload_status_label.setText(f"Received photo {self.file_list.count()} from phone.")
        self._mobile_queue.append((item, self._mobile_receiver))
        self._next_mobile_scan()

    def _next_mobile_scan(self):
        if self._worker is not None or not self._mobile_queue:
            return
        while self._mobile_queue:
            item, receiver = self._mobile_queue.pop(0)
            mode = receiver.scan_mode(item.data(Qt.ItemDataRole.UserRole)) if receiver else None
            if mode:
                break
        else:
            return
        self.file_list.setCurrentItem(item)
        self._focus_blueprint_section("preview")
        if mode == "ocr":
            self.run_ocr(mobile=receiver)
        else:
            self.run_component_scan(mobile=receiver, engine=mode, wire_review=mode == "defects")
        self.info_label.setText(f"Scanning photo {self.file_list.currentRow() + 1} from your phone…")

    def stop_phone(self):
        receiver, self._mobile_receiver = self._mobile_receiver, None
        dialog, self._phone_dialog = self._phone_dialog, None
        if receiver:
            receiver.stop()
            self.info_label.setText("Phone disconnected. Received photos are saved on this computer.")
        if dialog:
            dialog.hide()
            dialog.deleteLater()
        self.stop_phone_button.hide()

    def _phone_scan_modes(self):
        available = getattr(self, "runtime_available", {"Tesseract OCR"})
        modes = []
        if "Tesseract OCR" in available:
            modes.append("ocr")
        if "Grounding DINO" in available:
            modes.append("grounding")
        if panel_weights().is_file():
            modes.append("yolo")
        if configured_defect_model_path().is_file():
            modes.append("defects")
        return modes

    def connect_internet_phone(self):
        if self._phone_dialog is not None:
            self._phone_dialog.show()
            self._phone_dialog.raise_()
            return
        if not self._ensure_inspection_workspace():
            return
        try:
            from desktop.services.internet_phone import InternetPhone, PHONE_URL
        except ImportError as exc:
            QMessageBox.warning(self, "Phone setup", f"Install the updated requirements first. {exc}")
            return
        modes = self._phone_scan_modes()
        if not modes:
            QMessageBox.warning(self, "Phone setup", "Enable OCR or a detector in PC Settings first.")
            return
        receiver = InternetPhone(
            self.active_inspection_id or self.inspection_folder.name, self.inspection_folder,
            scan_modes=modes,
            on_photo=lambda path: self.mobile_photo_received.emit(str(path), receiver.inspection_id),
        )
        self._mobile_receiver = receiver
        dialog = self._phone_dialog = QDialog(self)
        dialog.setWindowTitle("Connect phone over internet")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Open this address on your phone"))
        url = QLabel(PHONE_URL)
        url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(url)
        number = QLabel()
        number.setAlignment(Qt.AlignmentFlag.AlignCenter)
        number.setStyleSheet("font-size:32px; font-weight:bold; letter-spacing:4px; padding:10px")
        layout.addWidget(number)
        status = QLabel()
        status.setMinimumWidth(390)
        status.setWordWrap(True)
        layout.addWidget(status)
        approve = QPushButton("Matching check • Allow this phone")
        approve.clicked.connect(lambda: receiver.approved.set())
        layout.addWidget(approve)
        layout.addWidget(QLabel("One encrypted photo per session • 10 minute limit"))
        stop = QPushButton("Stop phone")
        stop.clicked.connect(dialog.reject)
        layout.addWidget(stop)
        timer = QTimer(dialog)

        def refresh():
            if self._mobile_receiver is not receiver:
                timer.stop()
                return
            number.setText(receiver.check or receiver.code)
            status.setText(receiver.status)
            approve.setVisible(bool(receiver.check) and not receiver.approved.is_set())
            if receiver.done:
                timer.stop()
                if not dialog.isVisible():
                    self.stop_phone()
                    self.info_label.setText(receiver.status)

        timer.timeout.connect(refresh)
        timer.start(300)
        dialog.finished.connect(self.stop_phone)
        self.stop_phone_button.show()
        refresh()
        dialog.show()
        receiver.start()

    def connect_phone(self) -> None:
        if self._phone_dialog is not None:
            self._phone_dialog.show()
            self._phone_dialog.raise_()
            return
        if not self._ensure_inspection_workspace():
            return
        receiver = None
        try:
            import io
            import qrcode

            receiver = MobileTransferServer(
                self.active_inspection_id or self.inspection_folder.name,
                self.inspection_folder,
                scan_modes=self._phone_scan_modes(),
                on_photo=lambda path: self.mobile_photo_received.emit(
                    str(path), receiver.inspection_id
                ),
            )
            url = receiver.start()
            qr_image = qrcode.make(url)
            image_buffer = io.BytesIO()
            qr_image.save(image_buffer, format="PNG")
            qr_pixmap = QPixmap()
            if not qr_pixmap.loadFromData(image_buffer.getvalue(), "PNG"):
                raise RuntimeError("The QR code could not be displayed.")
        except Exception as exc:
            if receiver is not None:
                receiver.stop()
            QMessageBox.warning(self, "Phone connection unavailable", str(exc))
            return

        self._mobile_receiver = receiver
        dialog = QDialog(self)
        self._phone_dialog = dialog
        dialog.setWindowTitle("Same Wi-Fi · QR code / IP address")
        dialog.setMinimumWidth(440)
        dialog_layout = QVBoxLayout(dialog)
        heading = QLabel("Scan with your phone")
        heading.setObjectName("section_title")
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dialog_layout.addWidget(heading)
        qr_label = QLabel()
        qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_label.setPixmap(qr_pixmap.scaled(
            264, 264, Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        ))
        dialog_layout.addWidget(qr_label)
        instructions = QLabel(
            "Join the same trusted private Wi-Fi as this PC. Scan the QR in Panel Guard "
            "Companion, or use your phone browser. If it cannot connect, select a "
            "different PC network address below and scan again."
        )
        instructions.setWordWrap(True)
        instructions.setObjectName("muted")
        dialog_layout.addWidget(instructions)
        url_label = QLabel(url)
        url_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        url_label.setWordWrap(True)
        url_label.setObjectName("muted")
        dialog_layout.addWidget(url_label)
        from urllib.parse import urlsplit
        address_picker = QComboBox()
        address_picker.setAccessibleName("PC network address")
        current_host = urlsplit(url).hostname
        addresses = list(dict.fromkeys([current_host, *discover_lan_addresses()]))
        for address in addresses:
            if address:
                address_picker.addItem(address)
        dialog_layout.addWidget(QLabel("PC network address"))
        dialog_layout.addWidget(address_picker)

        def change_address(host):
            try:
                link = receiver.pairing_url(host)
                buffer = io.BytesIO()
                qrcode.make(link).save(buffer, format="PNG")
                pixmap = QPixmap()
                if not pixmap.loadFromData(buffer.getvalue(), "PNG"):
                    raise RuntimeError("Could not draw the pairing QR.")
                qr_label.setPixmap(pixmap.scaled(
                    264, 264, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.FastTransformation,
                ))
                url_label.setText(link)
            except (ValueError, RuntimeError, OSError) as exc:
                QMessageBox.warning(dialog, "Phone connection unavailable", str(exc))

        address_picker.currentTextChanged.connect(change_address)
        copy_button = QPushButton("Copy phone link")
        copy_button.setObjectName("secondary")
        copy_button.clicked.connect(lambda: QApplication.clipboard().setText(url_label.text()))
        dialog_layout.addWidget(copy_button)
        warning = QLabel("Anyone with this link can send photos. Choose Stop phone when finished.")
        warning.setWordWrap(True)
        warning.setStyleSheet("color: #92400e;")
        dialog_layout.addWidget(warning)
        close_button = QPushButton("Stop phone")
        close_button.clicked.connect(dialog.reject)
        dialog_layout.addWidget(close_button)
        dialog.finished.connect(self.stop_phone)
        self.stop_phone_button.show()
        dialog.show()

    def _activate_for_file_dialog(self) -> None:
        """Bring the desktop window forward so native Windows pickers are visible."""
        self.raise_()
        self.activateWindow()
        QApplication.processEvents()

    def _drop_paths(self, event):
        if self._current_tool != "upload" or self._worker is not None or not self.add_button.isEnabled():
            return []
        return [url.toLocalFile() for url in event.mimeData().urls()
                if url.isLocalFile() and Path(url.toLocalFile()).suffix.lower()
                in {".jpg", ".jpeg", ".png", ".bmp", ".webp"}]

    def dragEnterEvent(self, event):
        if self._drop_paths(event):
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()

    def dropEvent(self, event):
        paths = self._drop_paths(event)
        if paths:
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            self._import_photos(paths)

    def add_photographs(self) -> None:
        # Bring the app forward before opening the system picker. On Windows,
        # this prevents the dialog from appearing behind the main window.
        self._activate_for_file_dialog()
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Choose panel photographs", "",
            "Panel photographs (*.jpg *.jpeg *.png *.bmp *.webp);;All files (*.*)"
        )
        if paths:
            self._import_photos(paths)

    def _import_photos(self, paths):
        if self.inspection_folder is None and not self._ensure_inspection_workspace():
            return

        imported, errors = 0, []
        last_added_row = -1
        for source in paths:
            try:
                saved = import_original_image(source, self.inspection_folder / "originals")
                add_inspection_photo(self.inspection_folder.name, str(saved))
                item = QListWidgetItem(saved.name)
                item.setData(Qt.ItemDataRole.UserRole, str(saved))
                self.file_list.addItem(item)
                last_added_row = self.file_list.count() - 1
                imported += 1
            except (OSError, ValueError, sqlite3.Error) as exc:
                errors.append(f"{source}: {exc}")

        self._update_photo_state()
        if imported and last_added_row >= 0:
            # Always select the newest import, even when an older photo was
            # already selected, then show it immediately instead of requiring
            # the user to navigate to Preview manually.
            self.file_list.setCurrentRow(last_added_row)
            self._sync_preview_photo_selector()
            if hasattr(self, "upload_status_label"):
                self.upload_status_label.setText(
                    f"Photos in this inspection · {self.file_list.count()}"
                )
            self._focus_blueprint_section("preview")

        if errors:
            QMessageBox.warning(self, "Some photos were not imported", "\n".join(errors[:8]))
        elif imported:
            self.info_label.setText(
                f"Added {imported} {'photo' if imported == 1 else 'photos'}. Select Scan labels to read the markings."
            )

    def _update_detector_state(self):
        available = getattr(self, "runtime_available", set())
        yolo = self.detector_choice.currentData() == "yolo"
        ready = panel_weights().is_file() if yolo else "Grounding DINO" in available
        defect_ready = configured_defect_model_path().is_file()
        idle = self._worker is None or not self._worker.isRunning()
        self.detector_choice.setEnabled(idle)
        if not ready and yolo:
            hint = f"Choose Grounding DINO or supply trusted panel weights at {panel_weights()}."
        elif not ready:
            hint = "Waiting for Grounding DINO. Check the engine status in Settings if this persists."
        elif not self.file_list.count():
            hint = "Choose a photo to scan."
        else:
            hint = "Review all suggestions. A photo cannot confirm a defect or establish safety."
        self.wire_status.setText(hint)
        self.wire_hint.setText(
            "Cable close-ups only. Burn marks and exposed copper are outside this model’s trained classes."
            if defect_ready else
            "Defect detection is unavailable: no validated cable-defect checkpoint is installed. "
            "The fuse-only component model cannot detect cable defects."
        )
        self.component_button.setEnabled(bool(self.file_list.count() and ready and idle))
        self.component_button.setToolTip(hint)
        defect_hint = (
            "Cable-defect checkpoint and supported MVTec cable classes are available."
            if defect_ready else
            "Defect checkpoint unavailable. Train or supply a validated cable-defect model."
        )
        self.wire_scan_button.setEnabled(bool(self.file_list.count() and defect_ready and idle))
        self.wire_scan_button.setToolTip(defect_hint)

    def _update_photo_state(self) -> None:
        count = self.file_list.count()
        self.count_label.setText(f"{count} {'photo' if count == 1 else 'photos'}")
        self.session_label.setText("READY FOR REVIEW" if count else "NO PHOTOS")
        ocr_ready = count > 0 and "Tesseract OCR" in getattr(self, "runtime_available", {"Tesseract OCR"})
        self.ocr_button.setEnabled(ocr_ready)
        hint = ("Read labels in the selected photo" if ocr_ready else
                "Check Tesseract OCR in Settings" if count else "Choose a photo first")
        self.ocr_button.setToolTip(hint)
        self.rescan_button.setToolTip(hint)
        self.rescan_button.setEnabled(ocr_ready)
        self.rescan_button.setText("Scan again" if self._current_image_key() in self.ocr_results_by_image else "Scan labels")
        self.batch_ocr_button.setEnabled(ocr_ready)
        if hasattr(self, "preview_photo_selector"):
            self.preview_photo_selector.setEnabled(count > 0)
        if hasattr(self, "preview_add_button"):
            self.preview_add_button.setEnabled(
                self._worker is None or not self._worker.isRunning()
            )
        self.full_batch_button.setEnabled(ocr_ready)
        self._update_detector_state()
        ready = "Qwen3-VL 2B" in getattr(self, "runtime_available", set())
        self.vision_button.setEnabled(count > 0 and ready)
        self.vision_button.setToolTip("Runs locally" if ready else "Check Qwen3-VL 2B in Settings")
        self.reference_run_button.setEnabled(ocr_ready)
        if hasattr(self, "blueprint_compare_button"):
            self.blueprint_compare_button.setEnabled(count > 0)
        current_key = self._current_image_key()
        self.compare_button.setEnabled(
            bool(self.reference_path) and current_key in self.ocr_results_by_image
        )
        self.qc_button.setEnabled(current_key in self.ocr_results_by_image)
        can_export = count > 0 and self.inspection_folder is not None
        self.export_pdf_button.setEnabled(can_export)
        self.export_json_button.setEnabled(can_export)

    def export_active_report(self, format_name: str) -> None:
        if self.inspection_folder is None or self.file_list.count() == 0:
            return
        title = self.current_inspection_title or self.inspection_folder.name
        extension = ".pdf" if format_name == "pdf" else ".json"
        default_name = safe_report_stem(title) + "_report" + extension
        file_filter = "PDF report (*.pdf)" if format_name == "pdf" else "JSON report (*.json)"
        path, _ = QFileDialog.getSaveFileName(
            self, "Export inspection report", str(Path.home() / default_name), file_filter
        )
        if not path:
            return
        try:
            report = build_inspection_report(self.inspection_folder.name)
            output = (
                export_inspection_pdf(report, path)
                if format_name == "pdf"
                else export_inspection_json(report, path)
            )
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Report export failed", str(exc))
            return
        self.info_label.setText(f"Report exported successfully: {output.name}")

    def _start_background_task(
        self, task, busy_button, busy_text, normal_text, on_success, on_failure,
        *, pass_progress: bool = False,
    ) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        for widget in (
            self.add_button, self.ocr_button, self.batch_ocr_button, self.full_batch_button, self.reference_button,
            self.reference_photo_button, self.compare_button, self.qc_button, self.component_button, self.wire_scan_button, self.detector_choice, self.vision_button, self.file_list,
            self.preview_add_button, self.rescan_button, self.preview_photo_selector,
            self.reference_run_button, self.blueprint_compare_button,
            self.export_pdf_button, self.export_json_button,
        ):
            widget.setEnabled(False)
        busy_button.setText(busy_text)
        if busy_button is self.ocr_button:
            self.rescan_button.setText("Scanning…")
        self.processing_status_label.setText("PROCESSING · LOCAL WORKER RUNNING")
        self.processing_progress.setRange(0, 0)
        self.processing_progress.setFormat("Processing locally…")
        self.info_label.setText("Working locally. The window remains responsive.")
        worker = TaskWorker(task, self, pass_progress=pass_progress)
        worker.progress.connect(self._handle_task_progress)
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

    @Slot(str, int, int, str)
    def _handle_task_progress(self, stage: str, index: int, total: int, filename: str) -> None:
        self.info_label.setText(
            f"Photo {index}/{total} · {stage} — processing locally."
        )
        self.processing_status_label.setText(f"PROCESSING · {stage.upper()} · {filename}")
        self.processing_progress.setRange(0, 100)
        self.processing_progress.setValue(
            max(0, min(100, int(index * 100 / total))) if total else 0
        )
        self.processing_progress.setFormat(f"Photo {index} of {total}")

    @Slot(object)
    def _handle_task_success(self, result) -> None:
        self.processing_status_label.setText("COMPLETE · RESULTS SAVED LOCALLY")
        self.processing_progress.setRange(0, 100)
        self.processing_progress.setValue(100)
        self.processing_progress.setFormat("Processing complete")
        if self._worker_success_callback is not None:
            self._worker_success_callback(result)

    @Slot(str)
    def _handle_task_failure(self, message: str) -> None:
        self.processing_status_label.setText("FAILED · REVIEW THE ERROR MESSAGE")
        self.processing_progress.setRange(0, 100)
        self.processing_progress.setValue(0)
        self.processing_progress.setFormat("Processing failed")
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
        self.reference_photo_button.setEnabled(True)
        self._update_photo_state()
        self._next_mobile_scan()

    def _invalidate_saved_review(self, image_key: str, *, clear_comparison: bool = False) -> None:
        """Remove derived QC output; old reviewer decisions remain fingerprinted in the audit store."""
        if self.inspection_folder is None:
            return
        stem = Path(image_key).stem
        results_dir = self.inspection_folder / "results"
        qc_path = qc_review_file_path(image_key, results_dir)
        qc_path.unlink(missing_ok=True)
        self.qc_review_payload_by_image.pop(image_key, None)
        if clear_comparison:
            comparison_path = results_dir / f"{stem}_ocr_reference_comparison.json"
            overlay_path = results_dir / f"{stem}_comparison_overlay.png"
            comparison_path.unlink(missing_ok=True)
            overlay_path.unlink(missing_ok=True)
            self.comparison_output_by_image.pop(image_key, None)
            self.comparison_payload_by_image.pop(image_key, None)
            if self.result_overlay_mode_by_image.get(image_key) == "comparison":
                self.result_overlay_mode_by_image[image_key] = (
                    "components" if self.component_overlay_by_image.get(image_key) else "ocr"
                )
            if self._current_image_key() == image_key:
                self._refresh_results_view(image_key)

    def _invalidate_vision_review(self, image_key: str) -> None:
        """Remove stale visual output when its OCR/reference context changes."""
        if self.inspection_folder is None:
            return
        path = vision_review_file_path(image_key, self.inspection_folder / "results")
        path.unlink(missing_ok=True)
        self.vision_review_html_by_image.pop(image_key, None)
        self.vision_review_payload_by_image.pop(image_key, None)
        if self._current_image_key() == image_key:
            self._display_vision_review(None, None)

    def _display_qc_review(self, image_key: str | None, review: dict | None) -> None:
        """Render one photo's QC findings and overlay matching saved review decisions."""
        if image_key is None or review is None or self.inspection_folder is None:
            self.qc_review_payload_by_image.pop(image_key, None) if image_key else None
            self.qc_review_table.setRowCount(0)
            self.qc_review_summary.setText(
                "Run QC review after OCR. Select an individual prompt to record a review decision."
            )
            self.qc_reviewer_input.clear()
            self.qc_note_input.clear()
            self.qc_mark_reviewed_button.setEnabled(False)
            self.qc_reopen_button.setEnabled(False)
            return

        try:
            decisions = list_qc_finding_reviews(
                self.inspection_folder.name, Path(image_key).name
            )
            review = apply_qc_review_decisions(review, decisions)
        except sqlite3.Error as exc:
            QMessageBox.warning(self, "Could not load review decisions", str(exc))

        self.qc_review_payload_by_image[image_key] = review
        summary = review.get("summary") or {}
        reviewed = int(summary.get("reviewed_count", 0) or 0)
        total = int(summary.get("finding_count", 0) or 0)
        open_count = int(summary.get("open_count", max(0, total - reviewed)) or 0)
        percent = int(summary.get("review_completion_percent", 100 if total == 0 else 0) or 0)
        self.qc_review_summary.setText(
            f"Review progress: {reviewed}/{total} reviewed ({percent}%) · {open_count} open. "
            "A reviewed prompt is a recorded human decision, not a confirmed electrical finding."
        )

        findings = [item for item in (review.get("findings") or []) if isinstance(item, dict)]
        self.qc_review_table.blockSignals(True)
        self.qc_review_table.setRowCount(len(findings))
        for row, finding in enumerate(findings):
            values = (
                str(finding.get("id") or ""),
                str(finding.get("code") or ""),
                str(finding.get("review_status") or "OPEN"),
                str(finding.get("evidence") or ""),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0:
                    cell.setData(Qt.ItemDataRole.UserRole, values[0])
                self.qc_review_table.setItem(row, column, cell)
            self.qc_review_table.setRowHeight(row, 48)
        self.qc_review_table.blockSignals(False)

        if findings:
            self.qc_review_table.setCurrentCell(0, 0)
        else:
            self._on_qc_finding_selected()
        self.qc_review_table.resizeRowsToContents()
        # setCurrentCell may not emit a selection signal when the same row stays selected.
        self._on_qc_finding_selected()

    def _selected_qc_finding(self) -> dict | None:
        image_key = self._current_image_key()
        if image_key is None:
            return None
        review = self.qc_review_payload_by_image.get(image_key)
        row = self.qc_review_table.currentRow()
        if review is None or row < 0:
            return None
        item = self.qc_review_table.item(row, 0)
        finding_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        return next(
            (finding for finding in review.get("findings", [])
             if finding.get("id") == finding_id),
            None,
        )

    def _on_qc_finding_selected(self) -> None:
        finding = self._selected_qc_finding()
        if finding is None:
            self.qc_reviewer_input.clear()
            self.qc_note_input.clear()
            self.qc_mark_reviewed_button.setEnabled(False)
            self.qc_reopen_button.setEnabled(False)
            return
        self.qc_reviewer_input.setText(str(finding.get("reviewer") or ""))
        self.qc_note_input.setPlainText(str(finding.get("review_note") or ""))
        status = str(finding.get("review_status") or "OPEN").upper()
        self.qc_mark_reviewed_button.setEnabled(status != "REVIEWED")
        self.qc_reopen_button.setEnabled(status == "REVIEWED")

    def _save_selected_qc_decision(self, status: str) -> None:
        finding = self._selected_qc_finding()
        image_key = self._current_image_key()
        if finding is None or image_key is None or self.inspection_folder is None:
            return
        try:
            save_qc_finding_review(
                self.inspection_folder.name,
                Path(image_key).name,
                str(finding.get("id") or ""),
                str(finding.get("fingerprint") or ""),
                status=status,
                reviewer=self.qc_reviewer_input.text(),
                note=self.qc_note_input.toPlainText(),
            )
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not save review decision", str(exc))
            return

        payload = self.qc_review_payload_by_image.get(image_key)
        row_id = finding.get("id")
        self._display_qc_review(image_key, payload)
        for row in range(self.qc_review_table.rowCount()):
            item = self.qc_review_table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == row_id:
                self.qc_review_table.setCurrentCell(row, 0)
                break
        self.info_label.setText(
            "QC finding marked reviewed." if status == "REVIEWED"
            else "QC finding reopened for review."
        )

    def run_qc_review(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = str(item.data(Qt.ItemDataRole.UserRole))
        ocr_json = self.ocr_results_by_image.get(image_key)
        if ocr_json is None:
            QMessageBox.information(self, "Read text first", "Choose Scan labels before QC review.")
            return
        results_dir = self.inspection_folder / "results"
        comparison_path = results_dir / f"{Path(image_key).stem}_ocr_reference_comparison.json"
        usable_comparison = comparison_path if comparison_path.is_file() else None

        def task():
            review = build_qc_review(ocr_json, usable_comparison)
            saved = save_qc_review(review, qc_review_file_path(image_key, results_dir))
            return review, saved

        def on_success(result):
            review, saved_path = result
            if self._current_image_key() == image_key:
                self._display_qc_review(image_key, review)
                self._focus_section(3)
            count = int((review.get("summary") or {}).get("finding_count", 0))
            self.info_label.setText(
                f"QC review saved: {count} review prompt(s) for {Path(image_key).name}. "
                "Verify each prompt against the original photograph."
            )

        def on_failure(message):
            QMessageBox.warning(self, "QC review could not run", message)
            self.info_label.setText("QC review did not complete. Existing OCR and reference results were kept.")

        self._start_background_task(
            task, self.qc_button, "Reviewing…", "Run QC review", on_success, on_failure,
        )

    def run_vision_review(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = str(item.data(Qt.ItemDataRole.UserRole))
        results_dir = self.inspection_folder / "results"
        stem = Path(image_key).stem
        ocr_path = results_dir / f"{stem}_ocr.json"
        comparison_path = results_dir / f"{stem}_ocr_reference_comparison.json"
        usable_ocr = ocr_path if ocr_path.is_file() else None
        usable_comparison = comparison_path if comparison_path.is_file() else None

        def task():
            return run_vision_review(
                image_key, results_dir, usable_ocr, usable_comparison
            )

        def on_success(result):
            payload, saved_path = result
            self.vision_review_payload_by_image[image_key] = payload
            if self._current_image_key() == image_key:
                self._display_vision_review(image_key, payload)
                self._focus_section(5)
            count = len(payload.get("observations") or [])
            self.info_label.setText(
                f"Local Qwen3-VL review saved for {Path(image_key).name}: "
                f"{count} visual observation(s) · JSON: {Path(saved_path).name}. "
                "Verify each on the original photo."
            )

        def on_failure(message):
            QMessageBox.warning(self, "Visual AI review unavailable", message)
            self.info_label.setText(
                "Visual AI review did not complete. Existing OCR, reference and QC results were kept."
            )

        self._start_background_task(
            task, self.vision_button, "Reviewing locally…",
            "Review photo with Qwen3-VL", on_success, on_failure,
        )

    def _display_vision_review(self, image_key: str | None, payload: dict | None) -> None:
        """Display local model observations with their persisted human decisions."""
        if image_key is None or payload is None or self.inspection_folder is None:
            self.vision_results.setHtml(
                "<html><body><p>No visual AI observations are available for this photograph yet.</p></body></html>"
            )
            self.vision_observation_selector.blockSignals(True)
            self.vision_observation_selector.clear()
            self.vision_observation_selector.blockSignals(False)
            self.vision_observation_selector.setEnabled(False)
            self.vision_reviewer_input.clear()
            self.vision_note_input.clear()
            self.vision_confirm_button.setEnabled(False)
            self.vision_dismiss_button.setEnabled(False)
            self.vision_reopen_button.setEnabled(False)
            self._displayed_vision_payload = None
            return

        try:
            decisions = list_vision_observation_reviews(
                self.inspection_folder.name, Path(image_key).name
            )
        except sqlite3.Error as exc:
            QMessageBox.warning(self, "Could not load visual review decisions", str(exc))
            decisions = []
        reviewed_payload = apply_vision_review_decisions(payload, decisions)
        self.vision_review_payload_by_image[image_key] = payload
        self.vision_review_html_by_image[image_key] = render_vision_review_html(reviewed_payload)
        self.vision_results.setHtml(self.vision_review_html_by_image[image_key])

        selected_id = (
            self.vision_observation_selector.currentData()
            if self.vision_observation_selector.count() else None
        )
        self._displayed_vision_payload = reviewed_payload
        self.vision_observation_selector.blockSignals(True)
        self.vision_observation_selector.clear()
        for index, observation in enumerate(reviewed_payload.get("observations") or [], start=1):
            label = str(observation.get("observation") or "Visual observation").strip()
            if len(label) > 72:
                label = label[:69] + "..."
            self.vision_observation_selector.addItem(
                f"{index}. [{observation.get('review_status', 'OPEN')}] "
                f"{str(observation.get('category') or 'observation').upper()} · {label}",
                observation.get("id"),
            )
        if selected_id:
            selected_index = self.vision_observation_selector.findData(selected_id)
            if selected_index >= 0:
                self.vision_observation_selector.setCurrentIndex(selected_index)
        self.vision_observation_selector.blockSignals(False)
        self.vision_observation_selector.setEnabled(self.vision_observation_selector.count() > 0)
        self._on_vision_observation_selected()

    def _selected_vision_observation(self) -> dict | None:
        payload = getattr(self, "_displayed_vision_payload", None)
        observation_id = self.vision_observation_selector.currentData()
        if not isinstance(payload, dict) or not observation_id:
            return None
        return next(
            (row for row in payload.get("observations", []) if row.get("id") == observation_id),
            None,
        )

    def _on_vision_observation_selected(self, *_args) -> None:
        observation = self._selected_vision_observation()
        if observation is None:
            self.vision_reviewer_input.clear()
            self.vision_note_input.clear()
            self.vision_confirm_button.setEnabled(False)
            self.vision_dismiss_button.setEnabled(False)
            self.vision_reopen_button.setEnabled(False)
            return
        self.vision_reviewer_input.setText(str(observation.get("reviewer") or ""))
        self.vision_note_input.setPlainText(str(observation.get("review_note") or ""))
        status = str(observation.get("review_status") or "OPEN").upper()
        self.vision_confirm_button.setEnabled(status != "CONFIRMED")
        self.vision_dismiss_button.setEnabled(status != "DISMISSED")
        self.vision_reopen_button.setEnabled(status != "OPEN")

    def _save_selected_vision_decision(self, status: str) -> None:
        observation = self._selected_vision_observation()
        image_key = self._current_image_key()
        if observation is None or image_key is None or self.inspection_folder is None:
            return
        try:
            save_vision_observation_review(
                self.inspection_folder.name,
                Path(image_key).name,
                str(observation.get("id") or ""),
                str(observation.get("fingerprint") or ""),
                status=status,
                reviewer=self.vision_reviewer_input.text(),
                note=self.vision_note_input.toPlainText(),
            )
        except (ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not save visual review decision", str(exc))
            return
        self._display_vision_review(
            image_key, self.vision_review_payload_by_image.get(image_key)
        )
        self.info_label.setText(
            "Visual observation confirmed." if status == "CONFIRMED"
            else "Visual observation dismissed." if status == "DISMISSED"
            else "Visual observation reopened for review."
        )

    def run_full_batch_inspection(self) -> None:
        """Run OCR, optional reference matching and QC for every imported photo."""
        if self.inspection_folder is None or self.file_list.count() == 0:
            return
        image_paths = [
            str(self.file_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.file_list.count())
        ]
        output_dir = self.inspection_folder / "results"
        reference_path = self.reference_path

        def on_success(batch):
            for item in batch.get("results", []):
                image_key = str(item["image_path"])
                ocr_result = item.get("ocr")
                if ocr_result is None:
                    if item.get("previous_scan_kept"):
                        continue
                    self.result_overlay_mode_by_image.pop(image_key, None)
                    self._invalidate_vision_review(image_key)
                    self.ocr_results_by_image.pop(image_key, None)
                    self.ocr_text_by_image.pop(image_key, None)
                    self.ocr_html_by_image.pop(image_key, None)
                    self.comparison_output_by_image.pop(image_key, None)
                    self.comparison_payload_by_image.pop(image_key, None)
                    self.qc_review_payload_by_image.pop(image_key, None)
                    continue
                self._invalidate_vision_review(image_key)
                self.qc_review_payload_by_image.pop(image_key, None)
                self.ocr_results_by_image[image_key] = ocr_result["json_path"]
                self.ocr_text_by_image[image_key] = ocr_result.get("text", "")
                self.ocr_html_by_image[image_key] = render_ocr_result_html(ocr_result)
                self.result_overlay_mode_by_image[image_key] = (
                    "components" if self.component_overlay_by_image.get(image_key) else "ocr"
                )

                comparison = item.get("comparison")
                if comparison:
                    self.comparison_payload_by_image[image_key] = comparison["report"]
                    self.comparison_output_by_image[image_key] = render_comparison_result_html(
                        comparison["report"], comparison["path"], ocr_result["json_path"]
                    )
                    self.result_overlay_mode_by_image[image_key] = "comparison"
                else:
                    self.comparison_output_by_image.pop(image_key, None)
                    self.comparison_payload_by_image.pop(image_key, None)

                qc = item.get("qc")
                if qc:
                    self.qc_review_payload_by_image[image_key] = qc["review"]

            current_key = self._current_image_key()
            if current_key:
                self.results.setHtml(self.ocr_html_by_image.get(
                    current_key,
                    "<html><body><p>OCR was not completed for this photograph.</p></body></html>",
                ))
                self.comparison_results.setHtml(self.comparison_output_by_image.get(
                    current_key,
                    "<html><body><p>No reference comparison is available. Select a CSV/XLSX reference and run the full inspection again.</p></body></html>",
                ))
                self._display_qc_review(
                    current_key, self.qc_review_payload_by_image.get(current_key)
                )
                self.preview_mode = "marked" if reference_path is not None else "original"
                current_item = self.file_list.currentItem()
                if current_item is not None:
                    self.show_preview(current_item)
                self._focus_section(7)
                if self.result_overlay_mode_by_image.get(current_key) == "comparison":
                    self._open_marks("comparison")

            self._update_photo_state()
            summary = batch.get("summary") or {}
            total = int(summary.get("total", len(image_paths)))
            ocr_ok = int(summary.get("ocr_success_count", 0))
            compare_ok = int(summary.get("comparison_success_count", 0))
            compare_total = int(summary.get("comparison_attempted_count", 0))
            qc_ok = int(summary.get("qc_success_count", 0))
            self.info_label.setText(
                verdict_text(build_verdict(batch))
                + f" (OCR {ocr_ok}/{total} · reference checks {compare_ok}/{compare_total}"
                f" · QC {qc_ok}/{total}; details saved in batch_inspection_summary.json.)"
            )
            errors = batch.get("errors") or []
            if errors:
                details = "\n".join(
                    f"{Path(error['image_path']).name} [{error['stage']}]: {error['error']}"
                    for error in errors[:10]
                )
                if len(errors) > 10:
                    details += f"\n…and {len(errors) - 10} more issue(s)."
                QMessageBox.warning(
                    self, "Inspection completed with issues",
                    "Successful results were kept; review these stage-specific issues:\n\n" + details,
                )

        def on_failure(message):
            self._focus_blueprint_section("reference")
            QMessageBox.warning(self, "Full inspection could not run", message)
            self.info_label.setText(
                "Full inspection did not complete. Previously saved results were kept."
            )

        def run(progress):
            self._verify_reference(reference_path, output_dir.parent)
            return run_batch_inspection(
                image_paths, output_dir, reference_path=reference_path,
                progress_callback=progress,
            )

        self._start_background_task(
            run, self.full_batch_button, "Processing inspection…",
            "Process entire inspection", on_success, on_failure,
            pass_progress=True,
        )

    def run_batch_ocr(self) -> None:
        """Read every imported photograph in one background task."""
        if self.inspection_folder is None or self.file_list.count() == 0:
            return
        image_paths = [
            str(self.file_list.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(self.file_list.count())
        ]
        output_dir = self.inspection_folder / "results"

        def on_success(batch):
            for item in batch.get("results", []):
                image_key = str(item["image_path"])
                result = item["result"]
                self._invalidate_saved_review(image_key, clear_comparison=True)
                self._invalidate_vision_review(image_key)
                self.ocr_results_by_image[image_key] = result["json_path"]
                self.ocr_text_by_image[image_key] = result["text"]
                self.ocr_html_by_image[image_key] = render_ocr_result_html(result)
                self.result_overlay_mode_by_image[image_key] = (
                    "components" if self.component_overlay_by_image.get(image_key) else "ocr"
                )

            current_key = self._current_image_key()
            if current_key in self.ocr_html_by_image:
                self.results.setHtml(self.ocr_html_by_image[current_key])
                self.comparison_results.setHtml(
                    "<html><body><p>Reference comparison needs to be run again after new OCR.</p></body></html>"
                )
                self._display_qc_review(current_key, None)
                self.preview_mode = "original"
                current_item = self.file_list.currentItem()
                if current_item is not None:
                    self.show_preview(current_item)
                self._focus_section(7)
            self._update_photo_state()

            succeeded = int(batch.get("success_count", 0))
            failed = int(batch.get("failure_count", 0))
            total = int(batch.get("total", len(image_paths)))
            self.info_label.setText(
                f"Batch OCR complete: {succeeded}/{total} photo(s) read; "
                f"{failed} failed. Check each result against its original photograph."
            )
            errors = batch.get("errors") or []
            if errors:
                details = "\n".join(
                    f"{Path(item['image_path']).name}: {item['error']}"
                    for item in errors[:8]
                )
                if len(errors) > 8:
                    details += f"\n…and {len(errors) - 8} more."
                QMessageBox.warning(
                    self, "Some photographs could not be read",
                    "The batch continued and successful results were saved.\n\n" + details,
                )

        def on_failure(message):
            QMessageBox.warning(self, "Batch OCR could not run", message)
            self.info_label.setText(
                "Batch OCR did not complete. Previously saved results were kept."
            )

        self._start_background_task(
            lambda: run_batch_ocr(image_paths, output_dir),
            self.batch_ocr_button, "Reading all…", "Read all photos (OCR)",
            on_success, on_failure,
        )

    def run_ocr(self, *, mobile=None) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        output_dir = self.inspection_folder / "results"

        photo_number = self.file_list.currentRow() + 1

        sideways = self.sideways_labels.isChecked()

        def scan():
            if mobile:
                mobile.update_scan(image_key, "scanning", photo=photo_number)
            options = {"sideways": True} if sideways else {}
            result = run_tesseract_ocr(image_key, output_dir, **options)
            if mobile:
                mobile.publish_scan(image_key, result)
            return result

        def on_success(result):
            self._invalidate_saved_review(image_key, clear_comparison=True)
            self._invalidate_vision_review(image_key)
            self.ocr_results_by_image[image_key] = result["json_path"]
            self.ocr_text_by_image[image_key] = result["text"]
            self.ocr_html_by_image[image_key] = render_ocr_result_html(result)
            self.result_overlay_mode_by_image[image_key] = "ocr"
            self._refresh_results_view(image_key)
            if self._current_image_key() == image_key:
                self.results.setHtml(self.ocr_html_by_image[image_key])
                self.comparison_results.setHtml(
                    "<html><body><p>Reference comparison needs to be run again after new OCR.</p></body></html>"
                )
                self._display_qc_review(image_key, None)
                self.preview_mode = "original"
                current_item = self.file_list.currentItem()
                if current_item is not None:
                    self.show_preview(current_item)
                if self._current_tool == "preview":
                    self._focus_blueprint_section("labels")
                self._update_photo_state()
            count = result["word_count"]
            self.info_label.setText(
                f"{count} candidate {'reading' if count == 1 else 'readings'}. Verify against the photo."
                if count else "No clear labels found. Try a closer, sharper photo."
            )

        def on_failure(message):
            if mobile:
                mobile.update_scan(image_key, "failed", message="Scan failed. Check Tesseract in PC Settings.")
            else:
                QMessageBox.warning(self, "Could not read text", message)
            self.info_label.setText("Text reading did not complete. Check the Tesseract status in Settings.")

        self._start_background_task(
            scan,
            self.ocr_button, "Reading…", "Scan labels", on_success, on_failure,
        )

    def run_component_scan(self, *, wire_review=False, mobile=None, engine=None) -> None:
        item = self.file_list.currentItem()
        if item is None or self.inspection_folder is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        output_dir = self.inspection_folder / "results"

        engine = engine or self.detector_choice.currentData()
        confidence = self.component_confidence.value() / 100
        photo_number = self.file_list.currentRow() + 1

        def task():
            if mobile:
                mobile.update_scan(image_key, "scanning", photo=photo_number)
            if wire_review:
                result = scan_defects(image_key, output_dir, confidence_threshold=confidence)
            else:
                result = scan_components(
                    image_key, output_dir, engine=engine, wire_review=False,
                    confidence_threshold=confidence,
                )
            if mobile:
                mobile.publish_detections(image_key, *result)
            return result

        def on_success(result):
            proposals, overlay_path, detector_name = result
            self.proposals_by_image[image_key] = proposals
            if self._current_image_key() == image_key:
                self._update_wire_findings(proposals)
            save_warning = ""
            try:
                save_component_suggestions(
                    image_key, proposals, output_dir, overlay_path,
                    detector_name=detector_name,
                )
            except (OSError, TypeError, ValueError) as exc:
                save_warning = " These suggestions could not be saved for future reports."
                if not mobile:
                    QMessageBox.warning(self, "Could not save component suggestions", f"{save_warning.strip()}\n\n{exc}")
            output_text = render_component_result_html(proposals, overlay_path, detector_name)
            self.component_output_by_image[image_key] = output_text
            self.component_overlay_by_image[image_key] = str(overlay_path)
            self.component_count_by_image[image_key] = len(proposals)
            self.result_overlay_mode_by_image[image_key] = "components"
            if self._current_image_key() == image_key:
                self.preview_mode = "marked"
                self.show_preview(item)
                self.component_results.setHtml(output_text)
                self._focus_blueprint_section("defect_details" if wire_review else "defects")
                if not mobile:
                    self._open_marks("components")
            self.info_label.setText(
                f"{detector_name} suggested {len(proposals)} region(s). Review the original photo.{save_warning}"
            )

        def on_failure(message):
            self.component_results.setPlainText(message)
            if mobile:
                mobile.update_scan(image_key, "failed", message="Scan failed. Check the detector on the PC.")
                self.info_label.setText("Phone scan failed. Check the detector in Settings.")
            else:
                QMessageBox.warning(self, "Component suggestions unavailable", message)

        self._start_background_task(
            task, self.wire_scan_button if wire_review else self.component_button, "Scanning…",
            "Scan for visible damage" if wire_review else "Detect components", on_success, on_failure,
        )

    def _attach_reference_to_workspace(self) -> None:
        if self.inspection_folder is None or self._pending_reference_source is None:
            return
        saved_path, metadata = import_reference_document(
            self._pending_reference_source, self.inspection_folder
        )
        self.reference_path = saved_path
        self._pending_reference_source = None
        self.reference_label.setText(
            f"Reference: {saved_path.name} · {metadata['label_count']} labels saved"
        )

    def choose_reference(self) -> None:
        self._activate_for_file_dialog()
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose reference file", "", "Reference files (*.csv *.xlsx)"
        )
        if not path:
            return
        try:
            if self.inspection_folder is not None:
                saved_path, metadata = import_reference_document(path, self.inspection_folder)
                if self.reference_path == saved_path and all(
                    report.get("reference_sha256") == metadata["sha256"]
                    for report in self.comparison_payload_by_image.values()
                ):
                    self.info_label.setText("This reference is already selected. Existing results were kept.")
                    return
                self.reference_path = saved_path
                self._pending_reference_source = None
                label_count = metadata["label_count"]
            else:
                labels = load_reference_labels(path)
                self.reference_path = path
                self._pending_reference_source = path
                label_count = len(labels)
        except (OSError, RuntimeError, ValueError) as exc:
            QMessageBox.warning(self, "Reference file is not ready", str(exc))
            return

        self.comparison_output_by_image.clear()
        for index in range(self.file_list.count()):
            photo_item = self.file_list.item(index)
            photo_key = str(photo_item.data(Qt.ItemDataRole.UserRole))
            self._invalidate_saved_review(photo_key, clear_comparison=True)
            self._invalidate_vision_review(photo_key)
        current_key = self._current_image_key()
        self.compare_button.setEnabled(current_key in self.ocr_results_by_image)
        self.reference_label.setText(
            f"Reference: {Path(path).name} · {label_count} labels"
            + (" · saved in workspace" if self.inspection_folder is not None else " · will save with first photo")
        )
        self.info_label.setText(
            f"Reference selected and validated: {Path(path).name}. "
            "A verified copy is kept with this inspection."
        )
        self.comparison_results.setPlainText(
            "Choose Compare saved scan for this photo or Scan and compare all."
        )
        current_item = self.file_list.currentItem()
        if current_item is not None:
            self.preview_mode = "original"
            self.show_preview(current_item)
        self._display_qc_review(current_key, None)
        self._update_photo_state()
        self._focus_section(2)

    def compare_reference(self) -> None:
        item = self.file_list.currentItem()
        if item is None or self.reference_path is None:
            return
        image_key = item.data(Qt.ItemDataRole.UserRole)
        ocr_json = self.ocr_results_by_image.get(image_key)
        if ocr_json is None:
            QMessageBox.information(
                self, "Read text first", "Choose Scan labels on the selected photo before comparing."
            )
            return
        reference = self.reference_path
        results = self.inspection_folder / "results"

        def compare():
            self._verify_reference(reference, results.parent)
            report = compare_ocr_to_reference(ocr_json, reference)
            overlay_path = results / f"{Path(image_key).stem}_comparison_overlay.png"
            create_comparison_overlay(image_key, ocr_json, report, overlay_path)
            return report, save_comparison_report(report, results)

        def on_success(result):
            report, report_path = result
            if report != self.comparison_payload_by_image.get(image_key):
                self._invalidate_saved_review(image_key)
                self._invalidate_vision_review(image_key)
            html = render_comparison_result_html(report, report_path, ocr_json)
            self.comparison_output_by_image[image_key] = html
            self.comparison_payload_by_image[image_key] = report
            self.result_overlay_mode_by_image[image_key] = "comparison"
            self.comparison_results.setHtml(html)
            self._refresh_results_view(image_key)
            if self._current_image_key() == image_key:
                self.preview_mode = "marked"
                self.show_preview(item)
            self._focus_section(7)
            if self._current_image_key() == image_key:
                self._open_marks("comparison")
            self.info_label.setText("Reference check complete. Verify each result against the photograph.")

        self._start_background_task(
            compare, self.compare_button, "Comparing…", "Compare saved scan", on_success,
            lambda message: QMessageBox.warning(self, "Comparison could not run", message),
        )

    @staticmethod
    def _verify_reference(reference, folder):
        if reference is not None and Path(reference).parent == folder / "references":
            verified = load_reference_document(folder)
            if not verified or verified[0] != Path(reference):
                raise ValueError("Reference verification failed. Choose the approved file again.")

    @staticmethod
    def _html_body_fragment(document: str) -> str:
        start = document.find("<body>")
        end = document.rfind("</body>")
        if start >= 0 and end > start:
            return document[start + len("<body>"):end]
        return document

    def _result_html_body(self, image_key: str | None) -> str:
        """Render plain text findings inside the single text area from PDF page 9."""
        if image_key is None:
            return "<html><body><p>Add a photograph to begin an inspection.</p></body></html>"

        parts = ["<html><body>"]
        ocr_text = str(self.ocr_text_by_image.get(image_key, "") or "").strip()
        parts.append("<h3>Extracted text</h3>")
        if ocr_text:
            parts.append("<p>" + escape(ocr_text).replace("\n", "<br>") + "</p>")
        else:
            parts.append("<p>No clear labels available. Scan a closer photograph.</p>")

        comparison = self.comparison_payload_by_image.get(image_key) or {}
        if comparison:
            summary = comparison.get("summary") or {}
            matched = int(summary.get("matched_count", 0) or 0)
            expected = int(summary.get("expected_count", 0) or 0)
            unmatched = int(summary.get("unmatched_ocr_line_count", 0) or 0)
            review = int(summary.get("review_count", 0) or 0)
            parts.append("<h3>Reference comparison</h3>")
            parts.append(
                "<p>Matched labels: " + str(matched) + " / " + str(expected)
                + "<br>Labels needing review: " + str(review)
                + "<br>OCR lines not in the reference: " + str(unmatched) + "</p>"
            )
            if comparison.get("extra_readings"):
                extras = ", ".join(str(value) for value in comparison["extra_readings"])
                parts.append("<p>Readings outside the reference list: " + escape(extras) + "</p>")
            for finding in comparison.get("results", []):
                label = escape(str(finding.get("expected_label", "—")))
                status = escape(str(finding.get("status", "—")))
                lines = escape(", ".join(str(value) for value in finding.get("ocr_lines", [])) or "—")
                parts.append(
                    "<p>Expected label: " + label
                    + "<br>Status: " + status
                    + "<br>OCR text: " + lines
                )
                coordinates = []
                for detail in finding.get("ocr_line_details", []):
                    box = detail.get("box") or {}
                    try:
                        coordinates.append(
                            "x=" + str(box["x"]) + ", y=" + str(box["y"])
                            + ", width=" + str(box["width"])
                            + ", height=" + str(box["height"])
                        )
                    except (KeyError, TypeError):
                        continue
                if coordinates:
                    parts.append("<br>Image coordinates: " + escape("; ".join(coordinates)))
                note = finding.get("note")
                if note:
                    parts.append("<br>" + escape(str(note)))
                parts.append("</p>")

            unmatched_lines = comparison.get("unmatched_ocr_lines") or []
            if unmatched_lines:
                parts.append(
                    "<p>Other OCR text: "
                    + escape(" | ".join(str(line) for line in unmatched_lines))
                    + "</p>"
                )
        else:
            parts.append("<h3>Reference comparison</h3><p>No reference comparison is saved yet.</p>")

        suggestion_count = int(self.component_count_by_image.get(image_key, 0) or 0)
        if suggestion_count:
            parts.append(
                "<p>Unconfirmed visual model suggestions: "
                + str(suggestion_count) + "</p>"
            )
        parts.append(
            "<p>Wire findings are visual suggestions for human review. "
            "A missing OCR label is a review prompt, not proof of a physical defect.</p>"
        )
        parts.append("</body></html>")
        return "".join(parts)

    def _marked_paths(self, image_key):
        if not image_key:
            return {}
        paths = {}
        component = self.component_overlay_by_image.get(image_key)
        if component and Path(component).is_file():
            paths["components"] = Path(component)
        if self.inspection_folder:
            base = self.inspection_folder / "results"
            for key, suffix in (("comparison", "_comparison_overlay.png"), ("ocr", "_ocr_annotated.png")):
                path = base / (Path(image_key).stem + suffix)
                if path.is_file():
                    paths[key] = path
        return paths

    def _marked_mode(self, image_key, paths):
        preferred = self.result_overlay_mode_by_image.get(image_key)
        return preferred if preferred in paths else next(iter(paths), "original")

    def _open_marks(self, initial=None):
        key = self._current_image_key()
        paths = self._marked_paths(key)
        if not paths or (initial and initial not in paths):
            self.info_label.setText("Scan the selected photo first to create a marked image.")
            return
        initial = initial or self._marked_mode(key, paths)
        paths["original"] = Path(key)
        count = self.component_count_by_image.get(key, 0)
        notes = {
            "components": (f"{count} suggested regions. Check each against the original photo."
                           if count else "No regions suggested. A defect may still be present."),
            "comparison": comparison_note(self.comparison_payload_by_image.get(key) or {}),
            "ocr": "Verify each label against the original photo.",
        }
        previous = getattr(self, "marked_dialog", None)
        if previous is not None:
            previous.close()
        dialog = MarkedPreview(self, paths, initial, notes)
        self.marked_dialog = dialog
        dialog.finished.connect(self._marks_closed)
        dialog.open()

    def _marks_closed(self):
        self.marked_dialog = None

    def _result_image_path(self, image_key: str) -> Path:
        paths = self._marked_paths(image_key)
        return paths.get(self._marked_mode(image_key, paths), Path(image_key))

    def _photo_image(self, image_path):
        # Cache one decoded photo. Rescans replace overlays at the same path.
        path = Path(image_path)
        try:
            stat = path.stat()
            key = (path, stat.st_mtime_ns, stat.st_size, stat.st_ino)
        except OSError:
            key = None
        if key and self._photo_cache and self._photo_cache[0] == key:
            return self._photo_cache[1]
        self._photo_cache = None
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        image = reader.read()
        if key and not image.isNull() and image.sizeInBytes() <= 64 * 1024 * 1024:
            self._photo_cache = (key, image)
        return image

    def _draw_image_in_scroll(self, label: QLabel, scroll: QScrollArea, image_path: Path,
                              zoom: float, rotation: int) -> None:
        image = self._photo_image(image_path)
        if image.isNull():
            label.setPixmap(QPixmap())
            label.setText("Image preview unavailable")
            label.setMinimumSize(0, 0)
            label.setMaximumSize(16777215, 16777215)
            label.resize(scroll.viewport().size())
            return

        # All preview rotations are quarter turns. Scale in source coordinates
        # first so rotation and QPixmap conversion only need display-sized pixels.
        viewport = scroll.viewport().size()
        available = QSize(max(1, viewport.width() - 12), max(1, viewport.height() - 12))
        if rotation % 180:
            available.transpose()
        fit_size = image.size().scaled(available, Qt.AspectRatioMode.KeepAspectRatio)
        target_size = QSize(
            max(1, int(fit_size.width() * zoom)),
            max(1, int(fit_size.height() * zoom)),
        )
        display = image.scaled(target_size, Qt.AspectRatioMode.IgnoreAspectRatio,
                               Qt.TransformationMode.SmoothTransformation)
        if rotation:
            display = display.transformed(QTransform().rotate(rotation))
        label.setText("")
        label.setMinimumSize(0, 0)
        label.setMaximumSize(16777215, 16777215)
        label.setFixedSize(display.size())
        label.setPixmap(QPixmap.fromImage(display))

    def _refresh_results_view(self, image_key: str | None = None) -> None:
        image_key = image_key or self._current_image_key()
        paths = self._marked_paths(image_key)
        self.result_preview_button.setEnabled(bool(paths))
        self.component_preview_button.setEnabled("components" in paths)
        self.wire_preview_button.setEnabled("components" in paths)
        self.result_colour_legend.setText(LEGENDS[self._marked_mode(image_key, paths)])
        if image_key is None:
            self.result_image_label.setPixmap(QPixmap())
            self.result_image_label.setText("Add a photograph to view its inspection results.")
            self.result_image_label.setMinimumSize(0, 280)
            self.result_details.setHtml(self._result_html_body(None))
            self.result_match_metric.update_value("—", "No reference comparison")
            self.result_mismatch_metric.update_value("—", "No reference comparison")
            self.result_review_metric.update_value("—", "No saved review prompts")
            self.result_suggestion_metric.update_value("—", "No component suggestions")
            return

        source = Path(image_key)
        self._draw_image_in_scroll(
            self.result_image_label, self.result_image_scroll,
            self._result_image_path(image_key), self.result_zoom, self.result_rotation,
        )
        self.result_zoom_label.setText(f"{int(self.result_zoom * 100)}%")
        self.result_details.setHtml(self._result_html_body(image_key))

        comparison = self.comparison_payload_by_image.get(image_key) or {}
        summary = comparison.get("summary") or {}
        if comparison:
            matched = int(summary.get("matched_count", 0) or 0)
            expected = int(summary.get("expected_count", 0) or 0)
            extra = int(summary.get("extra_reading_count", summary.get("unmatched_ocr_line_count", 0)) or 0)
            review = int(summary.get("review_count", 0) or 0)
            self.result_match_metric.update_value(f"{matched}/{expected}", "Reference labels matched")
            self.result_mismatch_metric.update_value(str(extra), "Extra readings to check")
            self.result_review_metric.update_value(str(review), "Expected labels needing review")
        else:
            self.result_match_metric.update_value("—", "Run a reference comparison")
            self.result_mismatch_metric.update_value("—", "No reference comparison")
            self.result_review_metric.update_value("—", "No reference review prompts")

        suggestion_count = self.component_count_by_image.get(image_key, 0)
        self.result_suggestion_metric.update_value(
            str(suggestion_count), "Unconfirmed component suggestions"
        )
        self.result_image_label.setToolTip(source.name)

    def _sync_zoom(self):
        value = round(self.preview_zoom * 100)
        self.zoom_slider.blockSignals(True)
        self.zoom_slider.setValue(value)
        self.zoom_slider.blockSignals(False)
        self.preview_zoom_label.setText(f"{value}%")

    def _change_preview_zoom(self, amount: float) -> None:
        bars = (self.preview_scroll.horizontalScrollBar(), self.preview_scroll.verticalScrollBar())
        center = [(bar.value() + bar.pageStep() / 2) / max(1, bar.maximum() + bar.pageStep())
                  for bar in bars]
        self.preview_zoom = round(min(3.0, max(0.4, self.preview_zoom + amount)), 2)
        self._sync_zoom()
        current = self.file_list.currentItem()
        if current is not None:
            self._render_current_preview(current)
            for bar, fraction in zip(bars, center):
                bar.setValue(round(fraction * (bar.maximum() + bar.pageStep()) - bar.pageStep() / 2))

    def _rotate_preview(self) -> None:
        self.preview_rotation = (self.preview_rotation - 90) % 360
        current = self.file_list.currentItem()
        if current is not None:
            self._render_current_preview(current)

    def _reset_preview_transform(self) -> None:
        self.preview_zoom = 1.0
        self.preview_rotation = 0
        self._sync_zoom()
        current = self.file_list.currentItem()
        if current is not None:
            self._render_current_preview(current)

    def _change_result_zoom(self, amount: float) -> None:
        self.result_zoom = min(3.0, max(0.4, self.result_zoom + amount))
        self._refresh_results_view()

    def _rotate_result_image(self) -> None:
        self.result_rotation = (self.result_rotation + 90) % 360
        self._refresh_results_view()

    def _reset_result_image(self) -> None:
        self.result_zoom = 1.0
        self.result_rotation = 0
        self._refresh_results_view()

    def _render_current_preview(self, current) -> None:
        image_key = current.data(Qt.ItemDataRole.UserRole)
        source_image = Path(image_key)
        paths = self._marked_paths(image_key)
        overlay_image = paths.get(self._marked_mode(image_key, paths))
        display_image = (
            overlay_image if self.preview_mode == "marked" and overlay_image and overlay_image.is_file()
            else source_image
        )
        self._draw_image_in_scroll(
            self.preview, self.preview_scroll, display_image,
            self.preview_zoom, self.preview_rotation,
        )

    def _current_image_key(self):
        current = self.file_list.currentItem()
        return current.data(Qt.ItemDataRole.UserRole) if current else None

    def _set_preview_mode(self, mode: str) -> None:
        if mode not in {"original", "marked"}:
            return
        self.preview_mode = mode
        current = self.file_list.currentItem()
        if current is not None:
            self.show_preview(current)

    def _copy_readings(self):
        values = [self.label_table.item(row, 1).text()
                  for row in range(self.label_table.rowCount()) if not self.label_table.isRowHidden(row)]
        if values:
            QApplication.clipboard().setText("\n".join(values))
            self.copy_labels.setText("Copied")
            self.copy_reset.start(1400)

    def _pick_label_at(self, px, py):
        table = self.label_table
        hits = []
        for row in range(table.rowCount()):
            if table.isRowHidden(row):
                continue
            x, y, width, height = table.item(row, 1).data(Qt.ItemDataRole.UserRole)
            if x <= px <= x + width and y <= py <= y + height:
                hits.append((width * height, row))
        if hits:
            _, row = min(hits)
            table.setCurrentCell(row, 1)
            table.scrollToItem(table.item(row, 1))

    def _locate_reading(self, row, *_):
        cell = self.label_table.item(row, 1) if row >= 0 else None
        self.label_locator.region = cell.data(Qt.ItemDataRole.UserRole) if cell else None
        self.label_locator.update()

    def _filter_scanned_labels(self):
        query = self.label_search.text().strip().casefold()
        low_only = self.label_confidence.currentIndex() == 1
        count = self.label_table.rowCount()
        visible = 0
        first = -1
        for row in range(count):
            text = self.label_table.item(row, 1).text()
            confidence = self.label_table.item(row, 2).data(Qt.ItemDataRole.UserRole)
            show = query in text.casefold() and (not low_only or confidence < 90)
            self.label_table.setRowHidden(row, not show)
            if show and first < 0:
                first = row
            visible += int(show)
        self.copy_labels.setText("Copy list")
        self.copy_labels.setEnabled(bool(visible))
        current = self.label_table.currentRow()
        if current < 0 or self.label_table.isRowHidden(current):
            self.label_table.setCurrentCell(first, 1 if first >= 0 else -1)
        self._locate_reading(self.label_table.currentRow() if visible else -1)
        self.label_count.setText(f"{visible} of {count}" if visible else "No matches")

    def _display_scanned_labels(self, image_key):
        self.label_filters.hide()
        self.label_split.hide()
        self.label_locator.set_photo()
        self.label_table.setRowCount(0)
        self.label_table.hide()
        self.preview_ocr_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        path = self.ocr_results_by_image.get(image_key)
        if not path:
            self.preview_ocr_text.setText("No OCR result yet. Scan this photo to read visible labels."
                                          if image_key else "Choose a photo to scan its labels.")
            return
        try:
            payload = self._read_saved_json(Path(path))
        except OSError:
            payload = None
        if not payload or not isinstance(payload.get("words"), list):
            self.preview_ocr_text.setText("Saved scan unavailable. Scan this photo again.")
            return
        if not payload.get("scan_mode"):
            self.preview_ocr_text.setText("Older scan. Scan again to filter uncertain readings.")
            return
        words = payload.get("words", [])
        if not words:
            self.preview_ocr_text.setText("No clear labels found. Take a closer photo with even lighting and try again.")
            return
        self.preview_ocr_text.setText("Click a label in the photo or select a reading. Use ↑ and ↓ to browse.")
        image = self._photo_image(image_key)
        if image.isNull():
            self.preview_ocr_text.setText("Photo unavailable. Reopen the original to verify its labels.")
            return
        for word in words:
            try:
                box = word["box"]
                x, y, width, height = (int(box[field]) for field in ("x", "y", "width", "height"))
                confidence = float(word["confidence"])
                text = str(word["text"])
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            if not plausible_label(text, confidence):
                continue
            if not (0 <= x < x + width <= image.width() and 0 <= y < y + height <= image.height()):
                continue
            row = self.label_table.rowCount()
            self.label_table.insertRow(row)
            detail = QLabel()
            detail.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
            crop = image.copy(x, y, width, height)
            detail.setPixmap(QPixmap.fromImage(crop).scaled(
                88, 42, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            self.label_table.setCellWidget(row, 0, detail)
            for column, value in ((1, text), (2, f"{confidence:.0f}%")):
                cell = QTableWidgetItem(value)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                if column == 1:
                    cell.setData(Qt.ItemDataRole.UserRole, (
                        x / image.width(), y / image.height(), width / image.width(), height / image.height()
                    ))
                    cell.setToolTip(text)
                if column == 2:
                    cell.setData(Qt.ItemDataRole.UserRole, confidence)
                    cell.setForeground(QColor("#086558" if confidence >= 90 else "#965210"))
                self.label_table.setItem(row, column, cell)

        if self.label_table.rowCount():
            self.preview_ocr_text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            self.label_locator.set_photo(image)
            self.label_split.show()
            self.label_search.clear()
            self.label_confidence.setCurrentIndex(0)
            self._filter_scanned_labels()
            self.label_filters.show()
            self.label_table.show()
        else:
            self.preview_ocr_text.setText("No readings could be verified against this image. Scan again.")

    def _sync_preview_photo_selector(self) -> None:
        selector = getattr(self, "preview_photo_selector", None)
        if selector is None:
            return
        current_row = self.file_list.currentRow()
        selector.blockSignals(True)
        selector.clear()
        for index in range(self.file_list.count()):
            item = self.file_list.item(index)
            name = re.sub(r"^[0-9a-fA-F]{8}_", "", item.text())
            if name.startswith("incoming_") or len(name) > 28:
                name = f"Photo {index + 1}"
            elif selector.findText(name) >= 0:
                name = f"{name} ({index + 1})"
            selector.addItem(name, index)
            selector.setItemData(index, item.text(), Qt.ItemDataRole.ToolTipRole)
        selector.setCurrentIndex(current_row if 0 <= current_row < selector.count() else -1)
        selector.blockSignals(False)
        selector.setEnabled(selector.count() > 0)

    def _select_preview_photo(self, selector_index: int) -> None:
        if selector_index < 0:
            return
        row = self.preview_photo_selector.itemData(selector_index)
        if row is None:
            return
        row = int(row)
        if 0 <= row < self.file_list.count() and row != self.file_list.currentRow():
            self.file_list.setCurrentRow(row)

    def show_preview(self, current, previous=None) -> None:
        if current is None:
            self._preview_image_key = None
            self.selected_label.setText("No photograph selected")
            self.preview_legend.hide()
            self.marked_preview_button.hide()
            self.original_preview_button.hide()
            self.label_table.setRowCount(0)
            self.label_table.hide()
            self.label_split.hide()
            self.label_locator.set_photo()
            self.label_filters.hide()
            self.preview.setPixmap(QPixmap())
            self.preview.setText("Choose photos from the upload screen to begin.")
            self.preview.setMinimumSize(0, 220)
            self.preview_ocr_text.setText(
                "No photograph selected. Choose or add a panel photograph to read its visible labels."
            )
            self._sync_preview_photo_selector()
            self.results.clear()
            self.comparison_results.clear()
            self._update_wire_findings(None)
            self.component_results.clear()
            self.vision_results.clear()
            self._refresh_results_view(None)
            self._refresh_wire_preview(None)
            self._display_vision_review(None, None)
            self._display_qc_review(None, None)
            self._update_photo_state()
            return

        image_key = current.data(Qt.ItemDataRole.UserRole)
        if image_key != self._preview_image_key:
            self._preview_image_key = image_key
            self.preview_zoom = 1.0
            self.preview_rotation = 0
            self._sync_zoom()
        source_image = Path(image_key)
        paths = self._marked_paths(image_key)
        overlay_image = paths.get(self._marked_mode(image_key, paths))
        has_overlay = bool(overlay_image and overlay_image.is_file())
        self.preview_legend.setText(LEGENDS[self._marked_mode(image_key, paths)])
        if self.preview_mode == "marked" and not has_overlay:
            self.preview_mode = "original"
        self.original_preview_button.setEnabled(True)
        self.preview_legend.setVisible(has_overlay and self.preview_mode == "marked")
        self.marked_preview_button.setVisible(has_overlay)
        self.original_preview_button.setVisible(has_overlay)
        self.marked_preview_button.setEnabled(has_overlay)
        self.original_preview_button.setChecked(self.preview_mode == "original")
        self.marked_preview_button.setChecked(self.preview_mode == "marked")
        self.selected_label.setText(
            f"Photo {self.file_list.currentRow() + 1} · " +
            ("Marked" if self.preview_mode == "marked" else "Original")
        )
        display_image = overlay_image if self.preview_mode == "marked" else source_image
        if not display_image.is_file():
            display_image = source_image
        self._render_current_preview(current)

        self.results.setHtml(self.ocr_html_by_image.get(
            image_key,
            "<html><body><p>No text has been read from this photo yet.</p></body></html>",
        ))
        if self._current_tool == "labels":
            self._display_scanned_labels(image_key)
        self._sync_preview_photo_selector()
        self.comparison_results.setHtml(self.comparison_output_by_image.get(
            image_key,
            "<html><body><p>No reference check is available for this photo yet.</p></body></html>",
        ))
        self._update_wire_findings(self.proposals_by_image.get(image_key))
        self.component_results.setHtml(self.component_output_by_image.get(
            image_key,
            "<html><body><p>No component suggestions are available for this photo yet.</p></body></html>",
        ))
        vision_payload = self.vision_review_payload_by_image.get(image_key)
        if vision_payload is None and self.inspection_folder is not None:
            try:
                vision_payload = load_vision_review(
                    vision_review_file_path(image_key, self.inspection_folder / "results")
                )
                if vision_payload is not None:
                    self.vision_review_payload_by_image[image_key] = vision_payload
            except (OSError, ValueError) as exc:
                safe_error = str(exc).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                self.vision_results.setHtml(
                    "<html><body><p>Saved visual review could not be loaded: "
                    + safe_error + "</p></body></html>"
                )
                vision_payload = None
        self._display_vision_review(image_key, vision_payload)
        qc_payload = self.qc_review_payload_by_image.get(image_key)
        if qc_payload is None and self.inspection_folder is not None:
            qc_path = qc_review_file_path(image_key, self.inspection_folder / "results")
            try:
                qc_payload = load_qc_review(qc_path)
            except (OSError, ValueError) as exc:
                self.qc_review_summary.setText(f"Saved QC review could not be loaded: {exc}")
        self._display_qc_review(image_key, qc_payload)
        self._refresh_results_view(image_key)
        self._refresh_wire_preview(image_key)
        self._update_photo_state()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        current = self.file_list.currentItem()
        if current is not None:
            self._fit_timer.start(35)


class MainWindow(QMainWindow):
    NAV_ITEMS = [
        (0, "home", "Home"),
        (1, "inspect", "Inspection tools"),
        (4, "components", "Component detection"),
        (5, "wires", "Defect detection"),
        (2, "archive", "Saved inspections"),
        (3, "settings", "Settings"),
    ]

    def __init__(self, startup_report=None) -> None:
        super().__init__()
        initialize_database()
        self.setWindowTitle("Panel Guard AI")
        self.resize(1440, 920)
        self.setMinimumSize(980, 640)
        self.setStyleSheet(APP_STYLE)

        self._application = QApplication.instance()
        self._wheel_zoom_guard = PreventControlWheelZoom(self)

        root = QWidget()
        root.setObjectName("root")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("navigation_rail")
        self.sidebar.setFixedWidth(202)
        self.sidebar_expanded = True
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(8, 12, 8, 12)
        side_layout.setSpacing(9)
        side_layout.addSpacing(8)
        navigation_heading = QLabel("WORKSPACE")
        navigation_heading.setObjectName("nav_section")
        side_layout.addWidget(navigation_heading)

        self.nav_buttons = {}
        for index, icon, label in self.NAV_ITEMS:
            if index == 3:
                separator = QFrame()
                separator.setObjectName("rail_separator")
                separator.setFixedHeight(1)
                side_layout.addSpacing(6)
                side_layout.addWidget(separator)
                side_layout.addSpacing(6)
            self._add_nav_button(side_layout, index, icon, label)

        side_layout.addStretch(1)
        rail_note = QLabel("LOCAL")
        rail_note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rail_note.setToolTip("Panel Guard AI · Local workspace")
        rail_note.setStyleSheet(
            "color: #AFCBFA; background: #303030; border-radius: 8px; "
            "font-size: 9pt; font-weight: 700; padding: 8px;"
        )
        side_layout.addWidget(rail_note)
        self.rail_labels = (navigation_heading, rail_note)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage(
            self.start_new_inspection,
            lambda: self.navigate_to(2),
            self.open_inspection,
            lambda: self.navigate_to(3),
        )
        self.new_inspection_page = NewInspectionPage()
        self.dashboard_page.tool_requested.connect(self._open_tool)
        self.new_inspection_page.homeRequested.connect(lambda: self.navigate_to(0))
        self.history_page = InspectionHistoryPage(self.open_inspection)
        self.hardware_page = HardwareDiagnosticsPage()
        self.about_page = AboutPage()
        for page in (
            self.dashboard_page,
            self.new_inspection_page,
            self.history_page,
            self.hardware_page,
        ):
            page.setMinimumWidth(0)
            if page is self.new_inspection_page:
                # The inspection flow is a QStackedWidget of standalone screens.
                # Do not wrap it in an outer scroll area.
                page.setSizePolicy(
                    QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
                )
                self.pages.addWidget(page)
                continue

            page_scroll = QScrollArea()
            page_scroll.setObjectName("workspace_scroll_area")
            page_scroll.setFrameShape(QFrame.Shape.NoFrame)
            page_scroll.setWidgetResizable(True)
            page_scroll.setAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
            )
            page_scroll.setHorizontalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAlwaysOff
            )
            page_scroll.setVerticalScrollBarPolicy(
                Qt.ScrollBarPolicy.ScrollBarAsNeeded
            )
            page.setSizePolicy(
                QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
            )
            page_scroll.setWidget(page)
            self.pages.addWidget(page_scroll)

        content_column = QVBoxLayout()
        content_column.setContentsMargins(0, 0, 0, 0)
        content_column.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(58)
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(12, 0, 18, 0)
        topbar_layout.setSpacing(8)

        self.back_button = QPushButton()
        set_button_icon(self.back_button, "arrow-left", color="#334155")
        self.back_button.setObjectName("topbar_icon")
        self.back_button.setToolTip("Back to the previous workspace")
        self.back_button.setAccessibleName("Back")
        self.back_button.setEnabled(False)
        self.back_button.clicked.connect(self.go_back)
        topbar_layout.addWidget(self.back_button)

        self.menu_button = QPushButton()
        set_button_icon(self.menu_button, "menu", color="#334155")
        self.menu_button.setObjectName("topbar_icon")
        self.menu_button.setShortcut("Ctrl+B")
        self.menu_button.setToolTip("Collapse sidebar (Ctrl+B)")
        self.menu_button.setAccessibleName("Toggle navigation")
        self.menu_button.clicked.connect(self.toggle_sidebar)
        topbar_layout.addWidget(self.menu_button)

        brand_mark = QFrame()
        brand_mark.setObjectName("brand_mark")
        brand_mark.setFixedSize(34, 34)
        mark_layout = QVBoxLayout(brand_mark)
        mark_layout.setContentsMargins(0, 0, 0, 0)
        mark = QLabel("PG")
        mark.setPixmap(icon_pixmap("panel-guard", 32))
        mark.setObjectName("brand_initials")
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark_layout.addWidget(mark)
        topbar_layout.addWidget(brand_mark)

        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand = QLabel("Panel Guard AI")
        brand.setObjectName("brand")
        brand_caption = QLabel("INSPECTION TOOLS")
        brand_caption.setObjectName("brand_sub")
        brand_text.addWidget(brand)
        brand_text.addWidget(brand_caption)
        topbar_layout.addLayout(brand_text)

        self.topbar_title = QLabel("WORKSPACE  /  DASHBOARD")
        self.topbar_title.setObjectName("topbar_title")
        self.topbar_title.setMinimumWidth(0)
        self.topbar_title.setWordWrap(True)
        self.topbar_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        topbar_layout.addWidget(self.topbar_title, 2)

        self.global_search = QLineEdit()
        self.global_search.setObjectName("global_search")
        self.global_search.setPlaceholderText("Find inspection…")
        self.global_search.addAction(
            app_icon("search", 16), QLineEdit.ActionPosition.LeadingPosition
        )
        self.global_search.setClearButtonEnabled(True)
        self.global_search.setMinimumWidth(120)
        self.global_search.setMaximumWidth(360)
        self.global_search.setAccessibleName("Search saved inspections")
        self.global_search.returnPressed.connect(self.search_saved_inspections)
        topbar_layout.addWidget(self.global_search, 1)

        content_column.addWidget(topbar)
        content_column.addWidget(self.pages, 1)

        content_host = QWidget()
        content_host.setLayout(content_column)
        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(content_host, 1)
        self.setCentralWidget(root)

        self._navigation_history = []
        self.new_inspection_page.toolChanged.connect(
            self._update_topbar_breadcrumb
        )
        telemetry = QFrame()
        telemetry.setObjectName("telemetry_strip")
        telemetry_layout = QHBoxLayout(telemetry)
        telemetry_layout.setContentsMargins(10, 3, 10, 3)
        telemetry_layout.setSpacing(18)
        self.telemetry_engine = QLabel("ENGINE  ·  CHECKING")
        self.telemetry_cpu = QLabel("CPU  ·  NOT CHECKED")
        self.telemetry_gpu = QLabel("GPU  ·  NOT CHECKED")
        self.telemetry_database = QLabel("LOCAL DB  ·  CONNECTED")
        for label in (
            self.telemetry_engine, self.telemetry_cpu,
            self.telemetry_gpu, self.telemetry_database
        ):
            label.setObjectName("mono")
            telemetry_layout.addWidget(label)
        telemetry_layout.addStretch(1)
        self.statusBar().addWidget(telemetry, 1)
        self.new_inspection_page.runtime_available = set()
        self.hardware_page.engine_checked.connect(self._engine_checked)
        self.hardware_page.diagnostics_updated.connect(self._update_telemetry)
        self.hardware_page.diagnostics_failed.connect(self._diagnostics_failed)
        self.navigate_to(0, record_history=False)
        if startup_report is None:
            self.hardware_page.refresh()
        elif isinstance(startup_report, tuple):
            self.hardware_page._show_report(startup_report)
        else:
            self.telemetry_engine.setText("ENGINE  ·  CHECKING")
            self.new_inspection_page._update_photo_state()
            self.hardware_page.follow_startup(startup_report)

        # Avoid routing widget construction and reparenting through Python.
        if self._application is not None:
            self._application.installEventFilter(self._wheel_zoom_guard)

    def _open_tool(self, key):
        self.navigate_to(1)
        self.new_inspection_page.tool_actions[key].trigger()

    def start_new_inspection(self):
        if self.new_inspection_page.start_fresh():
            self.navigate_to(1)

    def open_inspection(self, inspection_id: str) -> None:
        try:
            self.new_inspection_page.load_inspection(inspection_id)
        except (OSError, RuntimeError, ValueError, sqlite3.Error) as exc:
            QMessageBox.warning(self, "Could not open inspection", str(exc))
            return
        self.navigate_to(1)

    def _add_nav_button(self, layout, index: int, icon: str, label: str) -> None:
        button = QPushButton()
        button.setIcon(illustration(icon, 26))
        button.setIconSize(QSize(26, 26))
        button.setObjectName("nav_text_button")
        button.setText(label)
        button.setFixedSize(182, 42)
        button.setToolTip(label)
        button.setAccessibleName(label)
        button.setCheckable(True)
        button.setAutoExclusive(False)
        button.clicked.connect(
            lambda _checked=False, page=index: self.navigate_to(page)
        )
        layout.addWidget(button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_buttons[index] = button

    def toggle_sidebar(self) -> None:
        self.sidebar_expanded = not self.sidebar_expanded
        self.sidebar.setFixedWidth(202 if self.sidebar_expanded else 58)
        for index, button in self.nav_buttons.items():
            label = next(
                item_label
                for item_index, _item_icon, item_label in self.NAV_ITEMS
                if item_index == index
            )
            if self.sidebar_expanded:
                button.setObjectName("nav_text_button")
                button.setText(label)
                button.setToolTip(label)
                button.setFixedSize(182, 42)
                button.setStyleSheet(
                    "text-align: left; padding: 8px 12px; font-size: 10pt;"
                )
            else:
                button.setObjectName("nav_icon_button")
                button.setText("")
                button.setToolTip(label)
                button.setFixedSize(40, 40)
                button.setStyleSheet("")
            button.style().unpolish(button)
            button.style().polish(button)
        for label in self.rail_labels:
            label.setVisible(self.sidebar_expanded)
        self.menu_button.setToolTip(("Collapse" if self.sidebar_expanded else "Expand") + " sidebar (Ctrl+B)")
        self.sidebar.updateGeometry()
        self.new_inspection_page._fit_timer.start(60)

    def go_back(self) -> None:
        if self.pages.currentIndex() == 1 and self.new_inspection_page.previous_tool():
            return
        if not self._navigation_history:
            return
        target = self._navigation_history.pop()
        self.navigate_to(target, record_history=False)

    def search_saved_inspections(self) -> None:
        query = self.global_search.text().strip()
        self.history_page.search.setText(query)
        self.navigate_to(2)
        self.history_page.search.setFocus()

    def navigate_to(self, index: int, *, record_history: bool = True) -> None:
        if index in (4, 5):
            if record_history:
                current = self.pages.currentIndex()
                if current != 1:
                    self._navigation_history.append(current)
                    self._navigation_history = self._navigation_history[-20:]
            self.pages.setCurrentIndex(1)
            target = "defects" if index == 4 else "defect_details"
            self.new_inspection_page._focus_blueprint_section(target)
            self.back_button.setEnabled(bool(self._navigation_history))
            for page_index, button in self.nav_buttons.items():
                button.setChecked(page_index == index)
            self.topbar_title.setText(
                "WORKSPACE  /  " + (
                    "COMPONENT DETECTION" if index == 4 else "DEFECT DETECTION"
                )
            )
            return
        if not 0 <= index < self.pages.count():
            return
        current = self.pages.currentIndex()
        if record_history and current != index and current >= 0:
            self._navigation_history.append(current)
            self._navigation_history = self._navigation_history[-20:]
        self.pages.setCurrentIndex(index)
        self.back_button.setEnabled(bool(self._navigation_history))
        titles = ["DASHBOARD", "NEW INSPECTION", "INSPECTION HISTORY", "GENERAL CONFIGURATION"]
        if index == 1:
            self._update_topbar_breadcrumb()
        else:
            self.topbar_title.setText("WORKSPACE  /  " + titles[index])
        for page_index, button in self.nav_buttons.items():
            button.setChecked(page_index == index)
        if index == 0:
            self.dashboard_page.refresh()
        elif index == 2:
            self.history_page.refresh()


    def _update_topbar_breadcrumb(self, *_args) -> None:
        if self.pages.currentIndex() != 1:
            return
        workspace = self.new_inspection_page
        self.back_button.setEnabled(bool(self._navigation_history or workspace._tool_history))
        page = workspace.blueprint_stack.currentWidget()
        feature = next((button.text().upper() for key, button in workspace.tool_actions.items()
                        if workspace._blueprint_sections[key] is page), "PROCESSING")
        self.topbar_title.setText("WORKSPACE  /  INSPECTION  /  " + feature)

    def _refresh_runtime_controls(self):
        page = self.new_inspection_page
        if page._mobile_receiver is not None:
            page._mobile_receiver.scan_modes = tuple(page._phone_scan_modes())
        if page._worker is None:
            page._update_photo_state()

    @Slot(object)
    def _engine_checked(self, check):
        page = self.new_inspection_page
        if check.available:
            page.runtime_available.add(check.name)
        else:
            page.runtime_available.discard(check.name)
        self._refresh_runtime_controls()
        self.telemetry_engine.setText(f"ENGINE  ·  {len(page.runtime_available)}/4 READY · CHECKING")

    def _diagnostics_failed(self, message):
        self.telemetry_engine.setText("ENGINE  ·  CHECK FAILED")
        self.telemetry_engine.setToolTip(message)
        self.new_inspection_page.runtime_available = set()
        self._refresh_runtime_controls()

    def _update_telemetry(self, report, checks) -> None:
        required = {"OpenCV", "Tesseract OCR", "Grounding DINO", "Qwen3-VL 2B"}
        available = {check.name for check in checks if check.available}
        setup_ready = required.issubset(available)
        self.telemetry_engine.setText("ENGINE  ·  SETUP READY" if setup_ready else "ENGINE  ·  SETUP REQUIRED")
        self.telemetry_engine.setToolTip("Startup checks verify local inference. They cannot certify electrical safety.")
        self.new_inspection_page.runtime_available = available
        self._refresh_runtime_controls()
        missing = sorted(required - available)
        if missing:
            self.telemetry_engine.setToolTip("Open Settings to check " + ", ".join(missing))
        self.telemetry_cpu.setText(f"CPU  ·  {report.processors} LOGICAL CORES")
        self.telemetry_gpu.setText(
            "GPU  ·  ADAPTER DETECTED" if report.graphics_adapters else "GPU  ·  CPU FALLBACK"
        )
        self.new_inspection_page.processing_cpu_label.setText(
            f"CPU · {report.processors} LOGICAL CORES · FALLBACK AVAILABLE"
        )
        self.new_inspection_page.processing_gpu_label.setText(
            "GPU · ADAPTER DETECTED · CPU INFERENCE"
            if report.graphics_adapters
            else "GPU · NOT DETECTED · CPU FALLBACK"
        )
        self.telemetry_database.setText("LOCAL DB  ·  CONNECTED")

    def closeEvent(self, event) -> None:
        active_workers = [
            getattr(self.new_inspection_page, "_worker", None),
            getattr(self.hardware_page, "_worker", None),
            getattr(self.hardware_page, "_backup_restore_worker", None),
        ]
        if any(worker is not None and worker.isRunning() for worker in active_workers):
            QMessageBox.information(
                self,
                "Local task still running",
                "Wait for the current OCR, component scan, visual AI review or system check to finish before closing Panel Guard AI.",
            )
            event.ignore()
            return
        self.new_inspection_page.stop_phone()
        if self._application is not None:
            self._application.removeEventFilter(self._wheel_zoom_guard)
        super().closeEvent(event)
