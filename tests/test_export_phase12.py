from pathlib import Path

from PIL import Image

from stopmotionstudio.core.export import (
    ExportSettings,
    build_export_command,
    prepare_export_frames,
    resolution_for,
)
from stopmotionstudio.core.project import Frame, ProjectManager


def test_resolution_presets_and_custom():
    assert resolution_for(ExportSettings(resolution="720p")) == (1280, 720)
    assert resolution_for(ExportSettings(resolution="4K")) == (3840, 2160)
    assert resolution_for(ExportSettings(resolution="Personalizzata", custom_width=800, custom_height=600)) == (800, 600)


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
