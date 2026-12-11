from __future__ import annotations

import sys
from PySide6.QtWidgets import QApplication
from desktop.app.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Panel Guard AI")
    app.setOrganizationName("Panel Guard AI")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
