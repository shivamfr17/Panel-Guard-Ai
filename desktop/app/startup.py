"""Start required local checks once and let the workspace follow their progress."""
from PySide6.QtCore import QElapsedTimer, QObject, Qt, QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QStackedWidget, QVBoxLayout,
)

from desktop.app.main_window import TaskWorker, icon_pixmap, set_button_icon, illustration
from desktop.services.hardware_info import get_hardware_report
from desktop.services.runtime_check import run_ai_runtime_checks


class StartupChecks(QObject):
    """A GUI-thread relay that outlives the welcome dialog when Start is pressed."""

    hardware_found = Signal(object)
    checked = Signal(object)
    progress = Signal(object)
    completed = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.results = []
        self.report = None
        self.error = None
        self.checked.connect(self._record)
        self.worker = TaskWorker(self._scan, self)
        self.worker.succeeded.connect(self._success)
        self.worker.failed.connect(self._failure)
        self.worker.finished.connect(self._finished)
        self.worker.finished.connect(self.worker.deleteLater)

    def _scan(self):
        hardware = get_hardware_report()
        self.hardware_found.emit(hardware)
        return hardware, run_ai_runtime_checks(self.checked.emit)

    @Slot(object)
    def _record(self, result):
        self.results.append(result)
        self.progress.emit(result)

    @Slot(object)
    def _success(self, report):
        self.report = report

    @Slot(str)
    def _failure(self, error):
        self.error = error

    @Slot()
    def _finished(self):
        self.worker = None
        self.completed.emit()


