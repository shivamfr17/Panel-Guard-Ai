from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class TaskWorker(QThread):
    """Run a local task away from the Qt UI thread."""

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
