import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication

from stopmotionstudio.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([sys.argv[0]])
    yield application


def test_main_window_builds(app):
    window = MainWindow()
    assert window.windowTitle() == "StopMotion Studio"
    assert not window.windowIcon().isNull()
    assert window.menuBar().actions()
    assert window.centralWidget() is not None
    assert window.statusBar() is not None
    window.close()
