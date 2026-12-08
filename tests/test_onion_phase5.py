import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from stopmotionstudio.ui.live_view import LiveViewWidget


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([sys.argv[0]])
    yield application


def test_onion_overlays_can_be_set_and_cleared(app):
    view = LiveViewWidget()
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor("white"))

    view.set_onion_overlays([(pixmap, QColor("red"), 0.45)])
    assert len(view._onion_overlays) == 1

    view.set_comparison_mode(True)
    assert view._comparison_mode

    view.clear_onion_overlays()
    assert view._onion_overlays == []
    view.close()


def test_tinted_onion_layer_uses_requested_opacity(app):
    view = LiveViewWidget()
    pixmap = QPixmap(8, 8)
    pixmap.fill(QColor("white"))

    tinted = view._tinted_pixmap(pixmap, QColor("red"), 0.4).toImage()

    assert tinted.pixelColor(0, 0).alpha() == 102
    view.close()
