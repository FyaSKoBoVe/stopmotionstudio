"""Application bootstrap for StopMotion Studio."""

import sys

from PySide6.QtWidgets import QApplication

from .ui.main_window import MainWindow
from .ui.theme import apply_modern_theme
from .core.preferences import PreferenceManager
from .core.logging_config import configure_logging
from .core.diagnostics import missing_required_dependencies
from .resources import application_icon


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("StopMotion Studio")
    app.setOrganizationName("StopMotion Studio")
    app.setApplicationVersion("0.1.0")
    app.setWindowIcon(application_icon())
    log_path = configure_logging()
    preferences = PreferenceManager()
    preferences.load()
    apply_modern_theme(app, preferences.data["theme"])

    window = MainWindow(preferences=preferences)
    missing = missing_required_dependencies()
    if missing:
        window.statusBar().showMessage(f"Dipendenze esterne mancanti: {', '.join(missing)}", 10000)
    window.showMaximized()
    return app.exec()
