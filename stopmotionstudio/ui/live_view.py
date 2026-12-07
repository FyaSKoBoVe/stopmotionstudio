"""Live View placeholder widget."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
import cv2
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class LiveViewWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)

        self._label = QLabel("LIVE VIEW")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setStyleSheet("color: #8a929d; font-size: 18px; font-weight: 700; letter-spacing: 2px;")
        layout.addWidget(self._label)

    def set_frame(self, frame) -> None:
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        height, width = rgb.shape[:2]
        image = QImage(rgb.data, width, height, width * 3, QImage.Format_RGB888).copy()
        preview_size = self.size()
        preview_size.setWidth(max(1, preview_size.width() - 48))
        preview_size.setHeight(max(1, preview_size.height() - 48))
        self._label.clear()
        self._label.setPixmap(QPixmap.fromImage(image).scaled(preview_size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def set_preview(self, path) -> None:
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self._label.clear()
            self._label.setText("LIVE VIEW")
            return
        self._label.clear()
        preview_size = self.size()
        preview_size.setWidth(max(1, preview_size.width() - 48))
        preview_size.setHeight(max(1, preview_size.height() - 48))
        self._label.setPixmap(pixmap.scaled(preview_size, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0b0d10"))

        size = 24
        for y in range(0, self.height(), size):
            for x in range(0, self.width(), size):
                color = QColor("#11141a") if ((x // size + y // size) % 2) == 0 else QColor("#0e1116")
                painter.fillRect(x, y, size, size, color)

        painter.setPen(QColor("#252a31"))
        center_x = self.width() // 2
        center_y = self.height() // 2
        painter.drawLine(center_x - 10, center_y, center_x + 10, center_y)
        painter.drawLine(center_x, center_y - 10, center_x, center_y + 10)
        painter.setPen(QColor("#707985"))
        painter.setFont(QFont("Sans", 11, QFont.Bold))
        painter.drawText(self.rect().adjusted(0, 0, 0, -18), Qt.AlignBottom | Qt.AlignHCenter, "Nessuna sorgente collegata")
        painter.end()
