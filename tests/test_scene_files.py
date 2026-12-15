import zipfile

from PIL import Image

from stopmotionstudio.core.project import Frame, ProjectManager, Scene


def test_scene_file_is_self_contained_and_can_be_imported_at_an_index(tmp_path):
    source_project = ProjectManager()
    source_project.create(tmp_path / "source", "Sorgente")
    image_path = tmp_path / "frame.png"
    Image.new("RGB", (96, 54), "#336699").save(image_path)
    frames = source_project.import_images([image_path])
    scene = Scene("scene_001", "Inizio", color="#335577")
    frames[0].scene_id = scene.id
    source_project.data.scenes.append(scene)

    scene_file = source_project.export_scene(scene.id, tmp_path / "inizio.stopmotion-scene")
    with zipfile.ZipFile(scene_file) as archive:
        assert "scene.json" in archive.namelist()
        assert any(name.startswith("assets/") for name in archive.namelist())

    target_project = ProjectManager()
    target_project.create(tmp_path / "target", "Destinazione")
    existing = target_project.import_images([image_path])[0]
    imported_scene = target_project.import_scene(scene_file, insert_index=0)

    assert [frame.scene_id for frame in target_project.data.frames] == [
        imported_scene.id,
        existing.scene_id,
    ]
    assert imported_scene.name == scene.name
    imported_frame = target_project.data.frames[0]
    assert imported_frame.original != frames[0].original
    assert (target_project.root / imported_frame.original).is_file()
    assert (target_project.root / imported_frame.preview).is_file()


def test_import_images_inserts_after_requested_index_and_assigns_scene(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Inserimento")
    paths = []
    for index in range(3):
        path = tmp_path / f"source-{index}.png"
        Image.new("RGB", (32, 24), (index * 50, 20, 100)).save(path)
        paths.append(path)
    existing = manager.import_images(paths[:2])
    scene = Scene("scene_001", "Apertura")
    manager.data.scenes.append(scene)
    for frame in existing:
        frame.scene_id = scene.id

    inserted = manager.import_images(
        [paths[2]],
        insert_index=1,
        scene_id=scene.id,
    )

    assert manager.data.frames[1] == inserted[0]
    assert inserted[0].scene_id == scene.id
    assert [frame.id for frame in manager.data.frames] == [
        existing[0].id,
        inserted[0].id,
        existing[1].id,
    ]
