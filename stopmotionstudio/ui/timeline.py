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
