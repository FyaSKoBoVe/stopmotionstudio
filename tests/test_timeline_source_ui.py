import sys

from PySide6.QtWidgets import QApplication

from stopmotionstudio.core.preferences import PreferenceManager
from stopmotionstudio.ui.main_window import MainWindow


def test_timeline_has_real_time_ruler():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    assert window.timeline.time_ruler is not None

    window.timeline.set_time(12.0, 6, 12)
    assert window.timeline.time_ruler.duration_seconds == 12.0
    assert window.timeline.time_ruler.current_seconds == 6.0

    window.close()


def test_timeline_zoom_limits_and_scroll_control():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    assert window.timeline.zoom_slider.minimum() == 0
    assert window.timeline.zoom_slider.maximum() == 100
    assert window.timeline.position_slider is not None

    window.close()


def test_disconnect_updates_visible_status():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    window._disconnect_camera()

    assert window.camera_panel.source_status.text() == "Disconnesso"

    window.close()
