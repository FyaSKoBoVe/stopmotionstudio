"""Live View placeholder widget."""

from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPixmap
import cv2
import numpy as np
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class LiveViewWidget(QWidget):
    motion_point_added = Signal(float, float)
    motion_point_moved = Signal(int, float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 300)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)

        self._base_pixmap: QPixmap | None = None
        self._onion_overlays: list[tuple[QPixmap, object, float]] = []
        self._comparison_mode = False
        self._motion_points: list[list[float]] = []
        self._motion_enabled = False
        self._motion_length = 100
        self._motion_drag_index: int | None = None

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

    def set_motion_path(self, points: list[list[float]], enabled: bool = True, length: int = 100) -> None:
        self._motion_points = [list(point) for point in points]
        self._motion_enabled = enabled
        self._motion_length = max(1, length)
        self.update()

    def clear_motion_path(self) -> None:
        self._motion_points = []
        self.update()

    def clear_onion_overlays(self) -> None:
        self._onion_overlays = []
        self.update()

    def _tinted_pixmap(self, pixmap: QPixmap, color, opacity: float) -> QPixmap:
        image = pixmap.toImage().convertToFormat(QImage.Format_RGBA8888)
        pixels = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
            image.height(), image.width(), 4
        )
        gray = cv2.cvtColor(pixels[:, :, :3], cv2.COLOR_RGB2GRAY).astype(np.float32)
        tinted = np.empty_like(pixels)
        tint_color = np.array([color.red(), color.green(), color.blue()], dtype=np.float32)
        tinted[:, :, :3] = (gray[:, :, None] * 0.35 + tint_color * 0.65).astype(np.uint8)
        tinted[:, :, 3] = int(255 * max(0.0, min(1.0, opacity)))
        tinted_image = QImage(
            tinted.data,
            image.width(),
            image.height(),
            image.width() * 4,
            QImage.Format_RGBA8888,
        )
        return QPixmap.fromImage(tinted_image.copy())

    def _draw_scaled_pixmap(self, painter: QPainter, pixmap: QPixmap, target) -> None:
        scaled = pixmap.scaled(target.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = target.left() + (target.width() - scaled.width()) // 2
        y = target.top() + (target.height() - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)

    def _display_rect(self):
        if self._base_pixmap is None:
            return self.rect().adjusted(24, 24, -24, -24)
        available = self.rect().adjusted(24, 24, -24, -24)
        scaled = self._base_pixmap.scaled(available.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = available.left() + (available.width() - scaled.width()) // 2
        y = available.top() + (available.height() - scaled.height()) // 2
        return self.rect_from_xywh(x, y, scaled.width(), scaled.height())

    def rect_from_xywh(self, x, y, width, height):
        from PySide6.QtCore import QRect
        return QRect(x, y, width, height)

    def _widget_to_normalized(self, position):
        target = self._display_rect()
        if not target.contains(position):
            return None
        x = (position.x() - target.left()) / max(1, target.width())
        y = (position.y() - target.top()) / max(1, target.height())
        return [max(0.0, min(1.0, x)), max(0.0, min(1.0, y))]

    def mousePressEvent(self, event) -> None:
        if not self._motion_enabled:
            return super().mousePressEvent(event)
        normalized = self._widget_to_normalized(event.position())
        if normalized is None:
            return
        target = self._display_rect()
        for index, point in enumerate(self._motion_points):
            x = target.left() + point[0] * target.width()
            y = target.top() + point[1] * target.height()
            if ((event.position().x() - x) ** 2 + (event.position().y() - y) ** 2) <= 12 ** 2:
                self._motion_drag_index = index
                return
        self.motion_point_added.emit(normalized[0], normalized[1])

    def mouseMoveEvent(self, event) -> None:
        if self._motion_drag_index is None:
            return
        normalized = self._widget_to_normalized(event.position())
        if normalized is not None:
            self.motion_point_moved.emit(self._motion_drag_index, normalized[0], normalized[1])

    def mouseReleaseEvent(self, event) -> None:
        self._motion_drag_index = None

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
                self._draw_scaled_pixmap(painter, self._base_pixmap, left)
                if self._onion_overlays:
                    overlay_pixmap, color, opacity = self._onion_overlays[0]
                    tinted = self._tinted_pixmap(overlay_pixmap, color, opacity)
                    self._draw_scaled_pixmap(painter, tinted, right)
                painter.setPen(QColor("#aeb8c6"))
                painter.drawText(left, Qt.AlignBottom | Qt.AlignHCenter, "Corrente")
                painter.drawText(right, Qt.AlignBottom | Qt.AlignHCenter, "Confronto")
            else:
                self._draw_scaled_pixmap(painter, self._base_pixmap, target)
                for overlay_pixmap, color, opacity in self._onion_overlays:
                    tinted = self._tinted_pixmap(overlay_pixmap, color, opacity)
                    self._draw_scaled_pixmap(painter, tinted, target)

        if self._motion_enabled and self._motion_points:
            target = self._display_rect()
            points = self._motion_points[-self._motion_length:] if self._motion_length else []
            pixel_points = [
                (int(target.left() + point[0] * target.width()), int(target.top() + point[1] * target.height()))
                for point in points
            ]
            painter.setPen(QColor("#00d4ff"))
            for first, second in zip(pixel_points, pixel_points[1:]):
                painter.drawLine(first[0], first[1], second[0], second[1])
            for index, (x, y) in enumerate(pixel_points):
                painter.setBrush(QColor("#00d4ff" if index == len(pixel_points) - 1 else "#ffffff"))
                painter.setPen(QColor("#007f9f"))
                painter.drawEllipse(x - 5, y - 5, 10, 10)
            if len(pixel_points) >= 2:
                x1, y1 = pixel_points[-2]
                x2, y2 = pixel_points[-1]
                painter.setPen(QColor("#00d4ff"))
                painter.setBrush(QColor("#00d4ff"))
                import math
                angle = math.atan2(y2 - y1, x2 - x1)
                size = 10
                for delta in (2.7, -2.7):
                    ax = int(x2 + size * math.cos(angle + delta))
                    ay = int(y2 + size * math.sin(angle + delta))
                    painter.drawLine(x2, y2, ax, ay)

        painter.setPen(QColor("#707985"))
        painter.setFont(QFont("Sans", 11, QFont.Bold))
        painter.end()
