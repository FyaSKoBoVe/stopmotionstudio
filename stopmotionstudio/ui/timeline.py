"""Bottom timeline widget for Phase 1."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class TimelineWidget(QWidget):
    frame_selected = Signal(int)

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
        layout.addLayout(header)

        self.frames = QListWidget()
        self.frames.setFlow(QListWidget.LeftToRight)
        self.frames.setWrapping(False)
        self.frames.setResizeMode(QListWidget.Fixed)
        self.frames.setFixedHeight(118)
        self.frames.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.frames.currentRowChanged.connect(self.frame_selected.emit)
        layout.addWidget(self.frames)

    def set_frames(self, project_root, frame_list) -> None:
        self.frames.clear()
        if project_root is None:
            return
        for index, frame in enumerate(frame_list, start=1):
            item = QListWidgetItem(f"{index:03d}")
            item.setSizeHint(QSize(112, 96))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            preview_path = project_root / frame.preview
            pixmap = QPixmap(str(preview_path))
            if not pixmap.isNull():
                item.setIcon(QIcon(pixmap.scaled(112, 72, Qt.KeepAspectRatio, Qt.SmoothTransformation)))
                item.setData(Qt.DecorationRole, pixmap)
            else:
                item.setBackground(QColor("#4a5563"))
            item.setForeground(QColor("#ffffff"))
            self.frames.addItem(item)
        if frame_list:
            self.frames.setCurrentRow(0)
