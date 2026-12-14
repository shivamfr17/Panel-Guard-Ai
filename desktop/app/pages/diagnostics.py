from __future__ import annotations

from PySide6.QtCore import Qt, Slot
from PySide6.QtWidgets import (
    QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget,
)

from desktop.app.workers import TaskWorker
from desktop.app.widgets import MetricCard, PageHeader, SectionCard, action_button, page_margins
from desktop.services.hardware_info import get_hardware_report
from desktop.services.runtime_check import run_ai_runtime_checks


class RuntimeCard(SectionCard):
    def __init__(self, check, parent=None) -> None:
        super().__init__(check.name, parent=parent)
        status = QLabel(check.status.replace("_", " ").title())
        status.setObjectName("successText" if check.available else "warningText")
        self.body.addWidget(status)
        for detail in check.details:
            line = QLabel(f"•  {detail}")
            line.setObjectName("muted")
            line.setWordWrap(True)
            self.body.addWidget(line)


class HardwareDiagnosticsPage(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self._worker: TaskWorker | None = None
        layout = QVBoxLayout(self)
        page_margins(layout)
        layout.addWidget(PageHeader(
            "AI readiness",
            "See which local tools are ready. A missing optional model does not stop the core application from working.",
        ))

        action_row = QHBoxLayout()
        action_row.addWidget(QLabel("Local system and model checks"))
        action_row.addStretch(1)
        self.refresh_button = action_button("Refresh checks", primary=True)
        self.refresh_button.clicked.connect(self.refresh)
        action_row.addWidget(self.refresh_button)
        layout.addLayout(action_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 8, 0)
        content_layout.setSpacing(14)

        system_card = SectionCard(
            "This computer",
            "Hardware information is guidance only. Panel Guard AI does not require a dedicated GPU to open.",
        )
        self.system_grid = QGridLayout()
        self.system_grid.setHorizontalSpacing(10)
        self.system_grid.setVerticalSpacing(10)
        self.os_metric = MetricCard("Operating system", "Checking…")
        self.ram_metric = MetricCard("Installed RAM", "Checking…")
        self.cpu_metric = MetricCard("Processor threads", "Checking…")
        self.gpu_metric = MetricCard("Graphics", "Checking…")
        for index, metric in enumerate((self.os_metric, self.ram_metric, self.cpu_metric, self.gpu_metric)):
            self.system_grid.addWidget(metric, 0, index)
        system_card.body.addLayout(self.system_grid)
        self.system_notes = QLabel("Hardware scan has not completed.")
        self.system_notes.setObjectName("muted")
        self.system_notes.setWordWrap(True)
        system_card.body.addWidget(self.system_notes)
        content_layout.addWidget(system_card)

        runtime_card = SectionCard(
            "Local AI tools",
            "READY means the checked runtime is available. SETUP INCOMPLETE means an optional dependency or model file is missing.",
        )
        self.runtime_grid = QGridLayout()
        self.runtime_grid.setHorizontalSpacing(12)
        self.runtime_grid.setVerticalSpacing(12)
        runtime_card.body.addLayout(self.runtime_grid)
        content_layout.addWidget(runtime_card)
        note = QLabel(
            "GPU memory thresholds are guardrails, not speed or accuracy guarantees. If CUDA runs out of memory, supported detection tasks retry once on CPU. "
            "No drivers, packages or model weights are downloaded by these checks."
        )
        note.setObjectName("hintBox")
        note.setWordWrap(True)
        content_layout.addWidget(note)
        content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.refresh()

    def refresh(self) -> None:
        if self._worker is not None and self._worker.isRunning():
            return
        self.refresh_button.setEnabled(False)
        self.refresh_button.setText("Checking…")
        self.system_notes.setText("Scanning system hardware and optional local AI tools…")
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
        self.os_metric.update_value(report.operating_system)
        self.ram_metric.update_value(
            "Unknown" if report.ram_gb is None else f"{report.ram_gb:.1f} GB",
            "Information only; no fixed RAM gate",
        )
        self.cpu_metric.update_value(str(report.processors), "Logical processor threads")
        graphics = report.graphics_adapters or ["No adapter detected"]
        self.gpu_metric.update_value(report.graphics_type, ", ".join(graphics))
        self.system_notes.setText("  •  ".join(report.notes))

        while self.runtime_grid.count():
            item = self.runtime_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        for index, check in enumerate(checks):
            self.runtime_grid.addWidget(RuntimeCard(check), index // 2, index % 2)
        self.system_notes.setToolTip(report.execution_guidance)

    @Slot(str)
    def _show_failure(self, message: str) -> None:
        self.system_notes.setText(f"Checks could not complete: {message}")

    @Slot()
    def _finish_refresh(self) -> None:
        self._worker = None
        self.refresh_button.setEnabled(True)
        self.refresh_button.setText("Refresh checks")