class StartupDialog(QDialog):
    names = ("Graphics", "OpenCV", "Tesseract OCR", "Grounding DINO", "Qwen3-VL 2B")

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Panel Guard AI")
        self.setMinimumWidth(640)
        self.setStyleSheet("""
            QDialog {background:#f7fafc}
            QLabel {color:#334155; font-size:14px; background:transparent}
            QFrame#hero {background:#102b39; border-radius:16px}
            #hero QLabel {color:#d1e7ec}
            QLabel#title {color:white; font-size:28px; font-weight:bold}
            #checks {background:white; border:1px solid #dbe5ec; border-radius:12px}
            QPushButton {background:white; color:#254556; padding:10px 20px;
                border:1px solid #cbd5e1; border-radius:8px; font-weight:bold}
            QPushButton:hover {background:#e2f5f2}
            QPushButton#start {background:#0f766e; color:white; border:none}
            QPushButton#start:hover {background:#115e59}
            QPushButton:disabled, QPushButton#start:disabled {background:#dce5eb; color:#516371}
            QProgressBar {background:#dce5eb; border:none; border-radius:3px}
            QProgressBar::chunk {background:#0d9488; border-radius:3px}
        """)
        root = QVBoxLayout(self)
        root.setContentsMargins(22, 22, 22, 22)
        root.setSpacing(14)
        hero = QFrame()
        hero.setObjectName("hero")
        row = QHBoxLayout(hero)
        logo = QLabel()
        logo.setPixmap(icon_pixmap("panel-guard", 112))
        row.addWidget(logo)
        intro = QVBoxLayout()
        title = QLabel("Panel Guard AI")
        title.setObjectName("title")
        intro.addWidget(title)
        self.about = QLabel("Inspect panel photos, read wire labels, compare them with a reference list and export a report. Processing stays on this computer.")
        self.about.setWordWrap(True)
        intro.addWidget(self.about)
        self.description = self.about.text()
        row.addLayout(intro, 1)
        root.addWidget(hero)
        self.heading = QLabel()
        self.heading.setStyleSheet("font-size:19px; font-weight:bold; color:#102b39")
        root.addWidget(self.heading)
        self.progress = QProgressBar()
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.setRange(0, len(self.names))
        root.addWidget(self.progress)
        box = QFrame()
        box.setObjectName("checks")
        rows = QVBoxLayout(box)
        rows.setContentsMargins(16, 12, 16, 12)
        rows.setSpacing(10)
        self.states = {}
        for name in self.names:
            line = QHBoxLayout()
            line.addWidget(QLabel(name))
            state = QLabel()
            state.setTextFormat(Qt.TextFormat.PlainText)
            state.setWordWrap(True)
            state.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.states[name] = state
            line.addWidget(state, 1)
            rows.addLayout(line)
        self.pages = QStackedWidget()
        self.pages.addWidget(box)
        guide = QFrame()
        guide.setObjectName("checks")
        cards = QHBoxLayout(guide)
        for name, caption in (("photos", "Import photos"), ("inspect", "Check labels"),
                              ("report", "Export a report")):
            column = QVBoxLayout()
            glyph = QLabel()
            glyph.setPixmap(illustration(name, 72).pixmap(72, 72))
            glyph.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addStretch()
            column.addWidget(glyph)
            text = QLabel(caption)
            text.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(text)
            column.addStretch()
            cards.addLayout(column, 1)
        self.pages.addWidget(guide)
        root.addWidget(self.pages)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.TextFormat.PlainText)
        root.addWidget(self.note)
        buttons = QHBoxLayout()
        self.retry = QPushButton("Check again")
        set_button_icon(self.retry, "refresh-cw", 16, "#334155")
        self.retry.clicked.connect(self.begin)
        buttons.addWidget(self.retry)
        self.details = QPushButton("System results")
        self.details.setCheckable(True)
        self.details.toggled.connect(self._toggle_details)
        buttons.addWidget(self.details)
        buttons.addStretch()
        self.start = QPushButton("Start")
        self.start.setObjectName("start")
        self.start.setDefault(True)
        self.start.setMinimumWidth(116)
        self.start.clicked.connect(self.accept)
        buttons.addWidget(self.start)
        root.addLayout(buttons)
        self.clock = QElapsedTimer()
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.scan = None
        self.report = None
        self.begin()

    @property
    def worker(self):
        return self.scan.worker if self.scan else None

    def accept(self):
        if self.worker is not None:
            self.timer.stop()
            self.report = self.scan
        if self.report is not None:
            super().accept()

    def begin(self):
        if self.worker is not None:
            return
        self.report = None
        self.details.setChecked(False)
        self.details.hide()
        self.pages.setCurrentIndex(0)
        self.clock.start()
        self.timer.start()
        self.about.setText("Open your workspace now. Local checks continue in the background.")
        self._tick()
        self.note.setText("You can import photos now. Each tool becomes available when its check passes.")
        self.retry.setEnabled(False)
        self.start.setEnabled(True)
        self.progress.setValue(0)
        for state in self.states.values():
            state.setStyleSheet("color:#64748b")
            state.setText("Waiting")
            state.setToolTip("")
        self.states["Graphics"].setText("Checking…")
        if self.scan:
            self.scan.deleteLater()
        self.scan = StartupChecks(self)
        self.scan.hardware_found.connect(self._hardware)
        self.scan.progress.connect(self._checked)
        self.scan.completed.connect(self._finished)
        self.worker.start()

    def _toggle_details(self, show):
        self.pages.setCurrentIndex(0 if show else 1)
        self.details.setText("Overview" if show else "System results")
        self.heading.setText("System results" if show else "Welcome to Panel Guard AI")

    def _tick(self):
        seconds = self.clock.elapsed() // 1000
        self.heading.setText(f"System check  ·  {seconds // 60:02d}:{seconds % 60:02d}")

    def _record(self, name, text, ready, details):
        state = self.states[name]
        state.setText(text)
        state.setToolTip(details)
        state.setStyleSheet("font-weight:bold; color:" + ("#0f766e" if ready else "#99510c"))
        index = self.names.index(name) + 1
        self.progress.setValue(index)
        if index < len(self.names):
            self.states[self.names[index]].setText("Checking…")

    @Slot(object)
    def _hardware(self, hardware):
        adapters = hardware.graphics_adapters
        self._record("Graphics", " · ".join(adapters) if adapters else "No adapter detected",
                     bool(adapters), "Local models run on the CPU.")

    @Slot(object)
    def _checked(self, check):
        self._record(check.name, "Ready" if check.available else "Needs setup",
                     check.available, "\n".join(check.details))

    @Slot(object)
    def _complete(self, result):
        self.timer.stop()
        self.about.setText(self.description)
        self.report = result
        hardware, checks = result
        self._toggle_details(False)
        self.details.show()
        missing = [check.name for check in checks if not check.available]
        memory = f" · {hardware.ram_gb:.1f} GB RAM" if hardware.ram_gb else ""
        graphics = " · ".join(hardware.graphics_adapters) or "No graphics adapter detected"
        status = "Needs setup in Settings — " + ", ".join(missing) if missing else "All local tools are ready."
        self.note.setText(f"{graphics}\n{hardware.processors} logical cores{memory} · CPU inference\n{status}")

    @Slot(str)
    def _failed(self, message):
        self.timer.stop()
        self.heading.setText("System check interrupted")
        self.note.setText(message[:240])
        for state in self.states.values():
            if state.text() in ("Waiting", "Checking…"):
                state.setText("Unchecked")

    @Slot()
    def _finished(self):
        if self.report is self.scan:
            return  # The workspace owns the checks now.
        if self.scan.report is not None:
            self._complete(self.scan.report)
        else:
            self._failed(self.scan.error or "The system check did not complete.")
        self.retry.setEnabled(True)
        self.start.setEnabled(self.report is not None)

    def reject(self):
        if self.worker is not None:
            self.note.setText("Please wait for the running check to finish before closing.")
            return
        super().reject()
