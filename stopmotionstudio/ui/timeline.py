"""Bottom timeline widget for Phase 1."""

from bisect import bisect_right

from PySide6.QtCore import QItemSelectionModel, QRect, QSize, Qt
from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSlider,
    QDoubleSpinBox,
    QSizePolicy,
    QStyle,
    QStyleOptionViewItem,
    QStyledItemDelegate,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .audio_timeline import AudioTimelineWidget


FRAME_NUMBER_HEIGHT = 14
FRAME_IMAGE_HEIGHT = 94
FRAME_ICON_HEIGHT = FRAME_NUMBER_HEIGHT + FRAME_IMAGE_HEIGHT
FRAME_ITEM_HEIGHT = 130


class TimelineFrameDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index) -> None:
        selected = bool(option.state & QStyle.State_Selected)
        if not selected:
            super().paint(painter, option, index)
            return

        unselected_option = QStyleOptionViewItem(option)
        unselected_option.state &= ~(QStyle.State_Selected | QStyle.State_HasFocus)
        super().paint(painter, unselected_option, index)

        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = painter.pen()
        pen.setColor(option.palette.color(QPalette.Highlight))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(option.rect.adjusted(3, 3, -4, -4), 4, 4)
        painter.restore()


class TimelineRuler(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.duration_seconds = 0.0
        self.current_seconds = 0.0
        self.pixels_per_second = 40.0
        self.frame_boundaries: list[float] = []
        self.content_width = 1
        self.scroll_offset = 0
        self.setMouseTracking(True)

    def set_time(self, duration_seconds: float, current_seconds: float, fps: int) -> None:
        self.duration_seconds = max(0.0, duration_seconds)
        self.current_seconds = max(0.0, min(current_seconds, duration_seconds))
        self.update()

    def set_content_geometry(self, content_width: int, scroll_offset: int) -> None:
        self.content_width = max(1, content_width)
        self.scroll_offset = scroll_offset
        self.pixels_per_second = self.content_width / max(self.duration_seconds, 0.001)
        self.update()

    def frame_index_at(self, x: int) -> int | None:
        if len(self.frame_boundaries) < 2:
            return None
        seconds = (x + self.scroll_offset) / max(self.pixels_per_second, 0.001)
        frame_index = bisect_right(self.frame_boundaries, seconds) - 1
        if 0 <= frame_index < len(self.frame_boundaries) - 1:
            return frame_index
        return None

    def frame_label(self, frame_index: int) -> str:
        return f"{frame_index + 1} · {self.frame_boundaries[frame_index]:.2f}s"

    def frame_tooltip(self, frame_index: int) -> str:
        start = self.frame_boundaries[frame_index]
        end = self.frame_boundaries[frame_index + 1]
        return (
            f"Fotogramma {frame_index + 1} · inizio {start:.3f} s · "
            f"durata {end - start:.3f} s"
        )

    def mouseMoveEvent(self, event) -> None:
        frame_index = self.frame_index_at(round(event.position().x()))
        if frame_index is None:
            QToolTip.hideText()
            return
        QToolTip.showText(
            event.globalPosition().toPoint(),
            self.frame_tooltip(frame_index),
            self,
        )

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#15191f"))
        painter.setPen(QColor("#707985"))

        duration = max(0.001, self.duration_seconds)
        self.pixels_per_second = self.content_width / duration
        interval = 1.0
        if duration > 120:
            interval = 10.0
        elif duration > 30:
            interval = 5.0

        x = 0
        second = 0.0
        while second <= duration:
            x = int(second * self.pixels_per_second) - self.scroll_offset
            if 0 <= x <= self.width():
                painter.drawLine(x, 15, x, 24)
                painter.drawText(x + 3, 12, f"{second:.0f}s")
            second += interval

        painter.setPen(QColor("#343b45"))
        for boundary in self.frame_boundaries:
            boundary_x = int(boundary * self.pixels_per_second) - self.scroll_offset
            if 0 <= boundary_x <= self.width():
                painter.drawLine(boundary_x, 12, boundary_x, 18)

        if len(self.frame_boundaries) > 1:
            painter.setPen(QColor("#aeb8c6"))
            previous_label_right = -1
            for frame_index, start in enumerate(self.frame_boundaries[:-1]):
                boundary_x = int(start * self.pixels_per_second) - self.scroll_offset
                label = self.frame_label(frame_index)
                label_width = painter.fontMetrics().horizontalAdvance(label)
                label_left = boundary_x + 3
                label_right = label_left + label_width
                if (
                    0 <= boundary_x <= self.width()
                    and label_right <= self.width()
                    and label_left > previous_label_right + 3
                    and (
                        frame_index == 0
                        or (start - self.frame_boundaries[frame_index - 1])
                        * self.pixels_per_second
                        >= label_width + 6
                    )
                ):
                    painter.drawText(label_left, 23, label)
                    previous_label_right = label_right

        playhead_x = int(self.current_seconds * self.pixels_per_second) - self.scroll_offset
        if 0 <= playhead_x <= self.width():
            painter.setPen(QColor("#5b8def"))
            painter.setBrush(QColor("#5b8def"))
            painter.drawRect(playhead_x - 1, 0, 3, self.height())
        painter.end()


class TimelineFrameList(QListWidget):
    frames_dropped_on_scene = Signal(object, str)
    center_requested = Signal(int)
    viewport_resized = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pan_start_x: int | None = None
        self._pan_start_scroll = 0
        self.left_mouse_pressed = False
        self.setToolTip(
            "Trascina con il tasto centrale per scorrere; con il tasto sinistro trascini i fotogrammi."
        )

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MiddleButton:
            self._pan_start_x = event.position().toPoint().x()
            self._pan_start_scroll = self.horizontalScrollBar().value()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        if event.button() == Qt.LeftButton:
            self.left_mouse_pressed = True
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._pan_start_x is not None and event.buttons() & Qt.MiddleButton:
            delta = self._pan_start_x - event.position().toPoint().x()
            self.horizontalScrollBar().setValue(self._pan_start_scroll + delta)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MiddleButton and self._pan_start_x is not None:
            self._pan_start_x = None
            self.viewport().unsetCursor()
            center = self.viewport().rect().center()
            item = self.itemAt(center)
            if item is not None:
                self.setCurrentItem(item)
                self.center_requested.emit(self.row(item))
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton:
            self.left_mouse_pressed = False
            row = self.currentRow()
            if row >= 0:
                self.center_requested.emit(row)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.viewport_resized.emit()

    def dropEvent(self, event) -> None:
        if event.source() is self:
            target_item = self.itemAt(event.position().toPoint())
            target_scene_id = target_item.data(Qt.UserRole + 3) if target_item else None
            selected = self.selectedItems()
            source_scene_ids = {item.data(Qt.UserRole + 3) for item in selected}
            if (
                target_scene_id
                and selected
                and any(scene_id != target_scene_id for scene_id in source_scene_ids)
            ):
                self.frames_dropped_on_scene.emit(
                    [item.data(Qt.UserRole) for item in selected],
                    target_scene_id,
                )
                event.acceptProposedAction()
                return
        super().dropEvent(event)


class TimelineWidget(QWidget):
    frame_selected = Signal(int)
    order_changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 6, 14, 6)
        layout.setSpacing(3)

        header = QHBoxLayout()
        title = QLabel("TIMELINE")
        title.setObjectName("panelTitle")
        header.addWidget(title)
        header.addStretch()
        self.first_button = QPushButton("⏮")
        self.first_button.setObjectName("timelineFirstButton")
        self.first_button.setAccessibleName("Vai al primo fotogramma")
        self.first_button.setToolTip("Vai al primo fotogramma")
        self.first_button.setFixedSize(30, 26)
        header.addWidget(self.first_button)
        self.previous_second_button = QPushButton("−1s")
        self.previous_second_button.setObjectName("timelinePreviousSecondButton")
        self.previous_second_button.setAccessibleName("Indietro di un secondo")
        self.previous_second_button.setToolTip("Indietro di un secondo (numero di fotogrammi pari agli FPS)")
        self.previous_second_button.setFixedSize(80, 26)
        header.addWidget(self.previous_second_button)
        self.previous_button = QPushButton("◀")
        self.previous_button.setObjectName("timelinePreviousButton")
        self.previous_button.setAccessibleName("Fotogramma precedente")
        self.previous_button.setToolTip("Vai al fotogramma precedente (Freccia sinistra)")
        self.previous_button.setFixedSize(30, 26)
        header.addWidget(self.previous_button)
        self.play_button = QPushButton("▶")
        self.play_button.setObjectName("timelinePlayButton")
        self.play_button.setAccessibleName("Riproduci anteprima")
        self.play_button.setToolTip("Riproduci l'anteprima (F5)")
        self.play_button.setFixedSize(30, 26)
        header.addWidget(self.play_button)
        self.stop_button = QPushButton("■")
        self.stop_button.setObjectName("timelineStopButton")
        self.stop_button.setAccessibleName("Ferma anteprima")
        self.stop_button.setToolTip("Ferma l'anteprima e torna al primo fotogramma")
        self.stop_button.setFixedSize(30, 26)
        header.addWidget(self.stop_button)
        self.next_button = QPushButton("▶|")
        self.next_button.setObjectName("timelineNextButton")
        self.next_button.setAccessibleName("Fotogramma successivo")
        self.next_button.setToolTip("Vai al fotogramma successivo (Freccia destra)")
        self.next_button.setFixedSize(30, 26)
        header.addWidget(self.next_button)
        self.next_second_button = QPushButton("+1s")
        self.next_second_button.setObjectName("timelineNextSecondButton")
        self.next_second_button.setAccessibleName("Avanti di un secondo")
        self.next_second_button.setToolTip("Avanti di un secondo (numero di fotogrammi pari agli FPS)")
        self.next_second_button.setFixedSize(80, 26)
        header.addWidget(self.next_second_button)
        self.last_button = QPushButton("⏭")
        self.last_button.setObjectName("timelineLastButton")
        self.last_button.setAccessibleName("Vai all'ultimo fotogramma")
        self.last_button.setToolTip("Vai all'ultimo fotogramma")
        self.last_button.setFixedSize(30, 26)
        header.addWidget(self.last_button)
        self.zoom_slider = QSlider(Qt.Horizontal)
        self.zoom_slider.setRange(0, 100)
        self.zoom_slider.setValue(0)
        self.zoom_slider.setFixedWidth(150)
        self.zoom_slider.setToolTip("Zoom: panoramica → 4 fotogrammi")
        header.addWidget(self.zoom_slider)
        layout.addLayout(header)

        self.time_ruler = TimelineRuler()
        self.time_ruler.setFixedHeight(24)
        layout.addWidget(self.time_ruler)

        self.frames = TimelineFrameList()
        self.frames.setItemDelegate(TimelineFrameDelegate(self.frames))
        self.frames.setSelectionMode(QListWidget.ExtendedSelection)
        self.frames.setDragEnabled(True)
        self.frames.setAcceptDrops(True)
        self.frames.setDragDropMode(QListWidget.InternalMove)
        self.frames.setDefaultDropAction(Qt.MoveAction)
        self.frames.setFlow(QListWidget.LeftToRight)
        self.frames.setWrapping(False)
        self.frames.setResizeMode(QListWidget.Fixed)
        self.frames.setFrameShape(QFrame.NoFrame)
        self.frames.setSpacing(0)
        self.frames.setFixedHeight(FRAME_ITEM_HEIGHT)
        self.frames.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.frames.setIconSize(QSize(144, FRAME_ICON_HEIGHT))
        self.frames.setHorizontalScrollMode(QListWidget.ScrollPerPixel)
        self.frames.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.frames.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.frames.horizontalScrollBar().valueChanged.connect(
            self._on_horizontal_scroll_changed
        )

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
        self.audio_separator = QFrame()
        self.audio_separator.setFrameShape(QFrame.HLine)
        self.audio_separator.setFrameShadow(QFrame.Sunken)
        layout.addWidget(self.audio_separator)
        self.audio_timeline = AudioTimelineWidget()
        audio_controls = QHBoxLayout()
        audio_controls.setSpacing(6)
        self.audio_selection_label = QLabel("TRACCE AUDIO — nessuna clip selezionata")
        self.audio_selection_label.setMinimumWidth(140)
        audio_controls.addWidget(self.audio_selection_label, 1)
        self.split_audio_button = QPushButton("Dividi al cursore")
        self.split_audio_button.setToolTip("Divide la clip selezionata nel fotogramma corrente")
        self.split_audio_button.setEnabled(False)
        self.split_audio_button.clicked.connect(self._split_audio_at_playhead)
        audio_controls.addWidget(self.split_audio_button)
        audio_controls.addWidget(QLabel("Fade in"))
        self.audio_fade_in = QDoubleSpinBox()
        self.audio_fade_in.setRange(0.0, 600.0)
        self.audio_fade_in.setDecimals(2)
        self.audio_fade_in.setSingleStep(0.1)
        self.audio_fade_in.setSuffix(" s")
        self.audio_fade_in.setFixedWidth(82)
        self.audio_fade_in.setToolTip("Durata della dissolvenza in entrata della clip selezionata")
        self.audio_fade_in.setEnabled(False)
        audio_controls.addWidget(self.audio_fade_in)
        audio_controls.addWidget(QLabel("Fade out"))
        self.audio_fade_out = QDoubleSpinBox()
        self.audio_fade_out.setRange(0.0, 600.0)
        self.audio_fade_out.setDecimals(2)
        self.audio_fade_out.setSingleStep(0.1)
        self.audio_fade_out.setSuffix(" s")
        self.audio_fade_out.setFixedWidth(82)
        self.audio_fade_out.setToolTip("Durata della dissolvenza in uscita della clip selezionata")
        self.audio_fade_out.setEnabled(False)
        audio_controls.addWidget(self.audio_fade_out)
        audio_controls.addWidget(QLabel("Volume"))
        self.audio_volume = QDoubleSpinBox()
        self.audio_volume.setRange(0.0, 4.0)
        self.audio_volume.setDecimals(2)
        self.audio_volume.setSingleStep(0.1)
        self.audio_volume.setSuffix("×")
        self.audio_volume.setFixedWidth(78)
        self.audio_volume.setToolTip("Volume della traccia audio selezionata")
        self.audio_volume.setEnabled(False)
        audio_controls.addWidget(self.audio_volume)
        self.apply_audio_volume_button = QPushButton("Applica volume")
        self.apply_audio_volume_button.setToolTip("Applica il volume alla traccia audio selezionata")
        self.apply_audio_volume_button.setEnabled(False)
        self.apply_audio_volume_button.clicked.connect(self._apply_audio_volume)
        audio_controls.addWidget(self.apply_audio_volume_button)
        self.apply_audio_fades_button = QPushButton("Applica")
        self.apply_audio_fades_button.setToolTip("Applica le durate di dissolvenza alla clip selezionata")
        self.apply_audio_fades_button.setEnabled(False)
        self.apply_audio_fades_button.clicked.connect(self._apply_audio_fades)
        audio_controls.addWidget(self.apply_audio_fades_button)
        layout.addLayout(audio_controls)
        self.audio_timeline.track_selected.connect(self._sync_audio_controls)
        self.audio_timeline.track_changed.connect(self._sync_audio_fade_values)
        self.audio_tracks_scroll = QScrollArea()
        self.audio_tracks_scroll.setWidgetResizable(True)
        self.audio_tracks_scroll.setFrameShape(QScrollArea.NoFrame)
        self.audio_tracks_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.audio_tracks_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.audio_tracks_scroll.setMinimumHeight(0)
        self.audio_tracks_scroll.setMaximumHeight(142)
        self.audio_tracks_scroll.setWidget(self.audio_timeline)
        layout.addWidget(self.audio_tracks_scroll)
        self._audio_project_root = None
        self._audio_tracks = []
        self._audio_duration_seconds = 0.0
        self._frame_durations: list[float] = []
        self._frame_content_widths: list[int] = []
        self._leading_padding = 0
        self._trailing_padding = 0
        self._sync_audio_controls()
        self.frames.center_requested.connect(self._center_frame)
        self.frames.viewport_resized.connect(
            lambda: self._apply_zoom(self.zoom_slider.value())
            if self.frames.count()
            else None
        )

    def selected_indices(self) -> list[int]:
        return sorted(index.row() for index in self.frames.selectedIndexes())

    def set_time(self, duration_seconds: float, current_seconds: float, fps: int, frame_boundaries: list[float] | None = None) -> None:
        self.time_ruler.frame_boundaries = frame_boundaries or []
        self.time_ruler.set_time(duration_seconds, current_seconds, fps)
        self._audio_duration_seconds = max(0.0, duration_seconds)
        self._refresh_audio_timeline()

    def set_audio_tracks(self, project_root, tracks: list) -> None:
        self._audio_project_root = project_root
        self._audio_tracks = list(tracks)
        self._refresh_audio_timeline()

    def _refresh_audio_timeline(self) -> None:
        if not hasattr(self, "audio_timeline"):
            return
        frame_count = self.frames.count()
        content_width = sum(
            self.frames.item(index).sizeHint().width()
            for index in range(frame_count)
        )
        content_width = max(
            1,
            content_width - self._leading_padding - self._trailing_padding,
        )
        scroll_offset = (
            self.frames.horizontalScrollBar().value() - self._leading_padding
        )
        self.time_ruler.set_content_geometry(content_width, scroll_offset)
        self.audio_timeline.set_tracks(
            self._audio_project_root,
            self._audio_tracks,
            self._audio_duration_seconds,
            content_width,
            scroll_offset,
        )
        self._sync_audio_controls()
        if self._audio_duration_seconds <= 0 and self._audio_tracks:
            self.time_ruler.duration_seconds = self.audio_timeline.duration_seconds
            self.time_ruler.set_content_geometry(content_width, scroll_offset)

    def _sync_audio_controls(self, track_id: str | None = None) -> None:
        track = self.audio_timeline.selected_track()
        selected = track is not None
        self.audio_selection_label.setText(
            f"Audio: {self.audio_timeline.selected_clip_name()}"
            if selected
            else "Audio: nessuna clip selezionata"
        )
        self.audio_fade_in.setEnabled(selected)
        self.audio_fade_out.setEnabled(selected)
        self.apply_audio_fades_button.setEnabled(selected)
        self.audio_volume.setEnabled(selected)
        self.apply_audio_volume_button.setEnabled(selected)
        max_fade = max(0.0, self.audio_timeline.selected_clip_duration() - 0.05)
        self.audio_fade_in.setMaximum(max_fade)
        self.audio_fade_out.setMaximum(max_fade)
        if selected:
            self.audio_fade_in.setValue(max(0.0, float(getattr(track, "fade_in", 0.0))))
            self.audio_fade_out.setValue(max(0.0, float(getattr(track, "fade_out", 0.0))))
            self.audio_volume.setValue(min(4.0, max(0.0, float(getattr(track, "volume", 1.0)))))
        self.split_audio_button.setEnabled(
            self.audio_timeline.can_split_selected_at(self.time_ruler.current_seconds)
        )

    def _split_audio_at_playhead(self) -> None:
        self.audio_timeline.split_selected_at(self.time_ruler.current_seconds)

    def _apply_audio_fades(self) -> None:
        self.audio_timeline.set_selected_fades(
            self.audio_fade_in.value(),
            self.audio_fade_out.value(),
        )

    def _apply_audio_volume(self) -> None:
        track = self.audio_timeline.selected_track()
        if track is None:
            return
        self.audio_timeline.track_changed.emit(
            str(getattr(track, "id")),
            {"volume": self.audio_volume.value()},
        )
        self.audio_timeline.edit_finished.emit()

    def _sync_audio_fade_values(self, track_id: str, changes: dict) -> None:
        selected_track = self.audio_timeline.selected_track()
        if (
            selected_track is None
            or getattr(selected_track, "id", None) != track_id
            or not {"fade_in", "fade_out"}.intersection(changes)
        ):
            return
        fade_in, fade_out = self.audio_timeline.selected_fades()
        self.audio_fade_in.setValue(fade_in)
        self.audio_fade_out.setValue(fade_out)

    def _apply_zoom(self, zoom_value: int) -> None:
        frame_count = self.frames.count()
        if frame_count == 0:
            return

        available_width = max(200, self.frames.viewport().width())
        total_duration = sum(self._frame_durations)
        average_duration = total_duration / frame_count if total_duration > 0 else 1.0
        full_scale = available_width / max(total_duration, 0.001)
        four_frame_scale = max(
            full_scale,
            available_width / max(4.0 * average_duration, 0.001),
        )
        scale = full_scale + (four_frame_scale - full_scale) * (zoom_value / 100.0)
        self.set_zoom(scale)
        current_row = self.frames.currentRow()
        if current_row >= 0:
            self._center_frame(current_row)
        else:
            self._scroll_timeline(self.position_slider.value())

    def _on_current_row_changed(self, row: int) -> None:
        self.frame_selected.emit(row)
        if row >= 0 and not self.frames.left_mouse_pressed:
            self._center_frame(row)

    def _sync_position_slider(self) -> None:
        scrollbar = self.frames.horizontalScrollBar()
        maximum = scrollbar.maximum()
        position = min(100, round(scrollbar.value() * 100 / maximum)) if maximum > 0 else 0
        self.position_slider.blockSignals(True)
        self.position_slider.setValue(position)
        self.position_slider.blockSignals(False)

    def _on_horizontal_scroll_changed(self, _value: int) -> None:
        self._sync_position_slider()
        self._refresh_audio_timeline()

    def _scroll_timeline(self, position: int) -> None:
        scrollbar = self.frames.horizontalScrollBar()
        maximum = scrollbar.maximum()
        scrollbar.setValue(round(maximum * position / 100.0))
        self._on_horizontal_scroll_changed(scrollbar.value())
        item = self.frames.itemAt(self.frames.viewport().rect().center())
        if item is not None:
            self.frames.setCurrentItem(item, QItemSelectionModel.ClearAndSelect)
            self._center_frame(item.row())

    def _center_frame(self, row: int, preserve_selection: bool = True) -> None:
        if not (0 <= row < self.frames.count()):
            return
        if preserve_selection:
            self.frames.setCurrentRow(row, QItemSelectionModel.NoUpdate)
        frame_center_x = self._frame_center_x(row)
        offset = round(frame_center_x - self.frames.viewport().rect().center().x())
        scrollbar = self.frames.horizontalScrollBar()
        scrollbar.setValue(scrollbar.value() + offset)
        self._on_horizontal_scroll_changed(self.frames.horizontalScrollBar().value())

    def _frame_center_x(self, row: int) -> float:
        item = self.frames.item(row)
        frame_width = self._frame_content_widths[row] if row < len(self._frame_content_widths) else item.sizeHint().width()
        rect = self.frames.visualItemRect(item)
        if row == 0:
            return rect.left() + self._leading_padding + frame_width / 2
        elif row == self.frames.count() - 1:
            return rect.left() + frame_width / 2
        return rect.center().x()

    def scroll_to_frame(self, row: int, preserve_selection: bool = False) -> None:
        if not (0 <= row < self.frames.count()):
            return
        if preserve_selection:
            self.frames.setCurrentRow(row, QItemSelectionModel.NoUpdate)
        else:
            self.frames.setCurrentRow(row, QItemSelectionModel.ClearAndSelect)
        self._center_frame(row, preserve_selection=True)

    def select_indices(self, indices: list[int]) -> None:
        valid_indices = sorted({
            index for index in indices
            if 0 <= index < self.frames.count()
        })
        self.frames.clearSelection()
        if not valid_indices:
            return
        for index in valid_indices:
            self.frames.item(index).setSelected(True)
        self.scroll_to_frame(valid_indices[0], preserve_selection=True)

    def set_zoom(self, width: float) -> None:
        scale = max(0.001, float(width))
        durations = self._frame_durations
        has_timing_data = len(durations) == self.frames.count()
        if not has_timing_data:
            durations = [1.0] * self.frames.count()
        frame_widths: list[int] = []
        elapsed = 0.0
        for duration in durations:
            next_elapsed = elapsed + duration
            frame_widths.append(max(1, round(next_elapsed * scale) - round(elapsed * scale)))
            elapsed = next_elapsed
        available_width = max(1, self.frames.viewport().width())
        self._frame_content_widths = frame_widths
        self._leading_padding = (
            max(0, (available_width - frame_widths[0]) // 2)
            if frame_widths and has_timing_data
            else 0
        )
        self._trailing_padding = (
            max(0, (available_width - frame_widths[-1]) // 2)
            if frame_widths and has_timing_data
            else 0
        )
        for index, frame_width in enumerate(frame_widths):
            item = self.frames.item(index)
            item_width = frame_width
            image_alignment = "center"
            if index == 0:
                item_width += self._leading_padding
                image_alignment = "right"
            if index == len(frame_widths) - 1:
                item_width += self._trailing_padding
                if index != 0:
                    image_alignment = "left"
            icon_width = max(1, item_width - 16)
            item.setSizeHint(QSize(item_width, FRAME_ITEM_HEIGHT))
            source = item.data(Qt.UserRole + 1)
            frame_number = item.data(Qt.UserRole + 2)
            if isinstance(source, QPixmap) and not source.isNull():
                item.setIcon(
                    QIcon(
                        self._frame_icon(
                            source,
                            icon_width,
                            frame_number,
                            item.data(Qt.UserRole + 4),
                            frame_width,
                            image_alignment,
                        )
                    )
                )

        frame_count = self.frames.count()
        max_icon_width = max(
            (self.frames.item(index).sizeHint().width() - 16 for index in range(frame_count)),
            default=1,
        )
        self.frames.setIconSize(QSize(max(1, max_icon_width), FRAME_ICON_HEIGHT))
        available_width = max(200, self.frames.viewport().width())
        total_width = sum(self.frames.item(index).sizeHint().width() for index in range(frame_count))
        scrollbar = self.frames.horizontalScrollBar()
        if total_width > available_width:
            scrollbar.setVisible(False)
            self.position_slider.setEnabled(True)
        else:
            self.position_slider.setEnabled(False)
        self._refresh_audio_timeline()

    def _frame_icon(
        self,
        source: QPixmap,
        width: int,
        frame_number: int,
        connection_label: str | None = None,
        frame_width: int | None = None,
        image_alignment: str = "center",
    ) -> QPixmap:
        image_height = FRAME_IMAGE_HEIGHT
        canvas = QPixmap(width, FRAME_ICON_HEIGHT)
        canvas.fill(QColor("#20242a"))
        painter = QPainter(canvas)
        painter.fillRect(0, 0, width, FRAME_NUMBER_HEIGHT, QColor("#343b45"))
        painter.setPen(QColor("#ffffff"))
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(4, FRAME_NUMBER_HEIGHT - 3, f"Fotogramma {frame_number:03d}")
        image_width = max(1, min(width, (frame_width or width) - 16))
        scaled = source.scaled(image_width, image_height, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        if image_alignment == "right":
            image_x = width - scaled.width()
        elif image_alignment == "left":
            image_x = 0
        else:
            image_x = (width - scaled.width()) // 2
        painter.drawPixmap(
            image_x,
            FRAME_NUMBER_HEIGHT + (image_height - scaled.height()) // 2,
            scaled,
        )
        if connection_label is not None and width >= 40:
            marker_color = QColor("#bf72ff" if connection_label != "TAGLIO" else "#50d6c6")
            painter.fillRect(width - 4, FRAME_NUMBER_HEIGHT, 4, image_height, marker_color)
            font = painter.font()
            font.setBold(True)
            font.setPointSize(7)
            painter.setFont(font)
            badge_width = min(width - 8, max(28, painter.fontMetrics().horizontalAdvance(connection_label) + 10))
            badge = QRect(width - badge_width - 7, FRAME_ICON_HEIGHT - 20, badge_width, 16)
            painter.fillRect(badge, QColor("#24202a"))
            painter.setPen(marker_color)
            painter.drawText(badge, Qt.AlignCenter, connection_label)
        painter.end()
        return canvas

    def set_frames(
        self,
        project_root,
        frame_list,
        fps: int = 12,
        speed: float = 1.0,
        selected_index: int | None = None,
        scenes: list | None = None,
    ) -> None:
        self.frames.clear()
        self._frame_content_widths = []
        self._leading_padding = 0
        self._trailing_padding = 0
        self._frame_durations = [
            max(0.01, float(frame.duration)) / max(1, fps)
            for frame in frame_list
        ]
        if project_root is None:
            return
        scene_by_id = {scene.id: scene for scene in scenes or []}
        transition_labels = {
            "crossfade": "DISS",
            "fade_black": "NERO",
            "wipe": "TEND",
        }
        transition_names = {
            "crossfade": "Dissolvenza incrociata",
            "fade_black": "Dissolvenza al nero",
            "wipe": "Tendina da sinistra",
        }
        scene_indices: dict[str, list[int]] = {}
        for frame_index, frame in enumerate(frame_list):
            if frame.scene_id in scene_by_id:
                scene_indices.setdefault(frame.scene_id, []).append(frame_index)
        elapsed = 0.0
        for frame_index, frame in enumerate(frame_list):
            index = frame_index + 1
            scene = scene_by_id.get(frame.scene_id)
            scene_label = scene.name if scene is not None else ""
            item = QListWidgetItem(f"{elapsed:.2f}s" + (f"  ·  {scene_label}" if scene_label else ""))
            item.setSizeHint(QSize(160, FRAME_ITEM_HEIGHT))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            connection_label = None
            if scene is not None:
                item.setToolTip(f"{scene.name}\nTasto destro per configurare la transizione")
                indices = scene_indices[scene.id]
                next_index = indices[-1] + 1
                if (
                    frame_index == indices[-1]
                    and next_index < len(frame_list)
                    and frame_list[next_index].scene_id in scene_by_id
                    and frame_list[next_index].scene_id != scene.id
                ):
                    next_scene = scene_by_id[frame_list[next_index].scene_id]
                    if scene.transition_type == "none":
                        connection_label = "TAGLIO"
                        connection_text = "Taglio diretto"
                    else:
                        connection_label = transition_labels.get(scene.transition_type, "TRANS")
                        connection_text = transition_names.get(scene.transition_type, scene.transition_type)
                    item.setToolTip(
                        f"{scene.name}\n→ {next_scene.name}\n{connection_text}"
                    )
            elif frame.scene_id is None:
                item.setBackground(QColor("#4a5563"))
                item.setToolTip("Fotogramma senza scena")
            else:
                item.setBackground(QColor("#7a3d3d"))
                item.setToolTip("Il fotogramma fa riferimento a una scena inesistente")
            item.setData(Qt.UserRole + 3, frame.scene_id)
            item.setData(Qt.UserRole + 4, connection_label)
            relative = frame.correction or frame.original
            preview_path = project_root / relative
            pixmap = QPixmap(str(preview_path))
            if pixmap.isNull():
                pixmap = QPixmap(str(project_root / frame.preview))
            if not pixmap.isNull():
                item.setData(Qt.UserRole + 1, pixmap)
                item.setData(Qt.UserRole + 2, index)
                item.setIcon(QIcon(self._frame_icon(pixmap, 144, index, connection_label)))
            if scene is not None:
                scene_color = QColor(scene.color)
                if scene_color.isValid():
                    item.setBackground(scene_color.darker(175))
            item.setForeground(QColor("#ffffff"))
            item.setData(Qt.UserRole, frame.id)
            item.setData(Qt.UserRole + 2, index)
            self.frames.addItem(item)
            elapsed += max(0.01, float(frame.duration)) / max(1, fps)
        if frame_list:
            target = selected_index if selected_index is not None and 0 <= selected_index < len(frame_list) else 0
            self.scroll_to_frame(target)
            self._apply_zoom(self.zoom_slider.value())

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "zoom_slider"):
            self._apply_zoom(self.zoom_slider.value())
            self._refresh_audio_timeline()
