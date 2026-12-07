"""Bottom timeline widget for Phase 1."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor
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

        colors = ["#4a5563", "#536170", "#5f6d7a", "#697884", "#7a8791", "#6a7782", "#596874", "#4d5a66"]
        for index, color in enumerate(colors, start=1):
            item = QListWidgetItem()
            item.setSizeHint(QSize(112, 96))
            item.setText(f"  {index:03d}")
            item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            item.setBackground(QColor(color))
            item.setForeground(QColor("#ffffff"))
            self.frames.addItem(item)

        layout.addWidget(self.frames)
