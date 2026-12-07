"""Application bootstrap for StopMotion Studio."""

import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .ui.theme import apply_modern_theme
from .core.preferences import PreferenceManager


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("StopMotion Studio")
    app.setOrganizationName("StopMotion Studio")
    app.setApplicationVersion("0.1.0")
    preferences = PreferenceManager()
    preferences.load()
    apply_modern_theme(app, preferences.data["theme"])

    window = MainWindow(preferences=preferences)
    window.show()
    return app.exec()
