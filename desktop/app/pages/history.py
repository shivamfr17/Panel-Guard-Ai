from __future__ import annotations

import sqlite3
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QHeaderView, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from desktop.services.sqlite_store import list_inspections
from desktop.app.widgets import PageHeader, SectionCard, action_button, page_margins


class InspectionHistoryPage(QWidget):
    def __init__(self, on_new_inspection) -> None:
        super().__init__()
        self.on_new_inspection = on_new_inspection
        layout = QVBoxLayout(self)
        page_margins(layout)
        layout.addWidget(PageHeader(
            "Inspection history",
            "All inspection workspaces saved on this computer. Select a row to open its folder.",
        ))

        card = SectionCard("Saved workspaces", "Original photos and analysis outputs are stored locally.")
        actions = QHBoxLayout()
        self.refresh_button = action_button("Refresh list")
        self.refresh_button.clicked.connect(self.refresh)
        self.open_button = action_button("Open selected folder")
        self.open_button.clicked.connect(self.open_selected_folder)
        self.new_button = action_button("＋  New inspection", primary=True)
        self.new_button.clicked.connect(self.on_new_inspection)
        actions.addWidget(self.refresh_button)
        actions.addWidget(self.open_button)
        actions.addStretch(1)
        actions.addWidget(self.new_button)
        card.body.addLayout(actions)

        self.empty_label = QLabel("No inspections yet. Start a new inspection to create your first workspace.")
        self.empty_label.setObjectName("muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.setMinimumHeight(75)
        card.body.addWidget(self.empty_label)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Inspection", "Photographs", "Status", "Created", "Location"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2, 3):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._update_open_button)
        self.table.cellDoubleClicked.connect(lambda *_: self.open_selected_folder())
        card.body.addWidget(self.table, 1)
        layout.addWidget(card, 1)
        self.refresh()

    def refresh(self) -> None:
        try:
            rows = list_inspections(limit=500)
        except (OSError, RuntimeError, sqlite3.Error) as exc:
            self.table.setRowCount(0)
            self.empty_label.setText(f"Could not read the inspection database: {exc}")
            self.empty_label.show()
            self.table.hide()
            self.open_button.setEnabled(False)
            return

        self.table.setRowCount(len(rows))
        self.empty_label.setVisible(not rows)
        self.table.setVisible(bool(rows))
        for row_index, row in enumerate(rows):
            folder = str(row.get("folder_path", ""))
            created = str(row.get("created_at", "")).replace("T", " ")
            status = str(row.get("status", "IN_PROGRESS")).replace("_", " ").title()
            title_item = QTableWidgetItem(str(row.get("title") or "Untitled inspection"))
            title_item.setData(Qt.ItemDataRole.UserRole, folder)
            self.table.setItem(row_index, 0, title_item)
            self.table.setItem(row_index, 1, QTableWidgetItem(str(row.get("photo_count", 0))))
            self.table.setItem(row_index, 2, QTableWidgetItem(status))
            self.table.setItem(row_index, 3, QTableWidgetItem(created[:16]))
            self.table.setItem(row_index, 4, QTableWidgetItem(Path(folder).name if folder else "—"))
        self._update_open_button()

    def _update_open_button(self) -> None:
        self.open_button.setEnabled(self.table.currentRow() >= 0)

    def open_selected_folder(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        item = self.table.item(row, 0)
        folder = Path(item.data(Qt.ItemDataRole.UserRole) or "")
        if not folder.is_dir():
            QMessageBox.warning(self, "Folder not found", "The saved inspection folder could not be found on this computer.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
