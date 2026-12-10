"""Standalone audio timeline widget for project audio tracks."""

from __future__ import annotations

from dataclasses import dataclass
import io
import math
from pathlib import Path
import shutil
import subprocess

import numpy as np
import soundfile as sf
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QContextMenuEvent, QMouseEvent, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QMenu, QSizePolicy, QWidget

from ..core.audio import ffprobe_duration


LANE_HEIGHT = 42
LANE_GAP = 3
TOP_PADDING = 4
BOTTOM_PADDING = 4
MIN_CLIP_DURATION = 0.05
EDGE_HIT_WIDTH = 7
MAX_WAVEFORM_BINS = 512
MAX_FRAMES_PER_BIN = 128


@dataclass
class _ClipInfo:
    track: object
    track_id: str
    name: str
    source_duration: float
    waveform: list[float] | None
    fallback_label: str | None
    offset_seconds: float
    trim_start: float
    trim_end: float
    fade_in: float
    fade_out: float


class AudioTimelineWidget(QWidget):
    """Draw and edit audio clips without mutating the supplied project tracks.

    ``content_width`` describes the full, logical timeline width. The widget
    itself can remain viewport-width; ``scroll_offset`` translates that content
    into the visible viewport.
    """

    track_changed = Signal(str, dict)
    edit_finished = Signal()
    track_selected = Signal(str)
    remove_requested = Signal(str)
    split_requested = Signal(str, float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setToolTip(
            "Trascina una clip per spostarla; trascina i bordi per rifilarla; "
            "trascina le maniglie superiori per regolare le dissolvenze; "
            "tasto destro per dividerla o rimuoverla."
        )
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setMinimumWidth(0)

        self.project_root: Path | None = None
        self.duration_seconds = 0.0
        self.content_width = 1
        self.scroll_offset = 0
        self._clips: list[_ClipInfo] = []
        self._clips_by_id: dict[str, _ClipInfo] = {}
        self._waveform_cache: dict[
            tuple[str, int, int],
            tuple[float, list[float] | None, str | None],
        ] = {}
        self._selected_track_id: str | None = None
        self._drag_track_id: str | None = None
        self._drag_mode: str | None = None
        self._drag_start_x = 0.0
        self._drag_initial: tuple[float, float, float, float, float] | None = None
        self._drag_changed = False
        self._context_menu: QMenu | None = None

    def set_tracks(
        self,
        project_root: Path | None,
        tracks: list,
        duration_seconds: float,
        content_width: int,
        scroll_offset: int = 0,
    ) -> None:
        """Replace displayed tracks and their timeline scale/scroll position."""
        self.project_root = Path(project_root) if project_root is not None else None
        self.duration_seconds = max(0.0, float(duration_seconds))
        self.content_width = max(1, int(content_width))
        self.scroll_offset = max(0, int(scroll_offset))
        self._clips = [self._load_clip(track) for track in tracks]
        self._clips_by_id = {clip.track_id: clip for clip in self._clips}
        if self.duration_seconds <= 0 and self._clips:
            self.duration_seconds = max(
                1.0,
                max(
                    clip.offset_seconds
                    + max(0.0, clip.source_duration - clip.trim_start - clip.trim_end)
                    for clip in self._clips
                ),
            )

        if self._selected_track_id not in self._clips_by_id:
            self._selected_track_id = None

        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:
        lane_count = max(1, len(self._clips))
        return QSize(640, TOP_PADDING + lane_count * LANE_HEIGHT + BOTTOM_PADDING)

    def minimumSizeHint(self) -> QSize:
        return QSize(0, TOP_PADDING + LANE_HEIGHT + BOTTOM_PADDING)

    def clip_rect(self, track_id: str) -> QRectF | None:
        """Return the visible-coordinate rectangle for a track's clip."""
        clip = self._clips_by_id.get(track_id)
        if clip is None:
            return None
        lane_index = self._clips.index(clip)
        return self._clip_rect(clip, lane_index)

    def _load_clip(self, track: object) -> _ClipInfo:
        track_id = str(getattr(track, "id"))
        name = str(getattr(track, "name", "") or Path(str(getattr(track, "file", ""))).name or track_id)
        offset = max(0.0, float(getattr(track, "offset_seconds", 0.0)))
        trim_start = max(0.0, float(getattr(track, "trim_start", 0.0)))
        trim_end = max(0.0, float(getattr(track, "trim_end", 0.0)))
        fallback_duration = getattr(track, "duration_seconds", None)
        if fallback_duration is None:
            fallback_duration = getattr(track, "duration", None)
        if fallback_duration is None:
            fallback_duration = max(0.25, self.duration_seconds - offset)
        source_duration = max(0.0, float(fallback_duration))

        relative_path = Path(str(getattr(track, "file")))
        path = relative_path if relative_path.is_absolute() or self.project_root is None else self.project_root / relative_path
        try:
            stat = path.stat()
            cache_key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
            cached = self._waveform_cache.get(cache_key)
            if cached is not None:
                source_duration, waveform, fallback_label = cached
            else:
                source_duration, waveform, fallback_label = self._read_waveform(path)
                self._waveform_cache[cache_key] = (
                    source_duration,
                    waveform,
                    fallback_label,
                )
        except OSError:
            source_duration = max(0.0, float(fallback_duration))
            waveform = None
            fallback_label = "Forma d'onda non disponibile"

        if source_duration <= 0:
            source_duration = max(0.25, self.duration_seconds - offset)
        return _ClipInfo(
            track=track,
            track_id=track_id,
            name=name,
            source_duration=source_duration,
            waveform=waveform,
            fallback_label=fallback_label,
            offset_seconds=offset,
            trim_start=trim_start,
            trim_end=trim_end,
            fade_in=max(0.0, float(getattr(track, "fade_in", 0.0))),
            fade_out=max(0.0, float(getattr(track, "fade_out", 0.0))),
        )

    def _read_waveform(self, path: Path) -> tuple[float, list[float] | None, str | None]:
        try:
            with sf.SoundFile(str(path)) as audio_file:
                frames = int(audio_file.frames)
                sample_rate = int(audio_file.samplerate)
                if frames <= 0 or sample_rate <= 0:
                    raise ValueError("Audio source has no readable samples")

                source_duration = frames / sample_rate
                bin_count = min(MAX_WAVEFORM_BINS, max(1, math.ceil(frames / MAX_FRAMES_PER_BIN)))
                waveform: list[float] = []
                for bin_index in range(bin_count):
                    start = min(frames - 1, int(bin_index * frames / bin_count))
                    next_start = min(frames, int((bin_index + 1) * frames / bin_count))
                    read_frames = min(MAX_FRAMES_PER_BIN, max(1, next_start - start))
                    audio_file.seek(start)
                    samples = audio_file.read(read_frames, dtype="float32", always_2d=True)
                    waveform.append(float(np.max(np.abs(samples))) if samples.size else 0.0)
            return source_duration, waveform, None
        except (OSError, RuntimeError, ValueError):
            try:
                duration = ffprobe_duration(path)
            except (OSError, RuntimeError, subprocess.TimeoutExpired):
                duration = 0.0
            waveform = self._read_waveform_with_ffmpeg(path)
            if waveform is not None:
                return duration, waveform, None
            return duration, None, "Forma d'onda non disponibile"

    def _read_waveform_with_ffmpeg(self, path: Path) -> list[float] | None:
        executable = shutil.which("ffmpeg")
        if executable is None:
            return None
        try:
            result = subprocess.run(
                [
                    executable,
                    "-nostdin",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    str(path),
                    "-filter_complex",
                    f"aformat=channel_layouts=mono,showwavespic=s={MAX_WAVEFORM_BINS}x64:colors=white",
                    "-frames:v",
                    "1",
                    "-f",
                    "image2pipe",
                    "-vcodec",
                    "png",
                    "pipe:1",
                ],
                capture_output=True,
                timeout=30,
                check=False,
            )
            if result.returncode != 0 or not result.stdout:
                return None
            with Image.open(io.BytesIO(result.stdout)) as opened:
                pixels = np.asarray(opened.convert("L"), dtype=np.uint8)
            active = pixels > 16
            center = pixels.shape[0] / 2
            distances = np.abs(np.arange(pixels.shape[0], dtype=np.float32) - center)
            peaks = np.max(np.where(active, distances[:, None], 0.0), axis=0)
            return (peaks / max(1.0, center)).astype(np.float32).tolist()
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
            return None

    def _pixels_per_second(self) -> float:
        return self.content_width / max(self.duration_seconds, 0.001)

    def _clip_rect(self, clip: _ClipInfo, lane_index: int) -> QRectF:
        scale = self._pixels_per_second()
        visible_duration = max(0.0, clip.source_duration - clip.trim_start - clip.trim_end)
        x = clip.offset_seconds * scale - self.scroll_offset
        width = max(1.0, visible_duration * scale)
        y = TOP_PADDING + lane_index * LANE_HEIGHT
        return QRectF(x, y, width, LANE_HEIGHT - LANE_GAP)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.fillRect(self.rect(), QColor("#171b21"))

        if not self._clips:
            painter.setPen(QColor("#aeb8c6"))
            painter.drawText(
                self.rect().adjusted(8, 0, -8, 0),
                Qt.AlignVCenter | Qt.AlignLeft,
                "TRACCE AUDIO — importa audio per aggiungere una traccia",
            )

        for lane_index, clip in enumerate(self._clips):
            lane_y = TOP_PADDING + lane_index * LANE_HEIGHT
            painter.fillRect(QRectF(0, lane_y, self.width(), LANE_HEIGHT - LANE_GAP), QColor("#20252d"))
            painter.setPen(QPen(QColor("#303741"), 1))
            painter.drawLine(0, lane_y + LANE_HEIGHT - LANE_GAP, self.width(), lane_y + LANE_HEIGHT - LANE_GAP)

            rect = self._clip_rect(clip, lane_index)
            fill = QColor("#385a78") if clip.track_id == self._selected_track_id else QColor("#304a61")
            painter.setPen(QPen(QColor("#8db8da") if clip.track_id == self._selected_track_id else QColor("#58758f"), 1))
            painter.setBrush(fill)
            painter.drawRoundedRect(rect, 4, 4)

            painter.save()
            painter.setClipRect(rect.adjusted(1, 1, -1, -1))
            text_rect = rect.adjusted(6, 2, -30, -2)
            painter.setPen(QColor("#f1f5f8"))
            painter.drawText(
                QRectF(text_rect.left(), text_rect.top(), max(0.0, text_rect.width()), 15),
                Qt.AlignLeft | Qt.AlignVCenter,
                clip.name,
            )
            waveform_rect = QRectF(text_rect.left(), text_rect.top() + 16, text_rect.width(), max(0.0, text_rect.height() - 16))
            if clip.waveform is None:
                painter.setPen(QColor("#c5ced6"))
                painter.drawText(waveform_rect, Qt.AlignLeft | Qt.AlignVCenter, clip.fallback_label or "Waveform unavailable")
            else:
                self._paint_waveform(painter, waveform_rect, clip)
            self._paint_fade_regions(painter, rect, clip)
            self._paint_edit_handles(painter, rect, clip.track_id == self._selected_track_id)
            painter.restore()

        painter.end()

    def _paint_fade_regions(self, painter: QPainter, rect: QRectF, clip: _ClipInfo) -> None:
        scale = self._pixels_per_second()
        clip_width = max(0.0, rect.width())
        fade_in_width = min(clip_width, clip.fade_in * scale)
        fade_out_width = min(clip_width, clip.fade_out * scale)
        top = rect.top() + 1
        bottom = rect.bottom() - 1
        middle = rect.center().y()

        painter.setPen(QPen(QColor("#9de2c4"), 1))
        painter.setBrush(QColor(80, 190, 130, 75))
        if fade_in_width > 0:
            painter.drawPolygon(
                QPolygonF([
                    QPointF(rect.left(), middle),
                    QPointF(rect.left() + fade_in_width, top),
                    QPointF(rect.left() + fade_in_width, bottom),
                ])
            )
        if fade_out_width > 0:
            painter.drawPolygon(
                QPolygonF([
                    QPointF(rect.right() - fade_out_width, top),
                    QPointF(rect.right(), middle),
                    QPointF(rect.right() - fade_out_width, bottom),
                ])
            )

        for boundary_x, enabled in (
            (rect.left() + fade_in_width, clip.fade_in > 0),
            (rect.right() - fade_out_width, clip.fade_out > 0),
        ):
            if enabled:
                painter.drawLine(QPointF(boundary_x, top), QPointF(boundary_x, bottom))
            if clip.track_id == self._selected_track_id:
                painter.setPen(QPen(QColor("#b8f3d4"), 1))
                painter.setBrush(QColor("#b8f3d4"))
                painter.drawEllipse(QPointF(boundary_x, top + 2), 3.5, 3.5)

    def _trim_handle_rect(self, rect: QRectF, at_start: bool) -> QRectF:
        width = min(8.0, max(3.0, rect.width() / 4))
        x = rect.left() + 1 if at_start else rect.right() - width - 1
        return QRectF(x, rect.center().y() - 8, width, 16)

    def _move_handle_rect(self, rect: QRectF) -> QRectF:
        width = min(24.0, max(0.0, rect.width() - 20))
        return QRectF(rect.center().x() - width / 2, rect.top() + 2, width, 14)

    def _paint_edit_handles(self, painter: QPainter, rect: QRectF, selected: bool) -> None:
        handle_color = QColor("#d7e8f5") if selected else QColor("#8ba2b5")
        painter.setPen(QPen(handle_color, 1))
        painter.setBrush(QColor("#223344") if selected else QColor("#26323d"))
        for at_start in (True, False):
            handle_rect = self._trim_handle_rect(rect, at_start)
            painter.drawRoundedRect(handle_rect, 2, 2)
            x = handle_rect.center().x()
            painter.drawLine(QPointF(x, handle_rect.top() + 3), QPointF(x, handle_rect.bottom() - 3))

        move_rect = self._move_handle_rect(rect)
        if move_rect.width() < 12:
            return
        painter.setBrush(QColor("#223344") if selected else QColor("#26323d"))
        painter.drawRoundedRect(move_rect, 4, 4)
        center_y = move_rect.center().y()
        painter.drawLine(
            QPointF(move_rect.left() + 5, center_y),
            QPointF(move_rect.right() - 5, center_y),
        )
        painter.drawLine(
            QPointF(move_rect.left() + 5, center_y),
            QPointF(move_rect.left() + 8, center_y - 3),
        )
        painter.drawLine(
            QPointF(move_rect.left() + 5, center_y),
            QPointF(move_rect.left() + 8, center_y + 3),
        )
        painter.drawLine(
            QPointF(move_rect.right() - 5, center_y),
            QPointF(move_rect.right() - 8, center_y - 3),
        )
        painter.drawLine(
            QPointF(move_rect.right() - 5, center_y),
            QPointF(move_rect.right() - 8, center_y + 3),
        )

    def selected_track(self):
        clip = self._clips_by_id.get(self._selected_track_id or "")
        return clip.track if clip is not None else None

    def selected_clip_duration(self) -> float:
        clip = self._clips_by_id.get(self._selected_track_id or "")
        if clip is None:
            return 0.0
        return max(0.0, clip.source_duration - clip.trim_start - clip.trim_end)

    def selected_clip_name(self) -> str:
        clip = self._clips_by_id.get(self._selected_track_id or "")
        return clip.name if clip is not None else ""

    def selected_fades(self) -> tuple[float, float]:
        clip = self._clips_by_id.get(self._selected_track_id or "")
        if clip is None:
            return 0.0, 0.0
        return clip.fade_in, clip.fade_out

    def can_split_selected_at(self, split_time_seconds: float) -> bool:
        clip = self._clips_by_id.get(self._selected_track_id or "")
        if clip is None:
            return False
        clip_end = clip.offset_seconds + clip.source_duration - clip.trim_start - clip.trim_end
        return clip.offset_seconds < split_time_seconds < clip_end

    def select_track(self, track_id: str | None) -> None:
        if track_id not in self._clips_by_id:
            track_id = None
        self._selected_track_id = track_id
        self.update()

    def split_selected_at(self, split_time_seconds: float) -> None:
        if self.can_split_selected_at(split_time_seconds):
            clip = self._clips_by_id[self._selected_track_id or ""]
            self.split_requested.emit(clip.track_id, split_time_seconds)

    def set_selected_fades(self, fade_in: float, fade_out: float) -> None:
        clip = self._clips_by_id.get(self._selected_track_id or "")
        if clip is None:
            return
        max_fade = max(
            0.0,
            clip.source_duration - clip.trim_start - clip.trim_end - MIN_CLIP_DURATION,
        )
        clip.fade_in = min(max_fade, max(0.0, float(fade_in)))
        clip.fade_out = min(max_fade, max(0.0, float(fade_out)))
        self.track_changed.emit(
            clip.track_id,
            {"fade_in": clip.fade_in, "fade_out": clip.fade_out},
        )
        self.update()
        self.edit_finished.emit()

    def _paint_waveform(self, painter: QPainter, rect: QRectF, clip: _ClipInfo) -> None:
        peaks = clip.waveform or []
        if not peaks or rect.width() <= 0 or rect.height() <= 0:
            return

        start_fraction = min(1.0, clip.trim_start / max(clip.source_duration, 0.001))
        end_fraction = max(0.0, 1.0 - clip.trim_end / max(clip.source_duration, 0.001))
        first = min(len(peaks) - 1, int(start_fraction * len(peaks)))
        last = min(len(peaks), max(first + 1, math.ceil(end_fraction * len(peaks))))
        visible_peaks = peaks[first:last]
        peak_max = max(visible_peaks, default=0.0)
        if peak_max <= 0:
            peak_max = 1.0

        center_y = rect.center().y()
        amplitude = max(1.0, rect.height() * 0.45)
        painter.setPen(QPen(QColor("#9ac8e8"), max(1.0, min(2.0, rect.width() / max(1, len(visible_peaks)) * 0.65))))
        for index, peak in enumerate(visible_peaks):
            x = rect.left() + (index + 0.5) * rect.width() / len(visible_peaks)
            height = min(1.0, peak / peak_max) * amplitude
            painter.drawLine(QPointF(x, center_y - height), QPointF(x, center_y + height))

    def _clip_at(self, point: QPointF) -> tuple[_ClipInfo, int, QRectF] | None:
        for lane_index, clip in enumerate(self._clips):
            rect = self._clip_rect(clip, lane_index)
            if rect.contains(point):
                return clip, lane_index, rect
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            super().mousePressEvent(event)
            return

        hit = self._clip_at(event.position())
        if hit is None:
            self._selected_track_id = None
            self.track_selected.emit("")
            self.update()
            return

        clip, _, rect = hit
        self._selected_track_id = clip.track_id
        self.track_selected.emit(clip.track_id)
        self._drag_track_id = clip.track_id
        self._drag_start_x = event.position().x()
        self._drag_initial = (
            clip.offset_seconds,
            clip.trim_start,
            clip.trim_end,
            clip.fade_in,
            clip.fade_out,
        )

        edge_width = min(float(EDGE_HIT_WIDTH), rect.width() / 3)
        fade_in_handle_x = rect.left() + clip.fade_in * self._pixels_per_second()
        fade_out_handle_x = rect.right() - clip.fade_out * self._pixels_per_second()
        if clip.fade_in > 0 and abs(event.position().x() - fade_in_handle_x) <= EDGE_HIT_WIDTH:
            self._drag_mode = "fade_in"
        elif clip.fade_out > 0 and abs(event.position().x() - fade_out_handle_x) <= EDGE_HIT_WIDTH:
            self._drag_mode = "fade_out"
        elif event.position().y() <= rect.top() + 12 and event.position().x() <= rect.left() + edge_width:
            self._drag_mode = "fade_in"
        elif event.position().y() <= rect.top() + 12 and event.position().x() >= rect.right() - edge_width:
            self._drag_mode = "fade_out"
        elif self._move_handle_rect(rect).contains(event.position()):
            self._drag_mode = "move"
        elif self._trim_handle_rect(rect, True).contains(event.position()):
            self._drag_mode = "trim_start"
        elif self._trim_handle_rect(rect, False).contains(event.position()):
            self._drag_mode = "trim_end"
        elif event.position().x() <= rect.left() + edge_width:
            self._drag_mode = "trim_start"
        elif event.position().x() >= rect.right() - edge_width:
            self._drag_mode = "trim_end"
        else:
            self._drag_mode = "move"
        self.setCursor(Qt.ClosedHandCursor if self._drag_mode == "move" else Qt.SizeHorCursor)
        self._drag_changed = False
        self.update()
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_track_id is None or self._drag_mode is None or self._drag_initial is None:
            hit = self._clip_at(event.position())
            if hit is None:
                self.unsetCursor()
            else:
                clip, _, rect = hit
                position = event.position()
                if self._move_handle_rect(rect).contains(position):
                    self.setCursor(Qt.OpenHandCursor)
                elif (
                    self._trim_handle_rect(rect, True).contains(position)
                    or self._trim_handle_rect(rect, False).contains(position)
                ):
                    self.setCursor(Qt.SizeHorCursor)
                elif position.x() <= rect.left() + EDGE_HIT_WIDTH or position.x() >= rect.right() - EDGE_HIT_WIDTH:
                    self.setCursor(Qt.SizeHorCursor)
                else:
                    self.setCursor(Qt.OpenHandCursor)
            super().mouseMoveEvent(event)
            return

        clip = self._clips_by_id.get(self._drag_track_id)
        if clip is None:
            return
        (
            initial_offset,
            initial_trim_start,
            initial_trim_end,
            initial_fade_in,
            initial_fade_out,
        ) = self._drag_initial
        delta = (event.position().x() - self._drag_start_x) / self._pixels_per_second()
        changes: dict[str, float] = {}

        if self._drag_mode == "move":
            new_offset = max(0.0, initial_offset + delta)
            if not math.isclose(new_offset, clip.offset_seconds, abs_tol=1e-9):
                clip.offset_seconds = new_offset
                changes["offset_seconds"] = new_offset
        elif self._drag_mode == "fade_in":
            new_fade_in = max(
                0.0,
                min(
                    clip.source_duration - clip.trim_start - clip.trim_end - MIN_CLIP_DURATION,
                    initial_fade_in + delta,
                ),
            )
            if not math.isclose(new_fade_in, clip.fade_in, abs_tol=1e-9):
                clip.fade_in = new_fade_in
                changes["fade_in"] = new_fade_in
        elif self._drag_mode == "fade_out":
            new_fade_out = max(
                0.0,
                min(
                    clip.source_duration - clip.trim_start - clip.trim_end - MIN_CLIP_DURATION,
                    initial_fade_out - delta,
                ),
            )
            if not math.isclose(new_fade_out, clip.fade_out, abs_tol=1e-9):
                clip.fade_out = new_fade_out
                changes["fade_out"] = new_fade_out
        elif self._drag_mode == "trim_start":
            max_trim_start = max(0.0, clip.source_duration - initial_trim_end - MIN_CLIP_DURATION)
            new_trim_start = min(max_trim_start, max(0.0, initial_trim_start + delta))
            new_offset = max(0.0, initial_offset + new_trim_start - initial_trim_start)
            if not math.isclose(new_trim_start, clip.trim_start, abs_tol=1e-9):
                clip.trim_start = new_trim_start
                clip.offset_seconds = new_offset
                changes["trim_start"] = new_trim_start
                changes["offset_seconds"] = new_offset
        else:
            max_trim_end = max(0.0, clip.source_duration - initial_trim_start - MIN_CLIP_DURATION)
            new_trim_end = min(max_trim_end, max(0.0, initial_trim_end - delta))
            if not math.isclose(new_trim_end, clip.trim_end, abs_tol=1e-9):
                clip.trim_end = new_trim_end
                changes["trim_end"] = new_trim_end

        if changes:
            max_fade = max(
                0.0,
                clip.source_duration - clip.trim_start - clip.trim_end - MIN_CLIP_DURATION,
            )
            for name in ("fade_in", "fade_out"):
                fade_value = min(max_fade, getattr(clip, name))
                if not math.isclose(fade_value, getattr(clip, name), abs_tol=1e-9):
                    setattr(clip, name, fade_value)
                    changes[name] = fade_value
            self._drag_changed = True
            self.track_changed.emit(clip.track_id, changes)
            self.update()
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._drag_track_id is not None:
            changed = self._drag_changed
            self._drag_track_id = None
            self._drag_mode = None
            self._drag_initial = None
            self._drag_changed = False
            if changed:
                self.edit_finished.emit()
            self.unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:
        hit = self._clip_at(event.pos())
        if hit is None:
            super().contextMenuEvent(event)
            return

        clip, _, rect = hit
        self._selected_track_id = clip.track_id
        self.track_selected.emit(clip.track_id)
        split_time = (event.pos().x() + self.scroll_offset) / self.content_width * self.duration_seconds
        clip_start = clip.offset_seconds
        clip_end = clip_start + max(0.0, clip.source_duration - clip.trim_start - clip.trim_end)
        can_split = (
            rect.left() + 1e-6 < event.pos().x() < rect.right() - 1e-6
            and clip_start + 1e-6 < split_time < clip_end - 1e-6
        )

        menu = QMenu(self)
        remove_action = menu.addAction("Rimuovi clip")
        split_action = menu.addAction("Dividi qui")
        split_action.setEnabled(can_split)
        remove_action.triggered.connect(lambda checked=False, track_id=clip.track_id: self.remove_requested.emit(track_id))
        if can_split:
            split_action.triggered.connect(
                lambda checked=False, track_id=clip.track_id, split_seconds=split_time: self.split_requested.emit(track_id, split_seconds)
            )
        self._context_menu = menu
        menu.popup(event.globalPos())
        event.accept()
