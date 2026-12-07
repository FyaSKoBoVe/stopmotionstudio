"""Non-destructive image editing operations."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from PIL import Image, ImageEnhance, ImageOps


@dataclass
class ImageEditSettings:
    brightness: float = 1.0
    contrast: float = 1.0
    saturation: float = 1.0
    exposure: float = 1.0
    sharpness: float = 1.0
    temperature: float = 0.0
    red_balance: float = 0.0
    green_balance: float = 0.0
    blue_balance: float = 0.0
    rotation: float = 0.0
    resize_width: int = 0
    resize_height: int = 0


def apply_image_edits(source: Path, destination: Path, settings: ImageEditSettings) -> Path:
    """Apply settings and save a derivative, never modifying the source file."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened).convert("RGB")

        if settings.rotation:
            image = image.rotate(-settings.rotation, resample=Image.Resampling.BICUBIC, expand=True)

        if settings.resize_width > 0 and settings.resize_height > 0:
            image = image.resize((settings.resize_width, settings.resize_height), Image.Resampling.LANCZOS)

        if settings.brightness != 1.0:
            image = ImageEnhance.Brightness(image).enhance(settings.brightness)
        if settings.exposure != 1.0:
            image = ImageEnhance.Brightness(image).enhance(settings.exposure)
        if settings.contrast != 1.0:
            image = ImageEnhance.Contrast(image).enhance(settings.contrast)
        if settings.saturation != 1.0:
            image = ImageEnhance.Color(image).enhance(settings.saturation)
        if settings.sharpness != 1.0:
            image = ImageEnhance.Sharpness(image).enhance(settings.sharpness)

        red_shift = settings.temperature + settings.red_balance
        blue_shift = -settings.temperature + settings.blue_balance
        green_shift = settings.green_balance
        if red_shift or green_shift or blue_shift:
            from PIL import ImageChops
            bands = image.split()
            def shift_band(band, amount):
                if amount >= 0:
                    return ImageChops.add(band, Image.new("L", band.size, int(min(255, amount * 255))))
                return ImageChops.subtract(band, Image.new("L", band.size, int(min(255, -amount * 255))))
            image = Image.merge("RGB", (
                shift_band(bands[0], red_shift),
                shift_band(bands[1], green_shift),
                shift_band(bands[2], blue_shift),
            ))

        image.save(destination, quality=95)
    return destination


def crop_image(source: Path, destination: Path, left: int, top: int, right: int, bottom: int) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        image = ImageOps.exif_transpose(image).convert("RGB")
        width, height = image.size
        box = (
            max(0, left),
            max(0, top),
            min(width, right),
            min(height, bottom),
        )
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("Area di ritaglio non valida")
        image.crop(box).save(destination, quality=95)
    return destination
