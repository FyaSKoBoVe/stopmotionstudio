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

        self._base_pixmap: QPixmap | None = None
        self._onion_overlays: list[tuple[QPixmap, object, float]] = []
        self._comparison_mode = False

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
        self._base_pixmap = QPixmap.fromImage(image)
        self._label.clear()
        self.update()

    def set_preview(self, path) -> None:
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self._label.clear()
            self._label.setText("LIVE VIEW")
            return
        self._label.clear()
        self._base_pixmap = pixmap
        self.update()

    def set_onion_overlays(self, overlays) -> None:
        self._onion_overlays = overlays
        self.update()

    def set_comparison_mode(self, enabled: bool) -> None:
        self._comparison_mode = enabled
        self.update()

    def clear_onion_overlays(self) -> None:
        self._onion_overlays = []
        self.update()

    def _tinted_pixmap(self, pixmap: QPixmap, color, opacity: float) -> QPixmap:
        image = pixmap.toImage().convertToFormat(QImage.Format_RGBA8888)
        for y in range(image.height()):
            for x in range(image.width()):
                pixel = image.pixelColor(x, y)
                gray = int(pixel.red() * 0.299 + pixel.green() * 0.587 + pixel.blue() * 0.114)
                image.setPixelColor(x, y, QColor(
                    int(gray * 0.35 + color.red() * 0.65),
                    int(gray * 0.35 + color.green() * 0.65),
                    int(gray * 0.35 + color.blue() * 0.65),
                    int(255 * opacity),
                ))
        return QPixmap.fromImage(image)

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
        if self._base_pixmap is not None:
            target = self.rect().adjusted(24, 24, -24, -24)
            if self._comparison_mode:
                left = target.adjusted(0, 0, -target.width() // 2, 0)
                right = target.adjusted(target.width() // 2, 0, 0, 0)
                painter.drawPixmap(left, self._base_pixmap.scaled(left.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                if self._onion_overlays:
                    overlay_pixmap, color, opacity = self._onion_overlays[0]
                    tinted = self._tinted_pixmap(overlay_pixmap, color, opacity)
                    painter.drawPixmap(right, tinted.scaled(right.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                painter.setPen(QColor("#aeb8c6"))
                painter.drawText(left, Qt.AlignBottom | Qt.AlignHCenter, "Corrente")
                painter.drawText(right, Qt.AlignBottom | Qt.AlignHCenter, "Confronto")
            else:
                painter.drawPixmap(target, self._base_pixmap.scaled(target.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))
                for overlay_pixmap, color, opacity in self._onion_overlays:
                    tinted = self._tinted_pixmap(overlay_pixmap, color, opacity)
                    painter.drawPixmap(target, tinted.scaled(target.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation))

        painter.setPen(QColor("#707985"))
        painter.setFont(QFont("Sans", 11, QFont.Bold))
        painter.end()
