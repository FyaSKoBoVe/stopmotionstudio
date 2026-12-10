from pathlib import Path

from PIL import Image
import numpy as np
import pytest
import soundfile as sf
import subprocess

from stopmotionstudio.core.export import (
    ExportSettings,
    build_export_command,
    prepare_export_frames,
    prepare_scene_transitions,
    resolution_for,
)
from stopmotionstudio.core.project import AudioTrack, Frame, ProjectManager, Scene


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


def test_ffmpeg_export_mixes_overlapping_audio_tracks(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Mix audio tracks")

    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "purple").save(source)
    manager.import_images([source])

    manager.data.audio_tracks = []
    for index, frequency in enumerate((220, 440), start=1):
        tone = manager.root / "audio" / f"tone_{index}.wav"
        samples = np.sin(
            np.linspace(0, 2 * np.pi * frequency, 44100, dtype=np.float32)
        )
        sf.write(str(tone), samples, 44100)
        manager.data.audio_tracks.append(
            AudioTrack(
                f"audio_{index:06d}",
                tone.name,
                str(tone.relative_to(manager.root)),
                volume=0.5,
            )
        )

    prepared = prepare_export_frames(
        manager.root,
        manager.data.frames,
        manager.root / "temp" / "export_frames",
        320,
        180,
    )
    destination = manager.root / "exports" / "mixed_audio.mp4"
    settings = ExportSettings(
        format="MP4",
        resolution="Personalizzata",
        custom_width=320,
        custom_height=180,
        fps=12,
    )
    command = build_export_command(
        prepared,
        [1.0],
        destination,
        settings,
        manager.root,
        manager.data.audio_tracks,
    )

    assert "amix=inputs=2:duration=longest" in command[command.index("-filter_complex") + 1]
    assert command[command.index("-filter_complex") + 1].count("volume=0.5") == 2
    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a",
            "-show_entries",
            "stream=codec_type",
            "-of",
            "csv=p=0",
            str(destination),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert probe.stdout.strip() == "audio"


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


def test_prepare_scene_transitions_generates_all_supported_effects(tmp_path):
    frames = [
        Frame("frame_1", "one.png", "one.png", duration=2.0, scene_id="scene_1"),
        Frame("frame_2", "two.png", "two.png", duration=2.0, scene_id="scene_2"),
    ]
    prepared = []
    for name, color in (("one.jpg", "red"), ("two.jpg", "blue")):
        path = tmp_path / name
        Image.new("RGB", (16, 8), color).save(path)
        prepared.append(path)

    for transition_type in ("crossfade", "fade_black", "wipe"):
        output_frames, durations = prepare_scene_transitions(
            prepared,
            frames,
            [
                Scene("scene_1", "Scena 1", transition_type, 0.5),
                Scene("scene_2", "Scena 2"),
            ],
            tmp_path / transition_type,
            fps=4,
        )

        assert len(output_frames) == 4
        assert len(durations) == 4
        assert durations == pytest.approx([0.25, 0.25, 0.25, 0.25])
        assert sum(durations) == pytest.approx(sum(frame.duration / 4 for frame in frames))
        assert all(path.exists() for path in output_frames[1:3])


def test_scene_transition_fails_if_adjacent_scenes_are_too_short(tmp_path):
    frames = [
        Frame("frame_1", "one.png", "one.png", scene_id="scene_1"),
        Frame("frame_2", "two.png", "two.png", scene_id="scene_2"),
    ]
    prepared = []
    for name in ("one.jpg", "two.jpg"):
        path = tmp_path / name
        Image.new("RGB", (16, 8), "red").save(path)
        prepared.append(path)

    with pytest.raises(ValueError, match="non hanno abbastanza durata"):
        prepare_scene_transitions(
            prepared,
            frames,
            [
                Scene("scene_1", "Scena 1", "crossfade", 0.5),
                Scene("scene_2", "Scena 2"),
            ],
            tmp_path / "short-transition",
            fps=12,
        )


