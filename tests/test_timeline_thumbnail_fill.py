import sys

from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import QApplication

from stopmotionstudio.ui.timeline import TimelineWidget


def test_zoom_changes_thumbnail_size_without_empty_icon_width(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()

    pixmap = QPixmap(320, 180)
    pixmap.fill(QColor("blue"))

    timeline.frames.clear()
    from PySide6.QtWidgets import QListWidgetItem
    item = QListWidgetItem("001")
    item.setData(1, pixmap)
    timeline.frames.addItem(item)

    timeline.set_zoom(240)
    assert timeline.frames.item(0).sizeHint().width() == 240

    timeline.set_zoom(120)
    assert timeline.frames.item(0).sizeHint().width() == 120

    timeline.close()
