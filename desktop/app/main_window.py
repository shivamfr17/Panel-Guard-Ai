from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget,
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
QLabel#status { color: #526273; padding: 5px 10px; background: #FFFFFF; border-top: 1px solid #E1E6EC; }
"""


class MetricCard(QFrame):
    def __init__(self, label: str, value: str, note: str) -> None:
        super().__init__()
        self.setObjectName("metric")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(5)
        for text, name in ((label, "metric_label"), (value, "metric_value"), (note, "muted")):
            item = QLabel(text)
            item.setObjectName(name)
            layout.addWidget(item)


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
        metrics.addWidget(MetricCard("TOTAL INSPECTIONS", "—", "No inspection records yet"))
        metrics.addWidget(MetricCard("NEEDS REVIEW", "—", "Counts appear after analysis"))
        metrics.addWidget(MetricCard("LOCAL STORAGE", "Ready", "Inspection data stays on this PC"))
        layout.addLayout(metrics)

        panel = QFrame()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(20, 18, 20, 18)
        panel_layout.setSpacing(10)
        heading = QLabel("Start an inspection")
        heading.setStyleSheet("font-size: 13pt; font-weight: 650; color: #172B45;")
        description = QLabel(
            "Create an inspection workspace, add panel photographs and reference documents, "
            "then review findings before generating a report."
        )
        description.setObjectName("muted")
        description.setWordWrap(True)
        button = QPushButton("＋  New inspection")
        button.setFixedWidth(170)
        button.clicked.connect(on_new_inspection)
        panel_layout.addWidget(heading)
        panel_layout.addWidget(description)
        panel_layout.addWidget(button, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(panel)

        note = QLabel(
            "AI detection and OCR are not connected yet. No inspection results are simulated."
        )
        note.setObjectName("muted")
        layout.addWidget(note)
        layout.addStretch(1)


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


class MainWindow(QMainWindow):
    NAV_ITEMS = [
        ("▦", "Dashboard"),
        ("＋", "New inspection"),
        ("▤", "Inspection history"),
        ("▧", "Mobile scanner"),
        ("⚙", "Settings"),
        ("ⓘ", "About"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Panel Guard AI")
        self.resize(1280, 800)
        self.setMinimumSize(1000, 650)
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
        self.pages.addWidget(DashboardPage(lambda: self.navigation.setCurrentRow(1)))
        self.pages.addWidget(PlaceholderPage("New inspection", "Add panel photographs and approved reference files. Image validation and local storage are next."))
        self.pages.addWidget(PlaceholderPage("Inspection history", "Inspection records will be stored locally in SQLite. This page will show saved records once the database module is implemented."))
        self.pages.addWidget(PlaceholderPage("Mobile scanner", "Pair the Android companion using a temporary QR code and transfer photographs over the same local Wi-Fi network. The receiver is not active yet."))
        self.pages.addWidget(PlaceholderPage("Settings", "Configure local model paths, OCR engines, storage folders, privacy and application preferences."))
        self.pages.addWidget(PlaceholderPage("About Panel Guard AI", "An offline-first visual inspection aid. Findings require human verification and do not certify electrical safety."))

        root_layout.addWidget(sidebar)
        root_layout.addWidget(self.pages, 1)
        self.setCentralWidget(root)
        status = QLabel("●  Local workspace ready     |     AI models: not configured")
        status.setObjectName("status")
        self.statusBar().addWidget(status, 1)

    def change_page(self, index: int) -> None:
        if 0 <= index < self.pages.count():
            self.pages.setCurrentIndex(index)
