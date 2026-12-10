"""Startup dependency diagnostics."""

from __future__ import annotations

import shutil


def external_dependencies() -> dict[str, bool]:
    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "gphoto2": shutil.which("gphoto2") is not None,
    }


def missing_required_dependencies() -> list[str]:
    dependencies = external_dependencies()
    return [name for name in ("ffmpeg", "ffprobe") if not dependencies[name]]
