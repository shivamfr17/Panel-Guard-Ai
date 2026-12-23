from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def main() -> int:
    if "--self-check" in sys.argv[1:]:
        from desktop.app.diagnostics import main as diagnostics_main
        return diagnostics_main()

    from PySide6.QtWidgets import QApplication
    from desktop.app.main_window import MainWindow, app_icon
    from desktop.app.startup import StartupDialog

    app = QApplication(sys.argv)
    app.setApplicationName("Panel Guard AI")
    app.setOrganizationName("Panel Guard AI")
    app.setStyle("Fusion")
    app.setWindowIcon(app_icon("panel-guard", 96))
    welcome = StartupDialog()
    if not welcome.exec():
        return 0
    window = MainWindow(startup_report=welcome.report)
    welcome.deleteLater()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
