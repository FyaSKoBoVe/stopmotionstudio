"""Audio import, metadata, trimming, recording and mixing utilities."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import sounddevice as sd
import soundfile as sf


SUPPORTED_AUDIO_SUFFIXES = {".wav", ".mp3", ".aac", ".m4a", ".flac", ".ogg"}


def ffprobe_duration(path: Path) -> float:
    executable = shutil.which("ffprobe")
    if executable is None:
        raise RuntimeError("FFprobe non disponibile")
    result = subprocess.run(
        [executable, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Errore lettura durata audio")
    try:
        return float(result.stdout.strip())
    except ValueError as error:
        raise RuntimeError("Durata audio non disponibile") from error


def trim_audio(source: Path, destination: Path, start: float, duration: float) -> Path:
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise RuntimeError("FFmpeg non disponibile")
    destination.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [executable, "-y", "-v", "error", "-ss", str(max(0.0, start)), "-i", str(source), "-t", str(max(0.01, duration)), "-c:a", "aac", str(destination)],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "Errore taglio audio")
    return destination


def record_audio(destination: Path, duration_seconds: float = 10.0, sample_rate: int = 44100) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    recording = sd.rec(
        int(duration_seconds * sample_rate),
        samplerate=sample_rate,
        channels=1,
        dtype="float32",
    )
    sd.wait()
    sf.write(str(destination), recording, sample_rate)
    return destination


def audio_devices() -> list[str]:
    try:
        return [str(index) for index, device in enumerate(sd.query_devices()) if device.get("max_input_channels", 0) > 0]
    except Exception:
        return []
