"""FFmpeg-based sequence export."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import shutil
import subprocess

from PIL import Image, ImageOps


@dataclass
class ExportSettings:
    format: str = "MP4"
    codec: str = "H.264"
    resolution: str = "1920 × 1080"
    custom_width: int = 1920
    custom_height: int = 1080
    fps: int = 12
    quality: int = 18
    bitrate_kbps: int = 0
    aspect_ratio: str = "Nativo"
    include_audio: bool = True


def available_codecs() -> dict[str, str]:
    executable = shutil.which("ffmpeg")
    if executable is None:
        return {}
    result = subprocess.run([executable, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=15)
    text = result.stdout + result.stderr
    available = {}
    for name, encoder in (("H.264", "libx264"), ("H.265", "libx265"), ("ProRes", "prores_ks")):
        if encoder in text:
            available[name] = encoder
    return available


def resolution_for(settings: ExportSettings) -> tuple[int, int]:
    presets = {
        "720p": (1280, 720),
        "1080p": (1920, 1080),
        "2K": (2048, 1080),
        "4K": (3840, 2160),
    }
    if settings.resolution == "Personalizzata":
        return max(2, settings.custom_width), max(2, settings.custom_height)
    return presets.get(settings.resolution, (1920, 1080))


def prepare_export_frames(project_root: Path, frames: list, temp_dir: Path, width: int, height: int) -> list[Path]:
    temp_dir.mkdir(parents=True, exist_ok=True)
    prepared = []
    for index, frame in enumerate(frames):
        relative = frame.correction or frame.original
        source = project_root / relative
        destination = temp_dir / f"frame_{index:06d}.jpg"
        with Image.open(source) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
            image = ImageOps.contain(image, (width, height), method=Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", (width, height), "#000000")
            canvas.paste(image, ((width - image.width) // 2, (height - image.height) // 2))
            canvas.save(destination, "JPEG", quality=95)
        prepared.append(destination)
    return prepared


def build_export_command(
    prepared_frames: list[Path],
    frame_durations: list[float],
    destination: Path,
    settings: ExportSettings,
    project_root: Path | None = None,
    audio_tracks: list | None = None,
) -> list[str]:
    executable = shutil.which("ffmpeg")
    if executable is None:
        raise RuntimeError("FFmpeg non disponibile")

    width, height = resolution_for(settings)
    concat_file = destination.parent / "frames.concat.txt"
    lines = []
    for frame, duration in zip(prepared_frames, frame_durations):
        safe_path = str(frame).replace("'", "\\'")
        lines.append(f"file '{safe_path}'")
        lines.append(f"duration {max(0.01, duration)}")
    if prepared_frames:
        lines.append(f"file '{str(prepared_frames[-1]).replace(chr(39), chr(92)+chr(39))}'")
    concat_file.write_text("\n".join(lines), encoding="utf-8")

    command = [executable, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_file), "-vf", f"fps={settings.fps},format=yuv420p", "-r", str(settings.fps), "-progress", "pipe:1"]

    if settings.include_audio and project_root is not None and audio_tracks:
        audio_inputs = []
        filters = []
        for index, track in enumerate(audio_tracks):
            audio_path = project_root / track.file
            if not audio_path.exists():
                continue
            input_index = index + 1
            audio_inputs += ["-i", str(audio_path)]
            delay = int(max(0.0, track.offset_seconds) * 1000)
            filters.append(f"[{input_index}:a]volume={track.volume},adelay={delay}:all=1,atrim=start={track.trim_start}[a{index}]")
        if audio_inputs:
            command[3:3] = []
            command += audio_inputs
            amix_inputs = "".join(f"[a{index}]" for index in range(len(filters)))
            filters.append(f"{amix_inputs}amix=inputs={len(filters)}:duration=longest[aout]")
            command += ["-filter_complex", ";".join(filters), "-map", "0:v", "-map", "[aout]"]

    if settings.format == "GIF":
        command += [str(destination)]
        return command

    codec_map = available_codecs()
    encoder = codec_map.get(settings.codec, "libx264")
    if settings.format == "MOV" and settings.codec == "ProRes":
        command += ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"]
    else:
        command += ["-c:v", encoder]
        if settings.bitrate_kbps > 0:
            command += ["-b:v", f"{settings.bitrate_kbps}k"]
        else:
            command += ["-crf", str(settings.quality)]

    if settings.format == "AVI":
        command += ["-c:a", "pcm_s16le"]
    elif settings.format in {"MP4", "MOV"}:
        command += ["-c:a", "aac", "-b:a", "192k"]

    command += [str(destination)]
    return command
