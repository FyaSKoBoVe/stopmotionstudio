"""Live View placeholder widget."""

import math

from PySide6.QtCore import QPointF, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
import cv2
import numpy as np
from PySide6.QtWidgets import QLabel, QMenu, QVBoxLayout, QWidget


class LiveViewWidget(QWidget):
    motion_point_added = Signal(float, float)
    motion_point_moved = Signal(int, float, float)
    motion_node_added = Signal(float, float, float, float)
    motion_node_moved = Signal(int, float, float)
    motion_handle_moved = Signal(int, str, float, float)
    motion_track_points_changed = Signal(object)
    motion_node_delete_requested = Signal(int)
    motion_track_selected = Signal(int)
    motion_drawing_changed = Signal(bool)
    motion_editing_changed = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(480, 190)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)

        self._base_pixmap: QPixmap | None = None
        self._onion_overlays: list[tuple[QPixmap, object, float]] = []
        self._comparison_mode = False
        self._difference_mode = False
        self._difference_sensitivity = 60
        self._blend_mode = False
        self._blend_current_weight = 50
        self._blend_pixmap_cache: QPixmap | None = None
        self._onion_reference_pixmap: QPixmap | None = None
        self._onion_reference_pixmaps: list[QPixmap] = []
        self._onion_grid_enabled = False
        self._motion_vectors: list[tuple[float, float, float, float]] = []
        self._motion_vectors_enabled = False
        self._require_previous_reference = False
        self._motion_points: list[list[float]] = []
        self._motion_tracks: list[dict] = []
        self._visible_motion_track_ids: set[str] | None = None
        self._active_motion_track = 0
        self._active_motion_track_id: str | None = None
        self._motion_track_selected = True
        self._motion_curve = True
        self._motion_enabled = False
        self._motion_drawing = True
        self._motion_editing = False
        self._motion_length = 100
        self._motion_drag_index: int | None = None
        self._motion_drag_handle: tuple[int, str] | None = None
        self._motion_drag_rect = None
        self._selected_motion_node: int | None = None
        self._pending_motion_node: list[float] | None = None
        self._motion_track_drag_start: list[float] | None = None
        self._motion_track_drag_position = None
        self._motion_track_drag_origin: list[dict] | None = None
        self._motion_track_insert_position: tuple[int, float] | None = None
        self._motion_track_dragged = False
        self._motion_context_menu: QMenu | None = None

        self._label = QLabel("LIVE VIEW")
        self._label.setAlignment(Qt.AlignCenter)
        self._label.setAttribute(Qt.WA_TransparentForMouseEvents)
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
            self._base_pixmap = None
            self.update()
            return
        self._label.clear()
        self._base_pixmap = pixmap
        self.update()

    def clear_preview(self) -> None:
        self._base_pixmap = None
        self._onion_overlays = []
        self._onion_reference_pixmap = None
        self._onion_reference_pixmaps = []
        self._require_previous_reference = False
        self._blend_pixmap_cache = None
        self._motion_vectors = []
        self._motion_vectors_enabled = False
        self._motion_points = []
        self._motion_tracks = []
        self._active_motion_track = 0
        self._active_motion_track_id = None
        self._motion_editing = False
        self._motion_drawing = True
        self._motion_drag_index = None
        self._motion_drag_handle = None
        self._motion_drag_rect = None
        self._selected_motion_node = None
        self._pending_motion_node = None
        self._motion_track_drag_start = None
        self._motion_track_drag_position = None
        self._motion_track_drag_origin = None
        self._motion_track_insert_position = None
        self._motion_track_dragged = False
        self._label.clear()
        self._label.setText("LIVE VIEW")
        self.motion_editing_changed.emit(False)
        self.motion_drawing_changed.emit(True)
        self.update()

    def set_onion_overlays(
        self,
        overlays,
        previous_reference: QPixmap | None = None,
        previous_references: list[QPixmap] | None = None,
        motion_vectors: bool = False,
        require_previous_reference: bool = False,
    ) -> None:
        self._onion_overlays = overlays
        self._onion_reference_pixmap = previous_reference
        self._onion_reference_pixmaps = previous_references or (
            [previous_reference] if previous_reference is not None else []
        )
        self._require_previous_reference = require_previous_reference
        self._motion_vectors_enabled = motion_vectors
        self._refresh_derived_onion_layers(motion_vectors)
        self.update()

    def set_comparison_mode(self, enabled: bool) -> None:
        self._comparison_mode = enabled
        if enabled:
            self._difference_mode = False
            self._blend_mode = False
        self.update()

    def set_difference_mode(self, enabled: bool, sensitivity: int = 60) -> None:
        self._difference_mode = enabled
        self._difference_sensitivity = max(1, min(100, sensitivity))
        if enabled:
            self._comparison_mode = False
            self._blend_mode = False
        self.update()

    def set_difference_sensitivity(self, sensitivity: int) -> None:
        self._difference_sensitivity = max(1, min(100, sensitivity))
        self.update()

    def set_blend_mode(self, enabled: bool, current_weight: int = 50) -> None:
        self._blend_mode = enabled
        self._blend_current_weight = max(0, min(100, current_weight))
        if enabled:
            self._comparison_mode = False
            self._difference_mode = False
        self._refresh_derived_onion_layers(self._motion_vectors_enabled)
        self.update()

    def set_onion_alignment_grid(self, enabled: bool) -> None:
        self._onion_grid_enabled = enabled
        self.update()

    def _refresh_derived_onion_layers(self, motion_vectors: bool) -> None:
        self._blend_pixmap_cache = None
        if self._blend_mode and self._base_pixmap is not None:
            references = self._onion_reference_pixmaps
            if not references:
                reference = self._comparison_reference()
                references = [reference] if reference is not None else []
            if references:
                self._blend_pixmap_cache = self._blend_pixmaps(
                    self._base_pixmap,
                    references,
                    self._blend_current_weight,
                )

        self._motion_vectors = []
        if motion_vectors and self._base_pixmap is not None and self._onion_reference_pixmap is not None:
            self._motion_vectors = self._calculate_motion_vectors(
                self._base_pixmap,
                self._onion_reference_pixmap,
            )

    @staticmethod
    def _rgb_pixels(pixmap: QPixmap, width: int, height: int) -> np.ndarray:
        scaled = pixmap.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        image = scaled.toImage().convertToFormat(QImage.Format_RGB888)
        rows = np.frombuffer(image.constBits(), dtype=np.uint8).reshape(
            height,
            image.bytesPerLine(),
        )
        return rows[:, :width * 3].reshape(height, width, 3).copy()

    def register_pixmap(self, reference: QPixmap, current: QPixmap) -> QPixmap | None:
        if reference.isNull() or current.isNull():
            return None

        scale = min(1.0, 640 / max(current.width(), current.height()))
        width = max(2, round(current.width() * scale))
        height = max(2, round(current.height() * scale))
        current_pixels = self._rgb_pixels(current, width, height)
        reference_pixels = self._rgb_pixels(reference, width, height)
        current_gray = cv2.cvtColor(current_pixels, cv2.COLOR_RGB2GRAY)
        reference_gray = cv2.cvtColor(reference_pixels, cv2.COLOR_RGB2GRAY)
        warp = np.eye(2, 3, dtype=np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 80, 1e-5)
        try:
            cv2.findTransformECC(
                current_gray,
                reference_gray,
                warp,
                cv2.MOTION_EUCLIDEAN,
                criteria,
                None,
                5,
            )
            if not np.isfinite(warp).all():
                return None

            output_scale = min(1.0, 1280 / max(current.width(), current.height()))
            output_width = max(2, round(current.width() * output_scale))
            output_height = max(2, round(current.height() * output_scale))
            scale_x = output_width / width
            scale_y = output_height / height
            output_warp = warp.copy()
            output_warp[0, 1] *= scale_x / scale_y
            output_warp[1, 0] *= scale_y / scale_x
            output_warp[0, 2] *= scale_x
            output_warp[1, 2] *= scale_y
            reference_output = self._rgb_pixels(reference, output_width, output_height)
            aligned = cv2.warpAffine(
                reference_output,
                output_warp,
                (output_width, output_height),
                flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=(0, 0, 0),
            )
        except cv2.error:
            return None

        aligned_rgba = cv2.cvtColor(aligned, cv2.COLOR_RGB2RGBA)
        image = QImage(
            aligned_rgba.data,
            output_width,
            output_height,
            output_width * 4,
            QImage.Format_RGBA8888,
        )
        return QPixmap.fromImage(image.copy())

    def _blend_pixmaps(
        self,
        current: QPixmap,
        references: QPixmap | list[QPixmap],
        current_weight: int,
    ) -> QPixmap:
        width, height = current.width(), current.height()
        current_pixels = self._rgb_pixels(current, width, height)
        reference_pixmaps = references if isinstance(references, list) else [references]
        reference_pixels = np.zeros_like(current_pixels, dtype=np.uint32)
        for reference_pixmap in reference_pixmaps:
            reference_pixels += self._rgb_pixels(reference_pixmap, width, height).astype(np.uint32)
        if reference_pixmaps:
            reference_pixels = (reference_pixels / len(reference_pixmaps)).astype(np.uint8)
        else:
            reference_pixels = current_pixels
        weight = max(0, min(100, current_weight)) / 100
        blended = cv2.addWeighted(current_pixels, weight, reference_pixels, 1.0 - weight, 0)
        blended_rgba = cv2.cvtColor(blended, cv2.COLOR_RGB2RGBA)
        image = QImage(blended_rgba.data, width, height, width * 4, QImage.Format_RGBA8888)
        return QPixmap.fromImage(image.copy())

    def _calculate_motion_vectors(
        self,
        current: QPixmap,
        reference: QPixmap,
    ) -> list[tuple[float, float, float, float]]:
        if current.isNull() or reference.isNull():
            return []

        scale = min(1.0, 480 / max(current.width(), current.height()))
        width = max(2, round(current.width() * scale))
        height = max(2, round(current.height() * scale))
        current_gray = cv2.cvtColor(self._rgb_pixels(current, width, height), cv2.COLOR_RGB2GRAY)
        reference_gray = cv2.cvtColor(self._rgb_pixels(reference, width, height), cv2.COLOR_RGB2GRAY)
        flow = cv2.calcOpticalFlowFarneback(
            current_gray,
            reference_gray,
            None,
            0.5,
            3,
            15,
            3,
            5,
            1.2,
            0,
        )
        step = max(16, min(40, min(width, height) // 12))
        vectors = []
        for y in range(step // 2, height, step):
            for x in range(step // 2, width, step):
                dx, dy = -flow[y, x]
                magnitude = math.hypot(float(dx), float(dy))
                if 1.0 <= magnitude <= step * 2:
                    vectors.append((x / width, y / height, float(dx) / width, float(dy) / height))
        return vectors

    def set_motion_path(
        self,
        points: list[list[float]],
        enabled: bool = True,
        length: int = 100,
        path_id: str | None = None,
    ) -> None:
        path_changed = path_id != self._active_motion_track_id
        if path_changed:
            self._selected_motion_node = None
            self._motion_track_selected = True
            self._motion_editing = False
            self._motion_drawing = not points
            self.motion_editing_changed.emit(False)
            self.motion_drawing_changed.emit(self._motion_drawing)
        elif not self._motion_points and points and not self._motion_tracks:
            self._motion_drawing = False
        self._motion_points = [list(point) for point in points]
        self._motion_tracks = []
        self._active_motion_track_id = path_id
        self._motion_enabled = enabled
        self._motion_length = max(1, length)
        if not enabled and self._motion_editing:
            self.set_motion_editing(False)
        self.update()

    def set_motion_tracks(
        self,
        tracks: list[dict],
        active_track: int = 0,
        enabled: bool = True,
        length: int = 100,
    ) -> None:
        track_id = tracks[active_track].get("id") if tracks and 0 <= active_track < len(tracks) else None
        if track_id != self._active_motion_track_id:
            self._selected_motion_node = None
            self._motion_track_selected = True
            self._motion_editing = False
            active_points = tracks[active_track].get("points", []) if track_id is not None else []
            self._motion_drawing = not active_points
            self.motion_editing_changed.emit(False)
            self.motion_drawing_changed.emit(self._motion_drawing)
        self._motion_tracks = tracks
        self._active_motion_track = active_track
        self._active_motion_track_id = track_id
        self._motion_points = []
        self._motion_enabled = enabled
        self._motion_length = max(1, length)
        if not enabled and self._motion_editing:
            self.set_motion_editing(False)
        self.update()

    def set_visible_motion_tracks(self, track_ids: set[str] | None) -> None:
        self._visible_motion_track_ids = track_ids
        if (
            self._active_motion_track_id is not None
            and track_ids is not None
            and self._active_motion_track_id not in track_ids
        ):
            self._selected_motion_node = None
            self._motion_track_selected = False
            self.set_motion_editing(False)
        self.update()

    def deselect_motion_track(self) -> None:
        self._selected_motion_node = None
        self._motion_track_selected = False
        self.set_motion_editing(False)
        self.update()

    def _motion_track_is_visible(self, track: dict) -> bool:
        return (
            self._visible_motion_track_ids is None
            or track.get("id") in self._visible_motion_track_ids
        )

    def set_motion_editing(self, enabled: bool) -> None:
        active_points = (
            self._motion_tracks[self._active_motion_track].get("points", [])
            if self._motion_tracks and 0 <= self._active_motion_track < len(self._motion_tracks)
            else self._motion_points
        )
        can_edit = bool(self._motion_enabled and active_points)
        editing = bool(enabled and can_edit)
        if self._motion_editing == editing:
            return
        self._motion_editing = editing
        if editing:
            self._motion_track_selected = True
            self._motion_drawing = False
            self.motion_drawing_changed.emit(False)
        self.motion_editing_changed.emit(editing)
        self.update()

    def clear_motion_path(self) -> None:
        self._motion_points = []
        self.update()

    def clear_onion_overlays(self) -> None:
        self._onion_overlays = []
        self._onion_reference_pixmap = None
        self._onion_reference_pixmaps = []
        self._blend_pixmap_cache = None
        self._motion_vectors = []
        self._motion_vectors_enabled = False
        self.update()

    def _comparison_reference(self) -> QPixmap | None:
        if self._onion_reference_pixmap is not None:
            return self._onion_reference_pixmap
        if self._require_previous_reference:
            return None
        return self._onion_overlays[0][0] if self._onion_overlays else None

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

    def _difference_pixmap(
        self,
        current: QPixmap,
        reference: QPixmap,
        target_size,
        sensitivity: int = 60,
    ) -> QPixmap:
        size = target_size if target_size.width() > 0 and target_size.height() > 0 else current.size()
        current_scaled = current.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        reference_scaled = reference.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        width = min(current_scaled.width(), reference_scaled.width())
        height = min(current_scaled.height(), reference_scaled.height())
        if width < 1 or height < 1:
            return QPixmap()

        current_scaled = current_scaled.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        reference_scaled = reference_scaled.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        current_pixels = self._rgb_pixels(current_scaled, width, height)
        reference_pixels = self._rgb_pixels(reference_scaled, width, height)

        absolute_difference = cv2.absdiff(current_pixels, reference_pixels)
        magnitude = np.max(absolute_difference, axis=2).astype(np.float32)
        threshold = 255.0 * (1.0 - max(1, min(100, sensitivity)) / 100.0)
        if threshold >= 255.0:
            threshold = 254.0
        strength = np.clip((magnitude - threshold) / max(1.0, 255.0 - threshold), 0.0, 1.0)

        result = np.empty((height, width, 4), dtype=np.uint8)
        result[:, :, 0] = (18 + strength * 52).astype(np.uint8)
        result[:, :, 1] = (22 + strength * 208).astype(np.uint8)
        result[:, :, 2] = (28 + strength * 212).astype(np.uint8)
        result[:, :, 3] = 255
        difference_image = QImage(
            result.data,
            width,
            height,
            width * 4,
            QImage.Format_RGBA8888,
        )
        return QPixmap.fromImage(difference_image.copy())

    def _draw_scaled_pixmap(self, painter: QPainter, pixmap: QPixmap, target) -> None:
        display_rect = self._scaled_pixmap_rect(pixmap, target)
        scaled = pixmap.scaled(display_rect.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawPixmap(display_rect.left(), display_rect.top(), scaled)

    @staticmethod
    def _scaled_pixmap_rect(pixmap: QPixmap, target):
        scaled = pixmap.scaled(target.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = target.left() + (target.width() - scaled.width()) // 2
        y = target.top() + (target.height() - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())

    @staticmethod
    def _draw_alignment_grid(painter: QPainter, target) -> None:
        painter.save()
        painter.setPen(QPen(QColor(255, 255, 255, 150), 1, Qt.DashLine))
        for division in (1, 2):
            x = target.left() + target.width() * division // 3
            y = target.top() + target.height() * division // 3
            painter.drawLine(x, target.top(), x, target.bottom())
            painter.drawLine(target.left(), y, target.right(), y)
        painter.restore()

    def _draw_motion_vectors(self, painter: QPainter, target) -> None:
        if not self._motion_vectors:
            return
        painter.save()
        painter.setPen(QPen(QColor("#00f5d4"), 2, Qt.SolidLine, Qt.RoundCap))
        for x, y, dx, dy in self._motion_vectors:
            start_x = target.left() + x * target.width()
            start_y = target.top() + y * target.height()
            end_x = start_x + dx * target.width()
            end_y = start_y + dy * target.height()
            painter.drawLine(QPointF(start_x, start_y), QPointF(end_x, end_y))
            angle = math.atan2(dy * target.height(), dx * target.width())
            head = 6.0
            for offset in (-0.65, 0.65):
                painter.drawLine(
                    QPointF(end_x, end_y),
                    QPointF(
                        end_x - head * math.cos(angle + offset),
                        end_y - head * math.sin(angle + offset),
                    ),
                )
        painter.restore()

    @staticmethod
    def _motion_track_color(index: int) -> QColor:
        return QColor.fromHsv((index * 137) % 360, 190, 255)

    @staticmethod
    def _motion_arrowhead(path: QPainterPath, size: float = 12.0) -> QPolygonF | None:
        if path.elementCount() < 2:
            return None

        tip = path.pointAtPercent(1.0)
        previous = path.pointAtPercent(0.95)
        dx = tip.x() - previous.x()
        dy = tip.y() - previous.y()
        length = math.hypot(dx, dy)
        if length < 1e-6:
            previous = path.pointAtPercent(0.5)
            dx = tip.x() - previous.x()
            dy = tip.y() - previous.y()
            length = math.hypot(dx, dy)
        if length < 1e-6:
            return None

        unit_x, unit_y = dx / length, dy / length
        base_x = tip.x() - unit_x * size
        base_y = tip.y() - unit_y * size
        wing = size * 0.55
        perpendicular_x, perpendicular_y = -unit_y * wing, unit_x * wing
        return QPolygonF(
            [
                tip,
                QPointF(base_x + perpendicular_x, base_y + perpendicular_y),
                QPointF(base_x - perpendicular_x, base_y - perpendicular_y),
            ]
        )

    def _display_rect(self):
        if self._base_pixmap is None:
            return self.rect().adjusted(24, 24, -24, -24)
        available = self.rect().adjusted(24, 24, -24, -24)
        scaled = self._base_pixmap.scaled(available.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = available.left() + (available.width() - scaled.width()) // 2
        y = available.top() + (available.height() - scaled.height()) // 2
        return self.rect_from_xywh(x, y, scaled.width(), scaled.height())

    def _comparison_panes(self):
        bounds = self.rect().adjusted(24, 24, -24, -24)
        left = bounds.adjusted(0, 0, -bounds.width() // 2, 0)
        right = bounds.adjusted(bounds.width() // 2, 0, 0, 0)
        return left, right, self._comparison_reference()

    def _motion_display_rects(self):
        if self._comparison_mode and self._base_pixmap is not None:
            left, right, reference = self._comparison_panes()
            targets = [self._scaled_pixmap_rect(self._base_pixmap, left)]
            if reference is not None:
                targets.append(self._scaled_pixmap_rect(reference, right))
            return targets
        return [self._display_rect()]

    def rect_from_xywh(self, x, y, width, height):
        from PySide6.QtCore import QRect
        return QRect(x, y, width, height)

    @staticmethod
    def _position_in_rect(position, target, clamp: bool = True):
        if not (
            target.left() <= position.x() <= target.right() + 1
            and target.top() <= position.y() <= target.bottom() + 1
        ):
            if not clamp:
                return None
        x = (position.x() - target.left()) / max(1, target.width())
        y = (position.y() - target.top()) / max(1, target.height())
        if clamp:
            return [max(0.0, min(1.0, x)), max(0.0, min(1.0, y))]
        return [x, y]

    def _widget_to_normalized(self, position):
        return self._position_in_rect(position, self._display_rect(), clamp=False)

    def _motion_position(self, position):
        for target in self._motion_display_rects():
            normalized = self._position_in_rect(position, target, clamp=False)
            if normalized is not None:
                return normalized, target
        return None, None

    def _motion_node_at(self, position) -> int | None:
        points = (
            self._motion_tracks[self._active_motion_track].get("points", [])
            if self._motion_tracks and 0 <= self._active_motion_track < len(self._motion_tracks)
            else self._motion_points
        )
        for target in self._motion_display_rects():
            for index, node in enumerate(points):
                x = target.left() + node["x"] * target.width()
                y = target.top() + node["y"] * target.height()
                if (position.x() - x) ** 2 + (position.y() - y) ** 2 <= 12 ** 2:
                    return index
        return None

    @staticmethod
    def _motion_node_handle(
        points: list[dict],
        index: int,
        handle_name: str,
        curve: bool,
    ) -> tuple[float, float] | None:
        if not curve or not 0 <= index < len(points) or len(points) < 2:
            return None
        node = points[index]
        handle = node.get(handle_name)
        if handle is not None:
            return handle[0], handle[1]

        if handle_name == "out":
            previous = points[max(0, index - 1)]
            following = points[min(len(points) - 1, index + 1)]
            return (
                (following["x"] - previous["x"]) / 6,
                (following["y"] - previous["y"]) / 6,
            )
        if handle_name == "in":
            previous = points[max(0, index - 1)]
            following = points[min(len(points) - 1, index + 1)]
            return (
                (previous["x"] - following["x"]) / 6,
                (previous["y"] - following["y"]) / 6,
            )
        return None

    def _show_motion_node_context_menu(self, index: int, global_position) -> None:
        menu = QMenu(self)
        remove_action = menu.addAction("Elimina nodo")
        remove_action.triggered.connect(
            lambda checked=False, node_index=index: self._delete_motion_node(node_index)
        )
        self._motion_context_menu = menu
        menu.popup(global_position)

    def _delete_motion_node(self, index: int) -> None:
        self.set_motion_editing(False)
        self.motion_node_delete_requested.emit(index)

    def mousePressEvent(self, event) -> None:
        if not self._motion_enabled:
            return super().mousePressEvent(event)
        if event.button() == Qt.RightButton:
            node_index = self._motion_node_at(event.position())
            if self._motion_editing and node_index is not None:
                self._motion_track_selected = True
                self._selected_motion_node = node_index
                self.set_motion_editing(False)
                self._show_motion_node_context_menu(index=node_index, global_position=event.globalPosition().toPoint())
                event.accept()
                return
            if self._motion_drawing:
                self._motion_drawing = False
                self._pending_motion_node = None
                self.motion_drawing_changed.emit(False)
            self._selected_motion_node = None
            self._motion_track_selected = False
            if self._motion_editing:
                self.set_motion_editing(False)
            self.update()
            event.accept()
            return
        if event.button() != Qt.LeftButton:
            return super().mousePressEvent(event)
        normalized, motion_target = self._motion_position(event.position())
        if normalized is None:
            return
        if self._motion_tracks:
            active_index = self._active_motion_track
            track = self._motion_tracks[active_index]
            points = track.get("points", [])
            curve = bool(track.get("curve", self._motion_curve))
            if self._motion_editing and self._selected_motion_node is not None and 0 <= self._selected_motion_node < len(points):
                node = points[self._selected_motion_node]
                for target in self._motion_display_rects():
                    for handle_name in ("in", "out"):
                        handle = self._motion_node_handle(
                            points,
                            self._selected_motion_node,
                            handle_name,
                            curve,
                        )
                        if handle:
                            hx = target.left() + (node["x"] + handle[0]) * target.width()
                            hy = target.top() + (node["y"] + handle[1]) * target.height()
                            if ((event.position().x() - hx) ** 2 + (event.position().y() - hy) ** 2) <= 10 ** 2:
                                self._motion_drag_handle = (self._selected_motion_node, handle_name)
                                self._motion_drag_rect = target
                                return
            for target in self._motion_display_rects():
                for index, node in enumerate(points):
                    x = target.left() + node["x"] * target.width()
                    y = target.top() + node["y"] * target.height()
                    if (
                        self._motion_track_is_visible(track)
                        and ((event.position().x() - x) ** 2 + (event.position().y() - y) ** 2) <= 12 ** 2
                    ):
                        if not self._motion_editing:
                            self._motion_track_selected = True
                            self._selected_motion_node = index
                            self.set_motion_editing(True)
                            return
                        self._motion_track_selected = True
                        self._selected_motion_node = index
                        self._motion_drag_index = index
                        self._motion_drag_rect = target
                        self.update()
                        return
            nearest = self._nearest_motion_segment(event.position())
            if nearest is not None and nearest[3] <= 12:
                track_index, segment_index, segment_t, _distance, target = nearest
                if track_index != active_index:
                    self.motion_track_selected.emit(track_index)
                    return
                if not self._motion_track_selected:
                    self._motion_track_selected = True
                    self.set_motion_editing(True)
                    return
                if not self._motion_editing:
                    self.set_motion_editing(True)
                    return
                if self._motion_editing:
                    self._motion_track_drag_start = self._position_in_rect(
                        event.position(), target
                    )
                    self._motion_drag_rect = target
                    self._motion_track_drag_position = event.position()
                    self._motion_track_drag_origin = [
                        {
                            key: value.copy() if isinstance(value, list) else value
                            for key, value in point.items()
                        }
                        for point in points
                    ]
                    self._motion_track_insert_position = (segment_index, segment_t)
                    self._motion_track_dragged = False
                    return
            self._selected_motion_node = None
            if self._motion_editing:
                self._pending_motion_node = normalized
                self._motion_drag_rect = motion_target
                self._selected_motion_node = len(points)
                self.update()
                return
            if not self._motion_drawing:
                self.update()
                return
            self._pending_motion_node = normalized
            self._motion_drag_rect = motion_target
            self._selected_motion_node = len(points)
            self.update()
            return

        target = motion_target
        for index, point in enumerate(self._motion_points):
            x = target.left() + point[0] * target.width()
            y = target.top() + point[1] * target.height()
            if ((event.position().x() - x) ** 2 + (event.position().y() - y) ** 2) <= 12 ** 2:
                if not self._motion_editing:
                    return
                self._motion_drag_index = index
                self._motion_drag_rect = target
                return
        if self._motion_drawing or self._motion_editing:
            self.motion_point_added.emit(normalized[0], normalized[1])

    def mouseMoveEvent(self, event) -> None:
        if not self._motion_editing:
            return super().mouseMoveEvent(event)
        if self._motion_track_drag_start is not None and self._motion_track_drag_origin is not None:
            dx_pixels = event.position().x() - self._motion_track_drag_position.x()
            dy_pixels = event.position().y() - self._motion_track_drag_position.y()
            if not self._motion_track_dragged and dx_pixels * dx_pixels + dy_pixels * dy_pixels < 9:
                return
            self._motion_track_dragged = True
            normalized = self._position_in_rect(
                event.position(), self._motion_drag_rect, clamp=True
            )
            if normalized is None:
                return
            dx = normalized[0] - self._motion_track_drag_start[0]
            dy = normalized[1] - self._motion_track_drag_start[1]
            min_x = min(point["x"] for point in self._motion_track_drag_origin)
            max_x = max(point["x"] for point in self._motion_track_drag_origin)
            min_y = min(point["y"] for point in self._motion_track_drag_origin)
            max_y = max(point["y"] for point in self._motion_track_drag_origin)
            dx = max(-min_x, min(1.0 - max_x, dx))
            dy = max(-min_y, min(1.0 - max_y, dy))
            moved_points = [
                {**point, "x": point["x"] + dx, "y": point["y"] + dy}
                for point in self._motion_track_drag_origin
            ]
            self.motion_track_points_changed.emit(moved_points)
            self.update()
            return
        if self._motion_drag_handle is not None:
            normalized = self._position_in_rect(
                event.position(), self._motion_drag_rect, clamp=True
            )
            if normalized is not None:
                index, handle_name = self._motion_drag_handle
                self.motion_handle_moved.emit(index, handle_name, normalized[0], normalized[1])
            return
        if self._motion_drag_index is None:
            return
        normalized = self._position_in_rect(
            event.position(), self._motion_drag_rect, clamp=True
        )
        if normalized is not None:
            if self._motion_tracks:
                self.motion_node_moved.emit(self._motion_drag_index, normalized[0], normalized[1])
            else:
                self.motion_point_moved.emit(self._motion_drag_index, normalized[0], normalized[1])

    def mouseReleaseEvent(self, event) -> None:
        if self._motion_track_drag_start is not None:
            if not self._motion_track_dragged and self._motion_tracks and self._motion_track_insert_position is not None:
                track = self._motion_tracks[self._active_motion_track]
                segment_index, segment_t = self._motion_track_insert_position
                updated_points = self._insert_motion_node(
                    track.get("points", []),
                    segment_index,
                    segment_t,
                    bool(track.get("curve", self._motion_curve)),
                )
                self._selected_motion_node = segment_index + 1
                self.motion_track_points_changed.emit(updated_points)
            self._motion_track_drag_start = None
            self._motion_track_drag_position = None
            self._motion_track_drag_origin = None
            self._motion_track_insert_position = None
            self._motion_track_dragged = False
        if self._pending_motion_node is not None:
            start = self._pending_motion_node
            end = self._position_in_rect(
                event.position(), self._motion_drag_rect, clamp=True
            ) or start
            dx, dy = end[0] - start[0], end[1] - start[1]
            self.motion_node_added.emit(start[0], start[1], dx, dy)
            self._pending_motion_node = None
        self._motion_drag_index = None
        self._motion_drag_handle = None
        self._motion_drag_rect = None

    def _nearest_motion_segment(self, position):
        nearest = None
        for track_index, track in enumerate(self._motion_tracks):
            if not self._motion_track_is_visible(track):
                continue
            points = track.get("points", [])
            if len(points) < 2:
                continue
            curve = bool(track.get("curve", self._motion_curve))
            for target in self._motion_display_rects():
                if self._position_in_rect(position, target) is None:
                    continue
                for segment_index in range(len(points) - 1):
                    segment = self._motion_segment_path(points, segment_index, target, curve)
                    for step in range(41):
                        percent = step / 40
                        point = segment.pointAtPercent(percent)
                        distance = ((position.x() - point.x()) ** 2 + (position.y() - point.y()) ** 2) ** 0.5
                        if nearest is None or distance < nearest[3]:
                            nearest = (track_index, segment_index, percent, distance, target)
        return nearest

    @staticmethod
    def _motion_segment_path(points: list[dict], index: int, target, curve: bool):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPainterPath

        start = points[index]
        end = points[index + 1]
        start_pos = QPointF(
            target.left() + start["x"] * target.width(),
            target.top() + start["y"] * target.height(),
        )
        end_pos = QPointF(
            target.left() + end["x"] * target.width(),
            target.top() + end["y"] * target.height(),
        )
        path = QPainterPath(start_pos)
        if not curve:
            path.lineTo(end_pos)
            return path
        start_previous = points[max(0, index - 1)]
        start_following = points[min(len(points) - 1, index + 1)]
        end_previous = points[max(0, index)]
        end_following = points[min(len(points) - 1, index + 2)]
        start_handle = start.get(
            "out",
            (
                (start_following["x"] - start_previous["x"]) / 6,
                (start_following["y"] - start_previous["y"]) / 6,
            ),
        )
        end_handle = end.get(
            "in",
            (
                (end_previous["x"] - end_following["x"]) / 6,
                (end_previous["y"] - end_following["y"]) / 6,
            ),
        )
        path.cubicTo(
            QPointF(
                start_pos.x() + start_handle[0] * target.width(),
                start_pos.y() + start_handle[1] * target.height(),
            ),
            QPointF(
                end_pos.x() + end_handle[0] * target.width(),
                end_pos.y() + end_handle[1] * target.height(),
            ),
            end_pos,
        )
        return path

    @staticmethod
    def _insert_motion_node(points: list[dict], index: int, t: float, curve: bool) -> list[dict]:
        updated = [dict(node) for node in points]
        start = updated[index]
        end = updated[index + 1]
        start_pos = (start["x"], start["y"])
        end_pos = (end["x"], end["y"])
        if not curve:
            inserted = {
                "x": start_pos[0] + (end_pos[0] - start_pos[0]) * t,
                "y": start_pos[1] + (end_pos[1] - start_pos[1]) * t,
            }
        else:
            start_previous = updated[max(0, index - 1)]
            start_following = updated[min(len(updated) - 1, index + 1)]
            end_previous = updated[max(0, index)]
            end_following = updated[min(len(updated) - 1, index + 2)]
            out_handle = start.get(
                "out",
                (
                    (start_following["x"] - start_previous["x"]) / 6,
                    (start_following["y"] - start_previous["y"]) / 6,
                ),
            )
            in_handle = end.get(
                "in",
                (
                    (end_previous["x"] - end_following["x"]) / 6,
                    (end_previous["y"] - end_following["y"]) / 6,
                ),
            )
            p0 = start_pos
            p1 = (start_pos[0] + out_handle[0], start_pos[1] + out_handle[1])
            p2 = (end_pos[0] + in_handle[0], end_pos[1] + in_handle[1])
            p3 = end_pos

            def interpolate(first, second):
                return (
                    first[0] + (second[0] - first[0]) * t,
                    first[1] + (second[1] - first[1]) * t,
                )

            q0, q1, q2 = interpolate(p0, p1), interpolate(p1, p2), interpolate(p2, p3)
            r0, r1 = interpolate(q0, q1), interpolate(q1, q2)
            anchor = interpolate(r0, r1)
            start["out"] = [q0[0] - p0[0], q0[1] - p0[1]]
            end["in"] = [q2[0] - p3[0], q2[1] - p3[1]]
            inserted = {
                "x": anchor[0],
                "y": anchor[1],
                "in": [r0[0] - anchor[0], r0[1] - anchor[1]],
                "out": [r1[0] - anchor[0], r1[1] - anchor[1]],
            }
        updated.insert(index + 1, inserted)
        return updated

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
            grid_targets = []
            vector_target = self._display_rect()
            if self._difference_mode:
                reference_pixmap = self._comparison_reference()
                if reference_pixmap is not None:
                    difference = self._difference_pixmap(
                        self._base_pixmap,
                        reference_pixmap,
                        target.size(),
                        self._difference_sensitivity,
                    )
                    if not difference.isNull():
                        self._draw_scaled_pixmap(painter, difference, target)
                        grid_targets.append(self._scaled_pixmap_rect(difference, target))
                else:
                    self._draw_scaled_pixmap(painter, self._base_pixmap, target)
                    grid_targets.append(self._scaled_pixmap_rect(self._base_pixmap, target))
                painter.setPen(QColor("#aeb8c6"))
                painter.drawText(
                    target,
                    Qt.AlignBottom | Qt.AlignHCenter,
                    "Differenza rispetto al fotogramma precedente"
                    if reference_pixmap is not None
                    else "Fotogramma precedente non disponibile",
                )
            elif self._blend_mode:
                blend_pixmap = self._blend_pixmap_cache
                if blend_pixmap is not None:
                    self._draw_scaled_pixmap(painter, blend_pixmap, target)
                    grid_targets.append(self._scaled_pixmap_rect(blend_pixmap, target))
                else:
                    self._draw_scaled_pixmap(painter, self._base_pixmap, target)
                    grid_targets.append(self._scaled_pixmap_rect(self._base_pixmap, target))
                painter.setPen(QColor("#aeb8c6"))
                painter.drawText(
                    target,
                    Qt.AlignBottom | Qt.AlignHCenter,
                    "Fusione fotogramma corrente / precedente"
                    if blend_pixmap is not None
                    else "Fotogramma precedente non disponibile",
                )
            elif self._comparison_mode:
                left, right, reference_pixmap = self._comparison_panes()
                self._draw_scaled_pixmap(painter, self._base_pixmap, left)
                current_rect = self._scaled_pixmap_rect(self._base_pixmap, left)
                grid_targets.append(current_rect)
                vector_target = current_rect
                if reference_pixmap is not None:
                    self._draw_scaled_pixmap(painter, reference_pixmap, right)
                    grid_targets.append(self._scaled_pixmap_rect(reference_pixmap, right))
                painter.setPen(QColor("#aeb8c6"))
                painter.drawText(left, Qt.AlignBottom | Qt.AlignHCenter, "Corrente")
                painter.drawText(
                    right,
                    Qt.AlignBottom | Qt.AlignHCenter,
                    "Confronto" if reference_pixmap is not None else "Non disponibile",
                )
            else:
                self._draw_scaled_pixmap(painter, self._base_pixmap, target)
                grid_targets.append(self._display_rect())
                for overlay_pixmap, color, opacity in self._onion_overlays:
                    tinted = self._tinted_pixmap(overlay_pixmap, color, opacity)
                    self._draw_scaled_pixmap(painter, tinted, target)

            if self._onion_grid_enabled:
                for grid_target in grid_targets:
                    self._draw_alignment_grid(painter, grid_target)
            if self._motion_vectors_enabled:
                self._draw_motion_vectors(painter, vector_target)

        if self._motion_enabled and self._motion_tracks:
            for track_index, track in enumerate(self._motion_tracks):
                if not self._motion_track_is_visible(track):
                    continue
                points = track.get("points", [])
                if not points:
                    continue
                active = track_index == self._active_motion_track
                color = self._motion_track_color(track_index)
                for target in self._motion_display_rects():
                    painter.save()
                    painter.setClipRect(target)
                    path = self._motion_qpath(
                        points,
                        target,
                        bool(track.get("curve", self._motion_curve)),
                    )
                    painter.setPen(color)
                    painter.setBrush(Qt.NoBrush)
                    painter.drawPath(path)
                    arrowhead = self._motion_arrowhead(path)
                    if arrowhead is not None:
                        painter.setPen(color)
                        painter.setBrush(color)
                        painter.drawPolygon(arrowhead)
                    if active and self._motion_track_selected:
                        for index, node in enumerate(points):
                            x = int(target.left() + node["x"] * target.width())
                            y = int(target.top() + node["y"] * target.height())
                            if index == self._selected_motion_node:
                                for handle_name in ("in", "out"):
                                    handle = self._motion_node_handle(
                                        points,
                                        index,
                                        handle_name,
                                        bool(track.get("curve", self._motion_curve)),
                                    )
                                    if handle:
                                        hx = int(x + handle[0] * target.width())
                                        hy = int(y + handle[1] * target.height())
                                        painter.setPen(QColor("#aeb8c6"))
                                        painter.drawLine(x, y, hx, hy)
                                        painter.setBrush(QColor("#ffffff"))
                                        painter.drawEllipse(hx - 4, hy - 4, 8, 8)
                            painter.setPen(color)
                            painter.setBrush(
                                QColor("#ffffff")
                                if index == self._selected_motion_node
                                else color
                            )
                            painter.drawEllipse(x - 5, y - 5, 10, 10)
                    painter.restore()
        elif self._motion_enabled and self._motion_points:
            for target in self._motion_display_rects():
                pixel_points = [
                    (int(target.left() + point[0] * target.width()), int(target.top() + point[1] * target.height()))
                    for point in self._motion_points[-self._motion_length:]
                ]
                painter.setPen(QColor("#00d4ff"))
                painter.setBrush(QColor("#ffffff"))
                for first, second in zip(pixel_points, pixel_points[1:]):
                    painter.drawLine(first[0], first[1], second[0], second[1])
                if len(pixel_points) >= 2:
                    final_path = QPainterPath(QPointF(*pixel_points[-2]))
                    final_path.lineTo(QPointF(*pixel_points[-1]))
                    arrowhead = self._motion_arrowhead(final_path)
                    if arrowhead is not None:
                        painter.setPen(QColor("#00d4ff"))
                        painter.setBrush(QColor("#00d4ff"))
                        painter.drawPolygon(arrowhead)
                for x, y in pixel_points:
                    painter.drawEllipse(x - 5, y - 5, 10, 10)

        painter.setPen(QColor("#707985"))
        painter.setFont(QFont("Sans", 11, QFont.Bold))
        painter.end()

    @staticmethod
    def _motion_qpath(points: list[dict], target, curve: bool):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPainterPath

        first = points[0]
        path = QPainterPath(QPointF(
            target.left() + first["x"] * target.width(),
            target.top() + first["y"] * target.height(),
        ))
        for index in range(len(points) - 1):
            start = points[index]
            end = points[index + 1]
            start_pos = QPointF(
                target.left() + start["x"] * target.width(),
                target.top() + start["y"] * target.height(),
            )
            end_pos = QPointF(
                target.left() + end["x"] * target.width(),
                target.top() + end["y"] * target.height(),
            )
            if curve:
                start_handle = start.get("out")
                end_handle = end.get("in")
                if start_handle is None:
                    previous = points[max(0, index - 1)]
                    following = points[min(len(points) - 1, index + 1)]
                    start_handle = ((following["x"] - previous["x"]) / 6, (following["y"] - previous["y"]) / 6)
                if end_handle is None:
                    previous = points[max(0, index)]
                    following = points[min(len(points) - 1, index + 2)]
                    end_handle = ((previous["x"] - following["x"]) / 6, (previous["y"] - following["y"]) / 6)
                control1 = QPointF(
                    start_pos.x() + start_handle[0] * target.width(),
                    start_pos.y() + start_handle[1] * target.height(),
                )
                control2 = QPointF(
                    end_pos.x() + end_handle[0] * target.width(),
                    end_pos.y() + end_handle[1] * target.height(),
                )
                path.cubicTo(control1, control2, end_pos)
            else:
                path.lineTo(end_pos)
        return path
