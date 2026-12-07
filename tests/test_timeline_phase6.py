from PIL import Image

from stopmotionstudio.core.history import ProjectHistory
from stopmotionstudio.core.project import Frame, ProjectManager


def test_move_duplicate_and_duration(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Timeline test")

    sources = []
    for index in range(3):
        source = tmp_path / f"frame_{index}.png"
        Image.new("RGB", (64, 64), "blue").save(source)
        sources.append(source)
    manager.import_images(sources)

    manager.move_frames([2], 0)
    assert manager.data.frames[0].id == "frame_000003"

    manager.duplicate_frames([0])
    assert len(manager.data.frames) == 4

    manager.data.frames[0].duration = 2.5
    assert manager.data.frames[0].duration == 2.5


def test_history_undo_and_redo():
    history = ProjectHistory()
    initial = [Frame("a", "a.jpg", "a-preview.jpg")]
    modified = [Frame("b", "b.jpg", "b-preview.jpg")]

    history.push(initial)
    restored = history.undo(modified)
    assert restored == initial

    restored_again = history.redo(initial)
    assert restored_again == modified
