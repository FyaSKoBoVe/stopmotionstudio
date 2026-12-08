from pathlib import Path

from PIL import Image

from stopmotionstudio.core.project import ProjectManager


def test_create_save_open_and_import(tmp_path):
    project_folder = tmp_path / "sequenza"
    manager = ProjectManager()
    manager.create(project_folder, "Sequenza test")

    source = tmp_path / "fotogramma.png"
    Image.new("RGB", (320, 180), "#336699").save(source)

    frames = manager.import_images([source])
    assert len(frames) == 1
    assert (project_folder / "originals").is_dir()
    assert (project_folder / "previews").is_dir()
    assert (project_folder / "audio").is_dir()
    assert (project_folder / "temp").is_dir()
    assert (project_folder / "exports").is_dir()

    saved = manager.save()
    assert saved.exists()

    reopened = ProjectManager()
    reopened.open(saved)
    assert reopened.data.name == "Sequenza test"
    assert reopened.data.frames == manager.data.frames
    assert reopened.duration_seconds() == 1 / 12


def test_autosave_and_recovery(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "recupero", "Recupero")

    source = tmp_path / "frame.jpg"
    Image.new("RGB", (100, 100), "red").save(source)
    manager.import_images([source])

    autosave = manager.autosave()
    assert autosave.exists()

    recovered = ProjectManager()
    recovered.open(manager.project_file)
    assert recovered.recover()
    assert len(recovered.data.frames) == 1
    assert recovered.dirty


def test_saved_project_does_not_offer_recovery_for_matching_autosave(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "salvato", "Salvato")

    autosave = manager.root / "temp" / "autosave.json"
    autosave.write_text(manager.project_file.read_text(encoding="utf-8"), encoding="utf-8")

    assert manager.recovery_file() is None


def test_save_removes_pending_autosave(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "salvataggio", "Salvataggio")
    manager.data.name = "Modificato"
    manager.dirty = True
    autosave = manager.autosave()
    assert autosave.exists()

    manager.save()

    assert not autosave.exists()
    assert manager.recovery_file() is None


def test_clean_autosave_timer_does_not_create_recovery_file(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "pulito", "Pulito")

    autosave = manager.autosave()

    assert not autosave.exists()
