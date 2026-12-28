from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> int:
    if "--self-check" in sys.argv[1:]:
        from desktop.services.software_update import verify_loader
        verify_loader()
        from desktop.app.diagnostics import main as diagnostics_main
        return diagnostics_main()

    from desktop.services.software_update import installed
    updater = trial = None
    recovered = False
    try:
        updater = installed()
        if updater:
            trial = updater.activate()
    except Exception:
        recovered = True
        if updater:
            try:
                updater.restore()
            except OSError:
                pass

    from PySide6.QtWidgets import QApplication, QMessageBox
    from desktop.app.main_window import MainWindow, app_icon
    from desktop.app.startup import StartupDialog

    app = QApplication(sys.argv)
    app.setApplicationName("Panel Guard AI")
    app.setOrganizationName("Panel Guard AI")
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon("panel-guard", 96))
    if recovered:
        QMessageBox.warning(None, "Update recovery",
                            "An update could not start. Panel Guard AI is using the bundled version.")
    welcome = StartupDialog()
    if not welcome.exec():
        if trial:
            # Closing the welcome screen has not tested the main window yet.
            if trial.get("testing"):
                updater.retry(trial)
        return 0
    window = MainWindow(startup_report=welcome.report)
    welcome.deleteLater()
    window.show()
    if trial:
        updater.ready(trial)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
