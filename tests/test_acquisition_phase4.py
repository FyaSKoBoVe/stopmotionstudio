from pathlib import Path

from PIL import Image

from stopmotionstudio.core.project import ProjectManager


def test_remove_last_frame_removes_files(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Test")

    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "blue").save(source)
    manager.import_images([source])

    original = manager.root / manager.data.frames[0].original
    preview = manager.root / manager.data.frames[0].preview
    assert original.exists()
    assert preview.exists()

    removed = manager.remove_last_frame()

    assert removed is not None
    assert manager.data.frames == []
    assert not original.exists()
    assert not preview.exists()
    assert manager.dirty


def test_acquisition_counter_matches_project_frames(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Test")
    sources = []
    for index in range(3):
        source = tmp_path / f"frame_{index}.png"
        Image.new("RGB", (64, 64), "green").save(source)
        sources.append(source)

    frames = manager.import_images(sources)
    assert len(frames) == 3
    assert len(manager.data.frames) == 3
    assert manager.duration_seconds() == 3 / 12
