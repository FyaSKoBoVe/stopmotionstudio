"""Bottom timeline widget for Phase 1."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)


class TimelineRuler(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.duration_seconds = 0.0
        self.current_seconds = 0.0
        self.pixels_per_second = 40.0

    def set_time(self, duration_seconds: float, current_seconds: float, fps: int) -> None:
        self.duration_seconds = max(0.0, duration_seconds)
        self.current_seconds = max(0.0, min(current_seconds, duration_seconds))
        self.pixels_per_second = 40.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#15191f"))
        painter.setPen(QColor("#707985"))

        duration = max(1.0, self.duration_seconds)
        interval = 1.0
        if duration > 120:
            interval = 10.0
        elif duration > 30:
            interval = 5.0

        x = 0
        second = 0.0
        while second <= duration:
            x = int(second * self.pixels_per_second)
            if x > self.width():
                break
            painter.drawLine(x, 15, x, 24)
            painter.drawText(x + 3, 13, f"{second:.0f}s")
            second += interval

        playhead_x = int(self.current_seconds * self.pixels_per_second)
        if playhead_x <= self.width():
            painter.setPen(QColor("#5b8def"))
            painter.setBrush(QColor("#5b8def"))
            painter.drawRect(playhead_x - 1, 0, 3, self.height())
        painter.end()


class TimelineWidget(QWidget):
    frame_selected = Signal(int)
    order_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 8)
        layout.setSpacing(5)

        header = QHBoxLayout()
        title = QLabel("TIMELINE")
        title.setObjectName("panelTitle")
        header.addWidget(title)
        header.addStretch()
        for text in ("◀", "▶", "■"):
            button = QPushButton(text)
            button.setFixedSize(30, 26)
            header.addWidget(button)
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(160, 280)
        self.zoom_slider.setValue(160)
        self.zoom_slider.setFixedWidth(120)
        header.addWidget(self.zoom_slider)
        layout.addLayout(header)

        self.time_ruler = TimelineRuler()
        self.time_ruler.setFixedHeight(24)
        layout.addWidget(self.time_ruler)

        self.frames = QListWidget()
        self.frames.setSelectionMode(QListWidget.ExtendedSelection)
        self.frames.setDragEnabled(True)
        self.frames.setAcceptDrops(True)
        self.frames.setDragDropMode(QListWidget.InternalMove)
        self.frames.setDefaultDropAction(Qt.MoveAction)
        self.frames.setFlow(QListWidget.LeftToRight)
        self.frames.setWrapping(False)
        self.frames.setResizeMode(QListWidget.Fixed)
        self.frames.setFixedHeight(138)
        self.frames.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.frames.currentRowChanged.connect(self.frame_selected.emit)
        self.frames.model().rowsMoved.connect(lambda *args: self.order_changed.emit())
        self.zoom_slider.valueChanged.connect(self.set_zoom)
        layout.addWidget(self.frames)

    def selected_indices(self) -> list[int]:
        return sorted(index.row() for index in self.frames.selectedIndexes())

    def set_time(self, duration_seconds: float, current_frame: int, fps: int) -> None:
        current_seconds = current_frame / max(1, fps)
        visible_width = max(1, self.frames.width())
        self.time_ruler.pixels_per_second = max(20.0, visible_width / max(duration_seconds, 1.0))
        self.time_ruler.set_time(duration_seconds, current_seconds, fps)

    def set_zoom(self, width: int) -> None:
        for index in range(self.frames.count()):
            item = self.frames.item(index)
            item.setSizeHint(QSize(width, 116))
            icon = item.icon()
            if not icon.isNull():
                item.setIcon(QIcon(icon.pixmap(width - 16, 94).scaled(width - 16, 94, Qt.KeepAspectRatio, Qt.SmoothTransformation)))

    def set_frames(self, project_root, frame_list) -> None:
        self.frames.clear()
        if project_root is None:
            return
        for index, frame in enumerate(frame_list, start=1):
            item = QListWidgetItem(f"{index:03d}")
            item.setSizeHint(QSize(160, 116))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            relative = frame.correction or frame.original
            preview_path = project_root / relative
            pixmap = QPixmap(str(preview_path))
            if pixmap.isNull():
                pixmap = QPixmap(str(project_root / frame.preview))
            if not pixmap.isNull():
                item.setIcon(QIcon(pixmap.scaled(160, 94, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                item.setData(Qt.DecorationRole, pixmap)
            else:
                item.setBackground(QColor("#4a5563"))
            item.setForeground(QColor("#ffffff"))
            item.setData(Qt.UserRole, frame.id)
            self.frames.addItem(item)
        if frame_list:
            self.frames.setCurrentRow(0)
