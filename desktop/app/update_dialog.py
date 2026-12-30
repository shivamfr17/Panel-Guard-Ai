"""Windows update controls. No network activity until the user clicks Check."""
import sys
from pathlib import Path

from PySide6.QtCore import QProcess, QProcessEnvironment, Qt
from PySide6.QtWidgets import (
    QDialog, QHBoxLayout, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout,
)

from desktop.services.software_update import installed


class UpdateDialog(QDialog):
    def __init__(self, parent, worker_factory, updater=None):
        super().__init__(parent)
        self.setWindowTitle("Software updates")
        self.setMinimumWidth(470)
        self.setMaximumWidth(580)
        self.worker_factory = worker_factory
        self.worker = self.plan = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)
        title = QLabel("Panel Guard AI updates")
        title.setObjectName("panel_heading")
        layout.addWidget(title)
        self.build = QLabel()
        self.status = QLabel()
        for label in (self.build, self.status):
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        self.bar = QProgressBar()
        self.bar.hide()
        layout.addWidget(self.bar)
        note = QLabel("Update checks contact GitHub. Your inspections, photos and reports stay on this PC.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        actions = QHBoxLayout()
        self.restore = QPushButton("Restore bundled version")
        self.restore.clicked.connect(self.restore_base)
        self.restore.hide()
        actions.addWidget(self.restore)
        actions.addStretch()
        self.close_button = QPushButton("Close")
        self.close_button.clicked.connect(self.reject)
        actions.addWidget(self.close_button)
        self.action = QPushButton("Check for updates")
        self.action.setDefault(True)
        actions.addWidget(self.action)
        layout.addLayout(actions)
        try:
            self.updater = updater or installed()
            if not self.updater:
                self.status.setText("Updates are available in the Windows installer from this project.")
                self.action.hide()
                return
            current = self.updater.current()
            self.build.setText(f"Branch   {self.updater.channel}\nBuild   {current[:10]}")
            self.restore.setVisible(current != self.updater.base)
            self.action.clicked.connect(self.perform)
            if self.updater.pending():
                self.restart_ready(f"Update {current[:10]} is ready. Restart to apply it.")
            else:
                self.perform()
        except Exception:
            self.status.setText("Build information is unavailable. Repair the installation to enable updates.")
            self.action.hide()

    def perform(self):
        if self.worker:
            return
        if self.plan:
            plan = self.plan
            self.status.setText("Downloading and verifying the update…")

            def task(progress):
                self.updater.install(plan, lambda i, n: progress("update", i, n, ""))
                return plan.commit
        else:
            self.status.setText("Checking the project on GitHub…")

            def task(progress):
                return self.updater.check()
        self.action.setEnabled(False)
        self.close_button.setEnabled(False)
        self.restore.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.worker = self.worker_factory(task, self, pass_progress=True)
        self.worker.progress.connect(self.show_progress)
        self.worker.succeeded.connect(self.completed)
        self.worker.failed.connect(self.failed)
        self.worker.finished.connect(self.finished_work)
        self.worker.start()

    def show_progress(self, _, index, count, text):
        self.bar.setRange(0, count)
        self.bar.setValue(index-1)
        self.status.setText(f"Verifying file {index} of {count}…")

    def failed(self, message):
        self.plan = None
        self.status.setText(message.split(": ", 1)[-1])
        self.action.setText("Check again")

    def completed(self, result):
        if self.plan:
            self.restart_ready(f"Update {result[:10]} verified. Restart to apply it.")
        elif result is None:
            self.status.setText("Your desktop software is up to date.")
            self.action.setText("Check again")
        else:
            self.plan = result
            self.status.setText(f"Build {result.commit[:10]} passed GitHub tests. "
                                f"The update includes {len(result.modules)} desktop files "
                                f"({result.size / 1024:.1f} KB). Restart after installation.")
            self.action.setText("Install update")

    def finished_work(self):
        self.worker.deleteLater()
        self.worker = None
        self.bar.hide()
        for button in (self.close_button, self.restore, self.action):
            button.setEnabled(True)

    def restore_base(self):
        if QMessageBox.question(self, "Restore bundled version",
                                "Return to the desktop version from your installer on the next launch?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        try:
            self.updater.restore()
        except OSError:
            self.status.setText("Could not change the update setting. Check local folder permissions.")
            return
        self.restart_ready("Restart to use the bundled version. Your inspection files will stay in place.")

    def restart_ready(self, text):
        self.status.setText(text)
        self.restore.hide()
        self.action.clicked.disconnect(self.perform)
        self.action.clicked.connect(self.restart)
        self.action.setText("Restart now")
        self.close_button.setText("Later")

    def restart(self):
        if self.worker:
            return
        main = self.parentWidget().window()
        page = main.new_inspection_page
        if (page._mobile_receiver is not None or page._worker is not None or
                main.hardware_page._worker is not None or main.hardware_page._backup_restore_worker is not None):
            self.status.setText("Finish running tasks and stop phone transfer first, or restart later.")
            return
        if QMessageBox.question(self, "Restart Panel Guard AI",
                                "Save your work before restarting. Restart now?",
                                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        process = QProcess()
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYINSTALLER_RESET_ENVIRONMENT", "1")
        process.setProcessEnvironment(env)
        process.setProgram(sys.executable)
        process.setWorkingDirectory(str(Path(sys.executable).parent))
        started = process.startDetached()
        if not (started[0] if isinstance(started, tuple) else started):
            self.status.setText("Please close and reopen Panel Guard AI to finish.")
            return
        self.accept()
        main.close()

    def reject(self):
        if not self.worker:
            super().reject()

    def closeEvent(self, event):
        if self.worker:
            event.ignore()
        else:
            super().closeEvent(event)
