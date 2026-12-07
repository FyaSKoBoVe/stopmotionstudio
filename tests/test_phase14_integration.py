from PIL import Image

from stopmotionstudio.core.export import ExportSettings, prepare_export_frames
from stopmotionstudio.core.flicker import analyze_flicker
from stopmotionstudio.core.history import ProjectHistory
from stopmotionstudio.core.project import ProjectManager


def test_project_round_trip_with_frame_edits(tmp_path):
    manager = ProjectManager()
    project = tmp_path / "integration"
    manager.create(project, "Integration")

    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "green").save(source)
    frames = manager.import_images([source])
    frames[0].duration = 2.0
    frames[0].edit_settings = {"brightness": 1.2}
    manager.save()

    reopened = ProjectManager()
    reopened.open(manager.project_file)

    assert reopened.data.frames[0].duration == 2.0
    assert reopened.data.frames[0].edit_settings["brightness"] == 1.2


def test_history_and_export_preparation(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Export")
    source = tmp_path / "frame.png"
    Image.new("RGB", (320, 180), "blue").save(source)
    manager.import_images([source])

    history = ProjectHistory()
    before = list(manager.data.frames)
    history.push(before)
    manager.move_frames([0], 0)

    prepared = prepare_export_frames(
        manager.root,
        manager.data.frames,
        manager.root / "temp" / "export_frames",
        640,
        360,
    )
    assert len(prepared) == 1
    assert prepared[0].exists()


def test_flicker_analysis_artificial_sequence(tmp_path):
    paths = []
    for index, luminance in enumerate((100, 101, 160, 102)):
        path = tmp_path / f"frame_{index}.png"
        Image.new("RGB", (32, 32), (luminance, luminance, luminance)).save(path)
        paths.append(path)

    result = analyze_flicker(paths, threshold=30.0)
    assert 2 in result.suspicious_indices
