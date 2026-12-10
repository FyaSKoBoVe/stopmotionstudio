"""FFmpeg-based sequence export."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import math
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
        width, height = max(2, settings.custom_width), max(2, settings.custom_height)
    else:
        width, height = presets.get(settings.resolution, (1920, 1080))

    if settings.aspect_ratio == "4:3":
        return round(height * 4 / 3), height
    if settings.aspect_ratio == "1:1":
        return min(width, height), min(width, height)
    return width, height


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


def prepare_scene_transitions(
    prepared_frames: list[Path],
    frames: list,
    scenes: list,
    temp_dir: Path,
    fps: int,
) -> tuple[list[Path], list[float]]:
    if len(prepared_frames) != len(frames):
        raise ValueError("Il numero di fotogrammi preparati non corrisponde al progetto")

    scene_by_id = {scene.id: scene for scene in scenes}
    frame_durations = [
        max(0.01, float(frame.duration)) / max(1, fps)
        for frame in frames
    ]
    transitions: dict[int, tuple[str, float]] = {}
    temp_dir.mkdir(parents=True, exist_ok=True)

    for index, frame in enumerate(frames[:-1]):
        if index + 1 >= len(frames):
            continue

        scene_id = getattr(frame, "scene_id", None)
        next_scene_id = getattr(frames[index + 1], "scene_id", None)
        scene = scene_by_id.get(scene_id)
        if scene is None or next_scene_id is None or next_scene_id == scene_id:
            continue

        transition_type = scene.transition_type
        duration = float(scene.transition_duration)
        if transition_type == "none" or duration <= 0:
            continue
        if transition_type not in {"crossfade", "fade_black", "wipe"}:
            raise ValueError(f"Tipo di transizione non supportato: {transition_type}")
        if not math.isfinite(duration):
            raise ValueError("La durata della transizione deve essere finita")

        left_start = index
        while left_start > 0 and getattr(frames[left_start - 1], "scene_id", None) == scene_id:
            left_start -= 1
        right_end = index + 1
        while (
            right_end + 1 < len(frames)
            and getattr(frames[right_end + 1], "scene_id", None) == next_scene_id
        ):
            right_end += 1
        left_indices = range(index, left_start - 1, -1)
        right_indices = range(index + 1, right_end + 1)

        def available_duration(indices: range) -> float:
            return sum(max(0.0, frame_durations[item] - 0.01) for item in indices)

        if not scene.transition_extends_duration:
            half_duration = duration / 2
            available_outgoing = available_duration(left_indices)
            available_incoming = available_duration(right_indices)
            if half_duration > min(available_outgoing, available_incoming) + 1e-9:
                raise ValueError(
                    f"La transizione dopo «{scene.name}» dura {duration:.2f} s, "
                    "ma le scene adiacenti non hanno abbastanza durata per sovrapporla."
                )

            def consume_duration(indices: range, amount: float) -> None:
                remaining = amount
                for item in indices:
                    taken = min(remaining, max(0.0, frame_durations[item] - 0.01))
                    frame_durations[item] -= taken
                    remaining -= taken
                    if remaining <= 1e-9:
                        return

            consume_duration(left_indices, half_duration)
            consume_duration(right_indices, half_duration)
        transitions[index] = (transition_type, duration)

    output_frames: list[Path] = []
    output_durations: list[float] = []
    for index, (frame, prepared) in enumerate(zip(frames, prepared_frames)):
        output_frames.append(prepared)
        output_durations.append(frame_durations[index])
        transition = transitions.get(index)
        if transition is None:
            continue
        transition_type, duration = transition
        frame_count = max(1, round(duration * max(1, fps)))
        frame_duration = duration / frame_count
        with Image.open(prepared) as outgoing_source, Image.open(prepared_frames[index + 1]) as incoming_source:
            outgoing = outgoing_source.convert("RGB")
            incoming = incoming_source.convert("RGB")
        if outgoing.size != incoming.size:
            raise ValueError("I fotogrammi della transizione devono avere la stessa risoluzione")

        for transition_index in range(1, frame_count + 1):
            progress = transition_index / frame_count
            if transition_type == "crossfade":
                transition_frame = Image.blend(outgoing, incoming, progress)
            elif transition_type == "fade_black":
                if progress < 0.5:
                    transition_frame = Image.blend(outgoing, Image.new("RGB", outgoing.size, "black"), progress * 2)
                else:
                    transition_frame = Image.blend(
                        Image.new("RGB", incoming.size, "black"),
                        incoming,
                        (progress - 0.5) * 2,
                    )
            else:
                transition_frame = outgoing.copy()
                reveal_width = round(incoming.width * progress)
                if reveal_width:
                    transition_frame.paste(
                        incoming.crop((0, 0, reveal_width, incoming.height)),
                        (0, 0),
                    )

            transition_path = temp_dir / f"transition_{index:06d}_{transition_index:04d}.jpg"
            transition_frame.save(transition_path, "JPEG", quality=95)
            output_frames.append(transition_path)
            output_durations.append(frame_duration)

    return output_frames, output_durations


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

    command = [
        executable,
        "-nostdin",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_file),
    ]

    filters = []

    if settings.aspect_ratio == "16:9":
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
    elif settings.aspect_ratio == "4:3":
        target_height = round(width * 3 / 4)
        filters.append(f"crop={width}:{target_height}:({width}-iw)/2:(ih-{target_height})/2")
    elif settings.aspect_ratio == "1:1":
        filters.append(f"crop={height}:{height}:({width}-{height})/2:(ih-{height})/2")

    filters.append(f"fps={settings.fps},format=yuv420p")

    audio_filters = []
    audio_input_count = 0
    if (
        settings.format != "GIF"
        and settings.include_audio
        and project_root is not None
        and audio_tracks
    ):
        for track in audio_tracks:
            audio_path = project_root / track.file
            if not audio_path.exists():
                continue
            audio_input_count += 1
            input_index = audio_input_count
            command.extend(["-i", str(audio_path)])
            delay = int(max(0.0, track.offset_seconds) * 1000)
            trim_start = max(0.0, track.trim_start)
            trim_end = max(0.0, track.trim_end)

            source_duration = None
            try:
                probe = subprocess.run(
                    [shutil.which("ffprobe") or "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    check=False,
                )
                source_duration = float(probe.stdout.strip()) if probe.returncode == 0 else None
            except (OSError, ValueError, subprocess.TimeoutExpired):
                source_duration = None

            chain = f"[{input_index}:a]atrim=start={trim_start}"
            if source_duration is not None:
                end = max(trim_start, source_duration - trim_end)
                chain += f",atrim=end={end}"
            elif trim_end > 0:
                chain += f",atrim=end={trim_end}:start={trim_start}"
            chain += f",asetpts=PTS-STARTPTS,volume={track.volume},adelay={delay}:all=1"
            if track.fade_in > 0:
                chain += f",afade=t=in:st=0:d={track.fade_in}"
            if track.fade_out > 0:
                fade_start = 0.0
                if source_duration is not None:
                    fade_start = max(0.0, source_duration - trim_start - trim_end - track.fade_out)
                chain += f",afade=t=out:st={fade_start}:d={track.fade_out}"
            output_label = f"a{len(audio_filters)}"
            audio_filters.append(chain + f"[{output_label}]")

    video_filters = ",".join(filters)
    if audio_filters:
        amix_inputs = "".join(f"[a{index}]" for index in range(len(audio_filters)))
        audio_filters.append(f"{amix_inputs}amix=inputs={len(audio_filters)}:duration=longest[aout]")
        filter_complex = f"[0:v]{video_filters}[vout];" + ";".join(audio_filters)
        command += ["-filter_complex", filter_complex, "-map", "[vout]", "-map", "[aout]", "-r", str(settings.fps), "-progress", "pipe:1"]
    else:
        command += ["-vf", video_filters, "-map", "0:v", "-r", str(settings.fps), "-progress", "pipe:1"]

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
