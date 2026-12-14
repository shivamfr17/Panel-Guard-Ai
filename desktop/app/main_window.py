from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox,
    QPushButton, QStackedWidget, QVBoxLayout, QWidget,
)

from desktop.app.pages.about import AboutPage
from desktop.app.pages.dashboard import DashboardPage
from desktop.app.pages.diagnostics import HardwareDiagnosticsPage
from desktop.app.pages.history import InspectionHistoryPage
from desktop.app.pages.inspection import NewInspectionPage
from desktop.app.theme import APP_STYLE
from desktop.app.widgets import action_button
from desktop.services.sqlite_store import initialize_database


class MainWindow(QMainWindow):
    """Application shell: grouped navigation, one content area and a clear status bar."""

    PAGE_META = [
        ("Overview", "A simple starting point for your inspection work."),
        ("New inspection", "Add photographs and review the analysis step by step."),
        ("Inspection history", "Open inspection workspaces saved on this computer."),
        ("AI readiness", "Check hardware and optional local AI tools."),
        ("About", "Understand what Panel Guard AI does and where human review is required."),
    ]

    def __init__(self) -> None:
        super().__init__()
        initialize_database()
        self.setWindowTitle("Panel Guard AI")
        self.resize(1360, 860)
        self.setMinimumSize(1040, 700)
        self.setStyleSheet(APP_STYLE)

        root = QWidget()
        root.setObjectName("root")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(232)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(14, 20, 14, 14)
        side_layout.setSpacing(4)

        brand = QLabel("PANEL GUARD AI")
        brand.setObjectName("brand")
        subtitle = QLabel("LOCAL PANEL INSPECTION")
        subtitle.setObjectName("brandSubtitle")
        side_layout.addWidget(brand)
        side_layout.addWidget(subtitle)

        self.navigation_group = QButtonGroup(self)
        self.navigation_group.setExclusive(True)
        self.navigation_buttons: list[QPushButton] = []

        def section(text: str) -> None:
            label = QLabel(text.upper())
            label.setObjectName("navSection")
            side_layout.addWidget(label)

        def nav_button(label: str, index: int) -> None:
            button = QPushButton(label)
            button.setObjectName("navButton")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.navigation_group.addButton(button, index)
            self.navigation_buttons.append(button)
            side_layout.addWidget(button)

        section("Workspace")
        nav_button("⌂   Overview", 0)
        nav_button("＋   New inspection", 1)
        nav_button("▤   Inspection history", 2)
        section("System")
        nav_button("◉   AI readiness", 3)
        section("Information")
        nav_button("ⓘ   About Panel Guard AI", 4)
        side_layout.addStretch(1)

        footer = QLabel("●  LOCAL WORKSPACE\nOriginals stay on this PC")
        footer.setObjectName("sidebarFooter")
        footer.setWordWrap(True)
        side_layout.addWidget(footer)

        main_column = QVBoxLayout()
        main_column.setContentsMargins(0, 0, 0, 0)
        main_column.setSpacing(0)

        topbar = QFrame()
        topbar.setObjectName("card")
        topbar_layout = QHBoxLayout(topbar)
        topbar_layout.setContentsMargins(22, 12, 22, 12)
        topbar_title_column = QVBoxLayout()
        topbar_title_column.setSpacing(2)
        self.context_title = QLabel("Overview")
        self.context_title.setObjectName("sectionTitle")
        self.context_subtitle = QLabel(self.PAGE_META[0][1])
        self.context_subtitle.setObjectName("muted")
        topbar_title_column.addWidget(self.context_title)
        topbar_title_column.addWidget(self.context_subtitle)
        topbar_layout.addLayout(topbar_title_column, 1)
        self.quick_new_button = action_button("＋  New inspection", primary=True)
        self.quick_new_button.clicked.connect(lambda: self.change_page(1))
        topbar_layout.addWidget(self.quick_new_button)
        main_column.addWidget(topbar)

        self.pages = QStackedWidget()
        self.dashboard_page = DashboardPage(self.open_new_inspection, self.open_history)
        self.new_inspection_page = NewInspectionPage()
        self.history_page = InspectionHistoryPage(self.open_new_inspection)
        self.hardware_page = HardwareDiagnosticsPage()
        self.about_page = AboutPage()

        for page in (
            self.dashboard_page,
            self.new_inspection_page,
            self.history_page,
            self.hardware_page,
            self.about_page,
        ):
            self.pages.addWidget(page)

        main_column.addWidget(self.pages, 1)
        status = QLabel(
            "●  Offline-first workspace     |     CPU processing available     |     GPU acceleration optional"
        )
        status.setObjectName("statusBarLabel")
        main_column.addWidget(status)

        root_layout.addWidget(sidebar)
        main_column_widget = QWidget()
        main_column_widget.setLayout(main_column)
        root_layout.addWidget(main_column_widget, 1)
        self.setCentralWidget(root)

        self.navigation_group.idClicked.connect(self.change_page)
        self.navigation_buttons[0].setChecked(True)
        self.change_page(0)

    def open_new_inspection(self) -> None:
        self.change_page(1)

    def open_history(self) -> None:
        self.change_page(2)

    @Slot(int)
    def change_page(self, index: int) -> None:
        if not 0 <= index < self.pages.count():
            return
        self.pages.setCurrentIndex(index)
        self.navigation_buttons[index].setChecked(True)
        title, description = self.PAGE_META[index]
        self.context_title.setText(title)
        self.context_subtitle.setText(description)
        self.quick_new_button.setVisible(index != 1)

        if index == 0:
            self.dashboard_page.refresh()
        elif index == 2:
            self.history_page.refresh()
        elif index == 3:
            self.hardware_page.refresh()

    def closeEvent(self, event) -> None:
        active_workers = (
            getattr(self.new_inspection_page, "_worker", None),
            getattr(self.hardware_page, "_worker", None),
        )
        if any(worker is not None and worker.isRunning() for worker in active_workers):
            QMessageBox.information(
                self,
                "Local task still running",
                "Wait for the current local task to finish before closing Panel Guard AI.",
            )
            event.ignore()
            return
        super().closeEvent(event)
