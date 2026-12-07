"""Manual and OpenCV motion-path tracking utilities."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class MotionAnalysis:
    distance_pixels: float
    regularity: float


def track_template_between_frames(source_path: Path, target_path: Path, point: tuple[float, float], search_radius: int = 40):
    """Track a small template with normalized cross-correlation in the next frame."""
    source = cv2.imread(str(source_path), cv2.IMREAD_GRAYSCALE)
    target = cv2.imread(str(target_path), cv2.IMREAD_GRAYSCALE)
    if source is None or target is None:
        return None

    height, width = source.shape
    x = int(round(point[0] * width))
    y = int(round(point[1] * height))
    size = 16
    x1, y1 = max(0, x - size), max(0, y - size)
    x2, y2 = min(width, x + size), min(height, y + size)
    template = source[y1:y2, x1:x2]
    if template.size == 0:
        return None

    sx1 = max(0, x1 - search_radius)
    sy1 = max(0, y1 - search_radius)
    sx2 = min(width, x2 + search_radius)
    sy2 = min(height, y2 + search_radius)
    region = target[sy1:sy2, sx1:sx2]
    if region.shape[0] < template.shape[0] or region.shape[1] < template.shape[1]:
        return None

    result = cv2.matchTemplate(region, template, cv2.TM_CCOEFF_NORMED)
    _, max_value, _, max_location = cv2.minMaxLoc(result)
    if max_value < 0.35:
        return None

    found_x = sx1 + max_location[0] + template.shape[1] / 2
    found_y = sy1 + max_location[1] + template.shape[0] / 2
    return [found_x / width, found_y / height]


def analyze_motion(points: list[list[float]], width: int = 1920, height: int = 1080) -> MotionAnalysis:
    if len(points) < 2:
        return MotionAnalysis(0.0, 1.0)

    pixel_points = np.asarray([[point[0] * width, point[1] * height] for point in points], dtype=np.float32)
    segments = np.linalg.norm(pixel_points[1:] - pixel_points[:-1], axis=1)
    distance = float(segments.sum())
    if len(segments) < 2 or float(segments.mean()) <= 0:
        regularity = 1.0
    else:
        regularity = float(max(0.0, 1.0 - float(segments.std()) / float(segments.mean())))
    return MotionAnalysis(distance, regularity)
