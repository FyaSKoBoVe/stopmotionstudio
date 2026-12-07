"""Application bootstrap for StopMotion Studio."""

import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .ui.theme import apply_modern_theme


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("StopMotion Studio")
    app.setOrganizationName("StopMotion Studio")
    app.setApplicationVersion("0.1.0")
    apply_modern_theme(app)

    window = MainWindow()
    window.show()
    return app.exec()
