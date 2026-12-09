from pathlib import Path

from PIL import Image
import numpy as np
import soundfile as sf
import subprocess

from stopmotionstudio.core.export import (
    ExportSettings,
    build_export_command,
    prepare_export_frames,
    resolution_for,
)
from stopmotionstudio.core.project import AudioTrack, Frame, ProjectManager


def test_resolution_presets_and_custom():
    assert resolution_for(ExportSettings(resolution="720p")) == (1280, 720)
    assert resolution_for(ExportSettings(resolution="4K")) == (3840, 2160)
    assert resolution_for(ExportSettings(resolution="Personalizzata", custom_width=800, custom_height=600)) == (800, 600)
    assert resolution_for(ExportSettings(resolution="1080p", aspect_ratio="4:3")) == (1440, 1080)
    assert resolution_for(ExportSettings(resolution="1080p", aspect_ratio="1:1")) == (1080, 1080)


def test_prepare_and_build_ffmpeg_command(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Export test")
    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "blue").save(source)
    manager.import_images([source])

    prepared = prepare_export_frames(
        manager.root,
        manager.data.frames,
        manager.root / "temp" / "export_frames",
        1280,
        720,
    )
    assert len(prepared) == 1
    assert prepared[0].exists()

    destination = manager.root / "exports" / "test.mp4"
    settings = ExportSettings(format="MP4", codec="H.264", fps=12)
    command = build_export_command(prepared, [1 / 12], destination, settings)

    assert command[0].endswith("ffmpeg")
    assert "-c:v" in command
    assert str(destination) in command


def test_ffmpeg_export_with_audio(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Export audio")

    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "purple").save(source)
    manager.import_images([source])

    tone = manager.root / "audio" / "tone.wav"
    sf.write(str(tone), np.zeros(44100, dtype="float32"), 44100)
    manager.data.audio_tracks = [
        AudioTrack("audio_000001", "tone.wav", "audio/tone.wav", fade_in=0.1, fade_out=0.1)
    ]

    prepared = prepare_export_frames(manager.root, manager.data.frames, manager.root / "temp" / "export_frames", 320, 180)
    destination = manager.root / "exports" / "with_audio.mp4"
    settings = ExportSettings(format="MP4", codec="H.264", resolution="Personalizzata", custom_width=320, custom_height=180, fps=12)
    command = build_export_command(prepared, [1 / 12], destination, settings, manager.root, manager.data.audio_tracks)

    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert destination.exists() and destination.stat().st_size > 0


def test_gif_export_ignores_unsupported_project_audio(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "GIF export")
    source = tmp_path / "frame.png"
    Image.new("RGB", (160, 90), "orange").save(source)
    manager.import_images([source])

    tone = manager.root / "audio" / "tone.wav"
    sf.write(str(tone), np.zeros(44100, dtype="float32"), 44100)
    manager.data.audio_tracks = [
        AudioTrack("audio_000001", "tone.wav", "audio/tone.wav")
    ]

    prepared = prepare_export_frames(
        manager.root,
        manager.data.frames,
        manager.root / "temp" / "gif_frames",
        160,
        90,
    )
    destination = manager.root / "exports" / "without_audio.gif"
    settings = ExportSettings(
        format="GIF",
        resolution="Personalizzata",
        custom_width=160,
        custom_height=90,
        fps=12,
    )
    command = build_export_command(
        prepared,
        [1 / 12],
        destination,
        settings,
        manager.root,
        manager.data.audio_tracks,
    )

    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert destination.exists() and destination.stat().st_size > 0
    assert "-filter_complex" not in command


def test_ffmpeg_export_with_43_and_square_aspect_ratios(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Aspect ratio export")
    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "purple").save(source)
    manager.import_images([source])

    for aspect_ratio, expected_size in (("4:3", (240, 180)), ("1:1", (180, 180))):
        settings = ExportSettings(
            format="MP4",
            resolution="Personalizzata",
            custom_width=320,
            custom_height=180,
            fps=12,
            aspect_ratio=aspect_ratio,
        )
        width, height = resolution_for(settings)
        prepared = prepare_export_frames(
            manager.root,
            manager.data.frames,
            manager.root / "temp" / f"frames_{aspect_ratio.replace(':', '')}",
            width,
            height,
        )
        destination = manager.root / "exports" / f"aspect_{aspect_ratio.replace(':', '')}.mp4"
        command = build_export_command(
            prepared,
            [1 / 12],
            destination,
            settings,
        )
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)

        assert (width, height) == expected_size
        assert result.returncode == 0, result.stderr
        assert destination.exists() and destination.stat().st_size > 0