def test_extended_scene_transition_adds_duration_without_consuming_scene_frames(tmp_path):
    frames = [
        Frame("frame_1", "one.png", "one.png", duration=2.0, scene_id="scene_1"),
        Frame("frame_2", "two.png", "two.png", duration=2.0, scene_id="scene_2"),
    ]
    prepared = []
    for name in ("one.jpg", "two.jpg"):
        path = tmp_path / name
        Image.new("RGB", (16, 8), "red").save(path)
        prepared.append(path)

    output_frames, durations = prepare_scene_transitions(
        prepared,
        frames,
        [
            Scene("scene_1", "Scena 1", "crossfade", 0.5, True),
            Scene("scene_2", "Scena 2"),
        ],
        tmp_path / "extended-transition",
        fps=4,
    )

    assert len(output_frames) == 4
    assert durations == pytest.approx([0.5, 0.25, 0.25, 0.5])
    assert sum(durations) == pytest.approx(1.5)


def test_ffmpeg_export_renders_scene_transition_without_extending_duration(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "transition-export", "Transition export")
    source_paths = []
    for index, color in enumerate(("red", "blue")):
        source = tmp_path / f"source_{index}.png"
        Image.new("RGB", (32, 18), color).save(source)
        source_paths.append(source)
    frames = manager.import_images(source_paths)
    for frame in frames:
        frame.duration = 4.0
    frames[0].scene_id = "scene_1"
    frames[1].scene_id = "scene_2"
    manager.data.scenes = [
        Scene("scene_1", "Scena 1", "crossfade", 0.5),
        Scene("scene_2", "Scena 2"),
    ]

    settings = ExportSettings(
        format="MP4",
        resolution="Personalizzata",
        custom_width=32,
        custom_height=18,
        fps=4,
    )
    prepared = prepare_export_frames(
        manager.root,
        frames,
        manager.root / "temp" / "prepared",
        32,
        18,
    )
    prepared, durations = prepare_scene_transitions(
        prepared,
        frames,
        manager.data.scenes,
        manager.root / "temp" / "transitions",
        settings.fps,
    )
    destination = manager.root / "exports" / "transition.mp4"
    command = build_export_command(prepared, durations, destination, settings)

    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(destination),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert float(probe.stdout.strip()) == pytest.approx(2.0, abs=0.3)


def test_ffmpeg_export_extends_video_duration_when_transition_is_configured(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "extended-transition-export", "Extended transition export")
    source_paths = []
    for index, color in enumerate(("red", "blue")):
        source = tmp_path / f"extended_source_{index}.png"
        Image.new("RGB", (32, 18), color).save(source)
        source_paths.append(source)
    frames = manager.import_images(source_paths)
    for frame in frames:
        frame.duration = 4.0
    frames[0].scene_id = "scene_1"
    frames[1].scene_id = "scene_2"
    manager.data.scenes = [
        Scene("scene_1", "Scena 1", "crossfade", 0.5, True),
        Scene("scene_2", "Scena 2"),
    ]

    settings = ExportSettings(
        format="MP4",
        resolution="Personalizzata",
        custom_width=32,
        custom_height=18,
        fps=4,
    )
    prepared = prepare_export_frames(
        manager.root,
        frames,
        manager.root / "temp" / "prepared",
        32,
        18,
    )
    prepared, durations = prepare_scene_transitions(
        prepared,
        frames,
        manager.data.scenes,
        manager.root / "temp" / "transitions",
        settings.fps,
    )
    destination = manager.root / "exports" / "extended-transition.mp4"
    command = build_export_command(prepared, durations, destination, settings)

    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(destination),
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert float(probe.stdout.strip()) == pytest.approx(2.5, abs=0.3)


def test_scene_assignments_and_transition_round_trip(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "scenes", "Scene project")
    manager.data.frames = [
        Frame("frame_1", "one.jpg", "one-preview.jpg", scene_id="scene_1"),
        Frame("frame_2", "two.jpg", "two-preview.jpg", scene_id="scene_2"),
    ]
    manager.data.scenes = [
        Scene("scene_1", "Scena 1", "wipe", 0.75, True),
        Scene("scene_2", "Scena 2"),
    ]
    project_file = manager.save()

    reopened = ProjectManager()
    reopened.open(project_file)

    assert [scene.transition_type for scene in reopened.data.scenes] == ["wipe", "none"]
    assert [scene.transition_extends_duration for scene in reopened.data.scenes] == [True, False]
    assert [frame.scene_id for frame in reopened.data.frames] == ["scene_1", "scene_2"]


def test_prepare_scene_transitions_requires_matching_frame_counts(tmp_path):
    with pytest.raises(ValueError, match="numero di fotogrammi"):
        prepare_scene_transitions([], [Frame("frame_1", "one.jpg", "one.jpg")], [], tmp_path, 12)
