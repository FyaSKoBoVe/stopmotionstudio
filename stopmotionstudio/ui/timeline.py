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
        self.frame_boundaries: list[float] = []

    def set_time(self, duration_seconds: float, current_seconds: float, fps: int) -> None:
        self.duration_seconds = max(0.0, duration_seconds)
        self.current_seconds = max(0.0, min(current_seconds, duration_seconds))
        self.pixels_per_second = 40.0
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#15191f"))
        painter.setPen(QColor("#707985"))

        duration = max(0.001, self.duration_seconds)
        ruler_width = max(1, self.width())
        self.pixels_per_second = ruler_width / duration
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

        painter.setPen(QColor("#343b45"))
        for boundary in self.frame_boundaries:
            boundary_x = int(boundary * self.pixels_per_second)
            if 0 <= boundary_x <= self.width():
                painter.drawLine(boundary_x, 12, boundary_x, 24)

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
        self.zoom_slider.setRange(0, 100)
        self.zoom_slider.setValue(0)
        self.zoom_slider.setFixedWidth(150)
        self.zoom_slider.setToolTip("Zoom: tutta la sequenza → 4 fotogrammi")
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
        self.frames.setIconSize(QSize(144, 108))
        self.frames.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.frames.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.position_slider = QSlider(Qt.Horizontal)
        self.position_slider.setRange(0, 100)
        self.position_slider.setValue(0)
        self.position_slider.setToolTip("Posizione nella timeline")
        layout.addWidget(self.position_slider)

        self.frames.currentRowChanged.connect(self._on_current_row_changed)
        self.frames.model().rowsMoved.connect(lambda *args: self.order_changed.emit())
        self.zoom_slider.valueChanged.connect(self._apply_zoom)
        self.position_slider.valueChanged.connect(self._scroll_timeline)
        layout.addWidget(self.frames)

    def selected_indices(self) -> list[int]:
        return sorted(index.row() for index in self.frames.selectedIndexes())

    def set_time(self, duration_seconds: float, current_seconds: float, fps: int, frame_boundaries: list[float] | None = None) -> None:
        visible_width = max(1, self.frames.width())
        self.time_ruler.pixels_per_second = visible_width / max(duration_seconds, 0.001)
        self.time_ruler.frame_boundaries = frame_boundaries or []
        self.time_ruler.set_time(duration_seconds, current_seconds, fps)

    def _apply_zoom(self, zoom_value: int) -> None:
        frame_count = self.frames.count()
        if frame_count == 0:
            return

        available_width = max(200, self.frames.viewport().width())
        full_width = max(32, available_width // max(frame_count, 1))
        four_width = max(full_width, available_width // 4)
        width = round(full_width + (four_width - full_width) * (zoom_value / 100.0))
        self.set_zoom(width)
        self._scroll_timeline(self.position_slider.value())

    def _on_current_row_changed(self, row: int) -> None:
        self.frame_selected.emit(row)
        frame_count = self.frames.count()
        if frame_count <= 1:
            position = 0
        else:
            position = round(row * 100 / (frame_count - 1))
        self.position_slider.blockSignals(True)
        self.position_slider.setValue(position)
        self.position_slider.blockSignals(False)
        self._scroll_timeline(position)

    def _scroll_timeline(self, position: int) -> None:
        scrollbar = self.frames.horizontalScrollBar()
        maximum = scrollbar.maximum()
        scrollbar.setValue(round(maximum * position / 100.0))

    def scroll_to_frame(self, row: int) -> None:
        if not (0 <= row < self.frames.count()):
            return
        self.frames.setCurrentRow(row)
        self.frames.scrollToItem(self.frames.item(row), self.frames.ScrollHint.EnsureVisible)
        frame_count = self.frames.count()
        position = 0 if frame_count <= 1 else round(row * 100 / (frame_count - 1))
        self.position_slider.blockSignals(True)
        self.position_slider.setValue(position)
        self.position_slider.blockSignals(False)
        self._scroll_timeline(position)

    def set_zoom(self, width: int) -> None:
        frame_count = self.frames.count()
        available_width = max(200, self.frames.viewport().width())
        icon_width = max(1, width - 16)
        self.frames.setIconSize(QSize(icon_width, 108))
        for index in range(frame_count):
            item = self.frames.item(index)
            item.setSizeHint(QSize(width, 130))
            source = item.data(Qt.UserRole + 1)
            frame_number = item.data(Qt.UserRole + 2)
            if isinstance(source, QPixmap) and not source.isNull():
                item.setIcon(QIcon(self._frame_icon(source, icon_width, frame_number)))

        total_width = sum(self.frames.item(index).sizeHint().width() for index in range(frame_count))
        scrollbar = self.frames.horizontalScrollBar()
        if total_width > available_width:
            scrollbar.setVisible(False)
            self.position_slider.setEnabled(True)
        else:
            self.position_slider.setEnabled(False)

    def _frame_icon(self, source: QPixmap, width: int, frame_number: int) -> QPixmap:
        image_height = 94
        canvas = QPixmap(width, image_height + 14)
        canvas.fill(QColor("#20242a"))
        painter = QPainter(canvas)
        painter.fillRect(0, 0, width, 14, QColor("#343b45"))
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(4, 11, f"Fotogramma {frame_number:03d}")
        scaled = source.scaled(width, image_height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap((width - scaled.width()) // 2, 14 + (image_height - scaled.height()) // 2, scaled)
        painter.end()
        return canvas

    def set_frames(self, project_root, frame_list, fps: int = 12, speed: float = 1.0, selected_index: int | None = None) -> None:
        self.frames.clear()
        if project_root is None:
            return
        elapsed = 0.0
        for index, frame in enumerate(frame_list, start=1):
            item = QListWidgetItem(f"{elapsed:.2f}s")
            item.setSizeHint(QSize(160, 130))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            relative = frame.correction or frame.original
            preview_path = project_root / relative
            pixmap = QPixmap(str(preview_path))
            if pixmap.isNull():
                pixmap = QPixmap(str(project_root / frame.preview))
            if not pixmap.isNull():
                item.setData(Qt.UserRole + 1, pixmap)
                item.setData(Qt.UserRole + 2, index)
                item.setIcon(QIcon(self._frame_icon(pixmap, 144, index)))
            else:
                item.setBackground(QColor("#4a5563"))
            item.setForeground(QColor("#ffffff"))
            item.setData(Qt.UserRole, frame.id)
            item.setData(Qt.UserRole + 2, index)
            self.frames.addItem(item)
            elapsed += frame.duration / max(1, fps) / max(0.25, speed)
        if frame_list:
            target = selected_index if selected_index is not None and 0 <= selected_index < len(frame_list) else 0
            self.scroll_to_frame(target)
            self._apply_zoom(self.zoom_slider.value())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "zoom_slider"):
            self._apply_zoom(self.zoom_slider.value())
