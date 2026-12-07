import sys

from PySide6.QtWidgets import QApplication, QScrollArea

from stopmotionstudio.ui.camera_panel import CameraPanel
from stopmotionstudio.ui.project_panel import ProjectPanel


def test_both_sidebars_have_scroll_areas():
    app = QApplication.instance() or QApplication([sys.argv[0]])

    camera = CameraPanel()
    project = ProjectPanel()

    assert len(camera.findChildren(QScrollArea)) == 1
    assert len(project.findChildren(QScrollArea)) == 1

    assert camera.minimumWidth() > 0
    assert project.minimumWidth() > 0

    camera.close()
    project.close()
