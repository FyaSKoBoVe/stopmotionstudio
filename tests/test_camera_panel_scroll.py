import sys

from PySide6.QtWidgets import QApplication, QScrollArea

from stopmotionstudio.ui.camera_panel import CameraPanel


def test_camera_panel_contains_vertical_scroll_area():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    panel = CameraPanel()

    scroll_areas = panel.findChildren(QScrollArea)

    assert len(scroll_areas) == 1
    assert scroll_areas[0].widgetResizable()

    panel.close()
