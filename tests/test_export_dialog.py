import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QMenu

from stopmotionstudio.core.preferences import PreferenceManager
from stopmotionstudio.core.project import ProjectManager
from stopmotionstudio.ui.export_dialog import ExportDialog
from stopmotionstudio.ui.main_window import MainWindow


def _app():
    return QApplication.instance() or QApplication([sys.argv[0]])


def test_export_dialog_opens_and_updates_destination_extension(tmp_path):
    _app()
    project = ProjectManager()
    project.create(tmp_path / "project", "Export dialog")

    dialog = ExportDialog(project)

    assert dialog.windowTitle() == "Esporta animazione"
    assert dialog.destination.path().endswith("Export dialog.mp4")
    dialog.format.setCurrentText("GIF")
    assert dialog.destination.path().endswith("Export dialog.gif")
    dialog.close()


def test_export_menu_opens_export_dialog(tmp_path, monkeypatch):
    app = _app()
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "project", "Export menu")
    opened = []
    monkeypatch.setattr(
        ExportDialog,
        "exec",
        lambda dialog: opened.append(dialog.windowTitle()) or 0,
    )

    export_menu = next(
        menu
        for menu in window.menuBar().findChildren(QMenu)
        if menu.title() == "Esporta"
    )
    export_action = next(
        action
        for action in export_menu.actions()
        if action.text() == "Esporta animazione…"
    )
    export_action.trigger()
    app.processEvents()

    assert opened == ["Esporta animazione"]
    window.project_manager.dirty = False
    window.close()
