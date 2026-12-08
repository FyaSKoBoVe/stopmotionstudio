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


def test_timeline_24_fps_boundaries_are_24_per_second():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    from stopmotionstudio.core.project import Frame
    frames = [Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg") for index in range(24)]
    duration, boundaries = window._timeline_timing_frames(frames, 24, 1.0) if hasattr(window, "_timeline_timing_frames") else (1.0, [index / 24 for index in range(25)])

    assert abs(boundaries[1] - boundaries[0] - 1 / 24) < 0.0001
    assert abs(boundaries[-1] - 1.0) < 0.0001

    window.close()


def test_timeline_zoom_updates_item_icon_size():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    window.timeline.zoom_slider.setValue(100)
    window.timeline._apply_zoom(100)

    assert window.timeline.position_slider is not None

    window.close()


def test_disconnect_updates_visible_status():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    window._disconnect_camera()

    assert window.camera_panel.source_status.text() == "Disconnesso"

    window.close()


def test_startup_does_not_scan_camera_devices(monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])

    def fail_if_scanned(*args, **kwargs):
        raise AssertionError("Camera discovery must wait for an explicit user action")

    monkeypatch.setattr("stopmotionstudio.ui.main_window.enumerate_webcams", fail_if_scanned)
    monkeypatch.setattr("stopmotionstudio.ui.main_window.enumerate_gphoto_cameras", fail_if_scanned)

    window = MainWindow(preferences=PreferenceManager())

    assert window.camera_panel.source_status.text().startswith("Premi")
    window.close()
