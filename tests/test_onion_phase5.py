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


def test_difference_mode_can_be_enabled(app):
    view = LiveViewWidget()
    view.set_difference_mode(True, sensitivity=75)
    assert view._difference_mode
    assert not view._comparison_mode
    assert view._difference_sensitivity == 75

    view.set_comparison_mode(True)
    assert view._comparison_mode
    assert not view._difference_mode
    view.close()


def test_difference_pixmap_highlights_changed_pixels(app):
    view = LiveViewWidget()
    current = QPixmap(8, 8)
    current.fill(QColor("blue"))
    reference = QPixmap(8, 8)
    reference.fill(QColor("red"))

    difference = view._difference_pixmap(current, reference, current.size(), sensitivity=100)
    pixel = difference.toImage().pixelColor(4, 4)

    assert pixel.blue() > pixel.green()
    view.close()


def test_tinted_onion_layer_uses_requested_opacity(app):
    view = LiveViewWidget()
    pixmap = QPixmap(8, 8)
    pixmap.fill(QColor("white"))

    tinted = view._tinted_pixmap(pixmap, QColor("red"), 0.4).toImage()

    assert tinted.pixelColor(0, 0).alpha() == 102
    view.close()
