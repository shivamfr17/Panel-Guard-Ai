from __future__ import annotations

import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget, QHeaderView,
)

from desktop.services.sqlite_store import list_inspections
from desktop.app.widgets import MetricCard, PageHeader, SectionCard, action_button, page_margins


class DashboardPage(QWidget):
    def __init__(self, on_new_inspection, on_history) -> None:
        super().__init__()
        self.on_new_inspection = on_new_inspection
        self.on_history = on_history
        layout = QVBoxLayout(self)
        page_margins(layout)
        layout.addWidget(PageHeader(
            "Inspection overview",
            "Your local workspace. Start an inspection, continue recent work, or check that AI tools are ready.",
        ))

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self.inspection_metric = MetricCard("Inspections", "0", "Saved on this computer")
        self.photo_metric = MetricCard("Panel photos", "0", "Original photographs preserved")
        self.activity_metric = MetricCard("Latest activity", "—", "No recent work yet")
        metrics.addWidget(self.inspection_metric)
        metrics.addWidget(self.photo_metric)
        metrics.addWidget(self.activity_metric)
        layout.addLayout(metrics)

        start_card = SectionCard(
            "Start here",
            "The normal workflow is simple: add photos, read the visible labels, compare a reference if you have one, then review the suggestions.",
        )
        start_row = QHBoxLayout()
        start_text = QVBoxLayout()
        start_heading = QLabel("Create a new inspection")
        start_heading.setObjectName("sectionTitle")
        start_description = QLabel("Keep photographs, extracted text and review results together in one local workspace.")
        start_description.setObjectName("muted")
        start_description.setWordWrap(True)
        start_text.addWidget(start_heading)
        start_text.addWidget(start_description)
        self.new_button = action_button("＋  Start new inspection", primary=True)
        self.new_button.setMinimumWidth(190)
        self.new_button.clicked.connect(self.on_new_inspection)
        start_row.addLayout(start_text, 1)
        start_row.addWidget(self.new_button, 0, Qt.AlignmentFlag.AlignVCenter)
        start_card.body.addLayout(start_row)
        layout.addWidget(start_card)

        workflow = SectionCard("How an inspection works", "You can skip a step when it is not needed. Each result stays linked to its photograph.")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        steps = [
            ("01", "Add photographs", "Import original panel photos. Nothing is edited in place."),
            ("02", "Read labels", "OCR reads visible text. Always check important readings on the photo."),
            ("03", "Compare reference", "Optionally compare the OCR text with a CSV or Excel label list."),
            ("04", "Review suggestions", "Optionally inspect candidate component regions from the vision model."),
        ]
        for index, (number, title, description) in enumerate(steps):
            tile = QFrame()
            tile.setObjectName("stepCard")
            tile_layout = QVBoxLayout(tile)
            tile_layout.setContentsMargins(13, 12, 13, 12)
            number_label = QLabel(number)
            number_label.setObjectName("stepNumber")
            title_label = QLabel(title)
            title_label.setObjectName("sectionTitle")
            description_label = QLabel(description)
            description_label.setObjectName("muted")
            description_label.setWordWrap(True)
            tile_layout.addWidget(number_label)
            tile_layout.addWidget(title_label)
            tile_layout.addWidget(description_label, 1)
            grid.addWidget(tile, index // 2, index % 2)
        workflow.body.addLayout(grid)
        layout.addWidget(workflow, 1)

        recent_card = SectionCard("Recent inspections", "Your latest saved workspaces.")
        heading_row = QHBoxLayout()
        heading_row.addStretch(1)
        self.history_button = QPushButton("View all inspections  →")
        self.history_button.setObjectName("quietButton")
        self.history_button.clicked.connect(self.on_history)
        heading_row.addWidget(self.history_button)
        recent_card.body.addLayout(heading_row)
        self.recent_table = QTableWidget(0, 3)
        self.recent_table.setHorizontalHeaderLabels(["Inspection", "Photos", "Status"])
        self.recent_table.verticalHeader().setVisible(False)
        self.recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.recent_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.recent_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.recent_table.setMaximumHeight(150)
        self.recent_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.recent_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.recent_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        recent_card.body.addWidget(self.recent_table)
        layout.addWidget(recent_card)
        self.refresh()

    def refresh(self) -> None:
        try:
            rows = list_inspections(limit=100)
        except (OSError, RuntimeError, sqlite3.Error):
            self.inspection_metric.update_value("—", "Could not read local database")
            self.photo_metric.update_value("—", "Try refreshing the page")
            self.activity_metric.update_value("Unavailable", "Database error")
            self.recent_table.setRowCount(0)
            return

        self.inspection_metric.update_value(str(len(rows)), "Saved on this computer")
        self.photo_metric.update_value(
            str(sum(int(row.get("photo_count", 0)) for row in rows)),
            "Original photographs preserved",
        )
        if rows:
            created = str(rows[0].get("created_at", ""))
            self.activity_metric.update_value(created[:10] or "Saved", "Latest inspection")
        else:
            self.activity_metric.update_value("—", "No recent work yet")

        recent = rows[:5]
        self.recent_table.setRowCount(len(recent))
        for row_index, row in enumerate(recent):
            title = QTableWidgetItem(str(row.get("title") or "Untitled inspection"))
            title.setData(Qt.ItemDataRole.UserRole, str(row.get("folder_path", "")))
            status = str(row.get("status", "IN_PROGRESS")).replace("_", " ").title()
            self.recent_table.setItem(row_index, 0, title)
            self.recent_table.setItem(row_index, 1, QTableWidgetItem(str(row.get("photo_count", 0))))
            self.recent_table.setItem(row_index, 2, QTableWidgetItem(status))
        self.recent_table.resizeRowsToContents()
