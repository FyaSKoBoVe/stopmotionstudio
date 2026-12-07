"""Flicker analysis and non-destructive frame brightness correction."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageOps


@dataclass(frozen=True)
class FlickerFrameResult:
    frame_index: int
    mean_luminance: float
    median_luminance: float
    std_luminance: float
    percentile_10: float
    percentile_90: float
    change_from_previous: float | None = None


@dataclass(frozen=True)
class FlickerAnalysis:
    frames: list[FlickerFrameResult]
    suspicious_indices: list[int]


def analyze_flicker(image_paths: list[Path], threshold: float = 8.0, start_index: int = 0) -> FlickerAnalysis:
    """Analyze luminance and return sudden changes relative to adjacent frames."""
    results: list[FlickerFrameResult] = []
    previous_mean: float | None = None

    for offset, path in enumerate(image_paths):
        with Image.open(path) as source:
            grayscale = np.asarray(ImageOps.grayscale(source), dtype=np.float32)
        if grayscale.size == 0:
            mean = median = std = p10 = p90 = 0.0
        else:
            mean = float(grayscale.mean())
            median = float(np.median(grayscale))
            std = float(grayscale.std())
            p10 = float(np.percentile(grayscale, 10))
            p90 = float(np.percentile(grayscale, 90))

        change = None if previous_mean is None else abs(mean - previous_mean)
        results.append(FlickerFrameResult(
            frame_index=start_index + offset,
            mean_luminance=mean,
            median_luminance=median,
            std_luminance=std,
            percentile_10=p10,
            percentile_90=p90,
            change_from_previous=change,
        ))
        previous_mean = mean

    suspicious = [
        result.frame_index
        for result in results
        if result.change_from_previous is not None and result.change_from_previous >= threshold
    ]
    return FlickerAnalysis(results, suspicious)


def normalize_luminance(image: Image.Image, target_mean: float) -> Image.Image:
    """Shift RGB image luminance toward a target mean without changing its size."""
    rgb = np.asarray(image.convert("RGB"), dtype=np.float32)
    luminance = 0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]
    current_mean = float(luminance.mean())
    if current_mean <= 0:
        return image.convert("RGB")

    shifted = rgb + (target_mean - current_mean)
    return Image.fromarray(np.clip(shifted, 0, 255).astype(np.uint8), "RGB")


def correct_flicker_frame(
    source_path: Path,
    destination_path: Path,
    target_mean: float,
    contrast_factor: float = 1.0,
) -> Path:
    """Write a corrected derivative while leaving the source original untouched."""
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source_path) as source:
        corrected = normalize_luminance(source, target_mean)
        if contrast_factor != 1.0:
            corrected = ImageEnhance.Contrast(corrected).enhance(contrast_factor)
        corrected.save(destination_path, quality=95)
    return destination_path
