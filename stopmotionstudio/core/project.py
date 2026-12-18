"""Project and frame data management for StopMotion Studio."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import json
import shutil
import zipfile
from dataclasses import dataclass
from copy import deepcopy
from typing import Iterable

from PIL import Image, ImageOps


PROJECT_FILE = "project.stopmotion.json"
SUBDIRECTORIES = ("originals", "previews", "audio", "temp", "exports", "corrections")
SUPPORTED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
SCENE_FILE_FORMAT = "stopmotionstudio-scene"
SCENE_FILE_VERSION = 1


@dataclass
class Frame:
    id: str
    original: str
    preview: str
    duration: float = 1.0
    correction: str | None = None
    motion_points: list[list[float]] = field(default_factory=list)
    edit_settings: dict = field(default_factory=dict)
    scene_id: str | None = None


@dataclass
class Scene:
    id: str
    name: str
    transition_type: str = "none"
    transition_duration: float = 0.5
    transition_extends_duration: bool = False
    color: str = "#456b8a"


@dataclass
class AudioTrack:
    id: str
    name: str
    file: str
    offset_seconds: float = 0.0
    trim_start: float = 0.0
    trim_end: float = 0.0
    volume: float = 1.0
    fade_in: float = 0.0
    fade_out: float = 0.0


@dataclass
class ProjectData:
    name: str = "Animazione senza titolo"
    fps: int = 12
    width: int = 1920
    height: int = 1080
    loop_preview: bool = False
    motion_paths: dict[str, list[list[float]]] = field(default_factory=dict)
    motion_tracks: list[dict] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    audio_tracks: list[AudioTrack] = field(default_factory=list)
    frames: list[Frame] = field(default_factory=list)


class ProjectManager:
    """Manages project folders, image import, persistence and thumbnails."""

    def __init__(self) -> None:
        self.root: Path | None = None
        self.project_file: Path | None = None
        self.data = ProjectData()
        self.dirty = False

    def create(self, root: Path, name: str = "Animazione senza titolo") -> None:
        root = root.expanduser().resolve()
        root.mkdir(parents=True, exist_ok=True)
        self._create_structure(root)
        self.root = root
        self.project_file = root / PROJECT_FILE
        self.data = ProjectData(name=name)
        self.dirty = True
        self.save()

    def open(self, project_file: Path) -> None:
        project_file = project_file.expanduser().resolve()
        payload = json.loads(project_file.read_text(encoding="utf-8"))
        frames = [Frame(**frame) for frame in payload.pop("frames", [])]
        scenes = [Scene(**scene) for scene in payload.pop("scenes", [])]
        audio_tracks = [AudioTrack(**track) for track in payload.pop("audio_tracks", [])]
        self.data = ProjectData(**payload, frames=frames, scenes=scenes, audio_tracks=audio_tracks)
        self.root = project_file.parent
        self.project_file = project_file
        self.dirty = False

    def save(self, project_file: Path | None = None) -> Path:
        if project_file is not None:
            project_file = project_file.expanduser().resolve()
            if project_file.suffix != ".json":
                project_file = project_file.with_suffix(".json")
            if project_file.parent != self.root:
                self.root = project_file.parent
                self.project_file = project_file
                self._create_structure(self.root)
            else:
                self.project_file = project_file
        if self.root is None:
            raise ValueError("Nessun progetto aperto")
        if self.project_file is None:
            self.project_file = self.root / PROJECT_FILE

        payload = asdict(self.data)
        temporary = self.project_file.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.project_file)
        self.discard_recovery()
        self.dirty = False
        return self.project_file

    def save_as(self, folder: Path, name: str) -> Path:
        folder = folder.expanduser().resolve()
        folder.mkdir(parents=True, exist_ok=True)
        self._create_structure(folder)

        old_root = self.root
        if old_root is not None and old_root != folder:
            self._copy_project_assets(old_root, folder)

        self.root = folder
        self.data.name = name
        self.project_file = folder / PROJECT_FILE
        return self.save()

    def import_images(
        self,
        paths: Iterable[Path],
        insert_index: int | None = None,
        scene_id: str | None = None,
    ) -> list[Frame]:
        if self.root is None:
            raise ValueError("Creare o aprire un progetto prima di importare immagini")

        originals = self.root / "originals"
        previews = self.root / "previews"
        imported: list[Frame] = []
        index = 1
        existing_ids = {frame.id for frame in self.data.frames}
        if scene_id is not None and not any(scene.id == scene_id for scene in self.data.scenes):
            raise ValueError("La scena di destinazione non esiste")

        for source in paths:
            source = source.expanduser().resolve()
            if source.suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
                continue

            while (
                (originals / f"frame_{index:06d}{source.suffix.lower()}").exists()
                or (previews / f"frame_{index:06d}.jpg").exists()
                or (self.root / "corrections" / f"frame_{index:06d}.jpg").exists()
                or f"frame_{index:06d}" in existing_ids
            ):
                index += 1
            destination = originals / f"frame_{index:06d}{source.suffix.lower()}"
            shutil.copy2(source, destination)

            with Image.open(destination) as image:
                image = ImageOps.exif_transpose(image).convert("RGB")
                preview = previews / f"frame_{index:06d}.jpg"
                preview_image = ImageOps.contain(image, (640, 360), method=Image.Resampling.LANCZOS)
                canvas = Image.new("RGB", (640, 360), "#20242a")
                canvas.paste(preview_image, ((640 - preview_image.width) // 2, (360 - preview_image.height) // 2))
                canvas.save(preview, "JPEG", quality=95, subsampling=0)

            frame = Frame(
                id=f"frame_{index:06d}",
                original=destination.relative_to(self.root).as_posix(),
                preview=preview.relative_to(self.root).as_posix(),
                scene_id=scene_id,
            )
            imported.append(frame)
            existing_ids.add(frame.id)
            index += 1

        if insert_index is None:
            insert_index = len(self.data.frames)
        insert_index = max(0, min(insert_index, len(self.data.frames)))
        self.data.frames[insert_index:insert_index] = imported
        if imported:
            self.dirty = True
        return imported

    def export_scene(self, scene_id: str, destination: Path) -> Path:
        if self.root is None:
            raise ValueError("Nessun progetto aperto")
        scene = next((item for item in self.data.scenes if item.id == scene_id), None)
        if scene is None:
            raise ValueError("La scena selezionata non esiste")
        frames = [frame for frame in self.data.frames if frame.scene_id == scene_id]
        if not frames:
            raise ValueError("La scena selezionata non contiene fotogrammi")

        root = self.root.resolve()
        manifest_frames = []
        assets: dict[str, Path] = {}
        for index, frame in enumerate(frames, start=1):
            payload = asdict(frame)
            payload["motion_points"] = self.get_motion_points(frame.id)
            for field_name in ("original", "preview", "correction"):
                relative_path = payload[field_name]
                if relative_path is None:
                    continue
                source = (root / relative_path).resolve()
                if not source.is_relative_to(root):
                    raise ValueError(f"Percorso della risorsa non valido: {relative_path}")
                if not source.is_file():
                    raise FileNotFoundError(str(source))
                archive_path = f"assets/{index:06d}/{field_name}{source.suffix.lower()}"
                payload[field_name] = archive_path
                assets[archive_path] = source
            manifest_frames.append(payload)

        destination = destination.expanduser().resolve()
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(destination.name + ".tmp")
        manifest = {
            "format": SCENE_FILE_FORMAT,
            "version": SCENE_FILE_VERSION,
            "scene": asdict(scene),
            "frames": manifest_frames,
        }
        try:
            with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(
                    "scene.json",
                    json.dumps(manifest, ensure_ascii=False, indent=2),
                )
                for archive_path, source in assets.items():
                    archive.write(source, archive_path)
            temporary.replace(destination)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
        return destination

    def import_scene(self, scene_file: Path, insert_index: int | None = None) -> Scene:
        if self.root is None:
            raise ValueError("Creare o aprire un progetto prima di importare una scena")
        scene_file = scene_file.expanduser().resolve()

        try:
            with zipfile.ZipFile(scene_file, "r") as archive:
                manifest = json.loads(archive.read("scene.json"))
                if not isinstance(manifest, dict):
                    raise ValueError("Il manifesto del file scena non è valido")
                if (
                    manifest.get("format") != SCENE_FILE_FORMAT
                    or manifest.get("version") != SCENE_FILE_VERSION
                ):
                    raise ValueError("Formato o versione del file scena non supportati")
                if not isinstance(manifest.get("scene"), dict) or not isinstance(
                    manifest.get("frames"), list
                ):
                    raise ValueError("Il file scena non contiene dati validi")
                source_scene = Scene(**manifest["scene"])
                source_frames = [Frame(**payload) for payload in manifest["frames"]]
                if not source_frames:
                    raise ValueError("Il file scena non contiene fotogrammi")

                asset_bytes: dict[str, bytes] = {}
                for frame in source_frames:
                    for field_name in ("original", "preview", "correction"):
                        asset_name = getattr(frame, field_name)
                        if field_name != "correction" and (
                            not isinstance(asset_name, str) or not asset_name
                        ):
                            raise ValueError(f"Il fotogramma non contiene {field_name}")
                        if asset_name is None:
                            continue
                        if not isinstance(asset_name, str):
                            raise ValueError(f"Percorso risorsa non valido: {asset_name}")
                        asset_path = Path(asset_name)
                        if (
                            asset_path.is_absolute()
                            or ".." in asset_path.parts
                            or "\\" in asset_name
                            or not asset_name.startswith("assets/")
                        ):
                            raise ValueError(f"Percorso risorsa non valido: {asset_name}")
                        if asset_name not in asset_bytes:
                            asset_bytes[asset_name] = archive.read(asset_name)
        except (KeyError, TypeError, json.JSONDecodeError, zipfile.BadZipFile) as error:
            raise ValueError(f"File scena non valido: {error}") from error

        scene_id = self._next_scene_id()
        imported_scene = deepcopy(source_scene)
        imported_scene.id = scene_id
        new_frames: list[Frame] = []
        created_files: list[Path] = []
        next_asset_index = 1
        existing_frame_ids = {frame.id for frame in self.data.frames}
        root = self.root.resolve()
        try:
            for frame_number, source_frame in enumerate(source_frames, start=1):
                frame = deepcopy(source_frame)
                frame_id = f"{scene_id}_frame_{frame_number:06d}"
                for field_name, directory in (
                    ("original", "originals"),
                    ("preview", "previews"),
                    ("correction", "corrections"),
                ):
                    archive_name = getattr(frame, field_name)
                    if archive_name is None:
                        continue
                    suffix = Path(archive_name).suffix.lower()
                    relative = Path(directory) / f"{scene_id}_{next_asset_index:06d}{suffix}"
                    target = root / relative
                    while target.exists():
                        next_asset_index += 1
                        relative = Path(directory) / f"{scene_id}_{next_asset_index:06d}{suffix}"
                        target = root / relative
                    target.write_bytes(asset_bytes[archive_name])
                    created_files.append(target)
                    setattr(frame, field_name, relative.as_posix())
                    next_asset_index += 1
                while frame_id in existing_frame_ids:
                    frame_id = f"{scene_id}_frame_{frame_number:06d}_{len(existing_frame_ids)}"
                frame.id = frame_id
                existing_frame_ids.add(frame_id)
                frame.scene_id = scene_id
                new_frames.append(frame)
                next_asset_index += 1
        except (OSError, KeyError) as error:
            for path in created_files:
                path.unlink(missing_ok=True)
            if isinstance(error, KeyError):
                raise ValueError(f"Risorsa mancante nel file scena: {error}") from error
            raise

        if insert_index is None:
            insert_index = len(self.data.frames)
        insert_index = max(0, min(insert_index, len(self.data.frames)))
        self.data.frames[insert_index:insert_index] = new_frames
        self.data.scenes.append(imported_scene)
        for frame in new_frames:
            if frame.motion_points:
                self.data.motion_paths[frame.id] = deepcopy(frame.motion_points)
        scene_positions = {
            scene.id: next(
                (index for index, frame in enumerate(self.data.frames) if frame.scene_id == scene.id),
                len(self.data.frames),
            )
            for scene in self.data.scenes
        }
        self.data.scenes.sort(key=lambda scene: scene_positions[scene.id])
        self.dirty = True
        return imported_scene

    def _next_scene_id(self) -> str:
        existing_ids = {scene.id for scene in self.data.scenes}
        number = 1
        while f"scene_{number:03d}" in existing_ids:
            number += 1
        return f"scene_{number:03d}"

    def import_audio(self, source: Path) -> AudioTrack:
        if self.root is None:
            raise ValueError("Creare o aprire un progetto prima di importare audio")
        source = source.expanduser().resolve()
        if not source.exists():
            raise FileNotFoundError(str(source))
        destination = self.root / "audio" / source.name
        destination = destination.resolve()
        counter = 1
        while destination.exists():
            destination = self.root / "audio" / f"{source.stem}_{counter}{source.suffix.lower()}"
            counter += 1
        shutil.copy2(source, destination)
        track = AudioTrack(
            id=f"audio_{len(self.data.audio_tracks) + 1:06d}",
            name=source.name,
            file=destination.relative_to(self.root).as_posix(),
        )
        self.data.audio_tracks.append(track)
        self.dirty = True
        return track

    def remove_audio_track(self, track_id: str) -> AudioTrack | None:
        for index, track in enumerate(self.data.audio_tracks):
            if track.id == track_id:
                removed = self.data.audio_tracks.pop(index)
                path = self.root / track.file if self.root else None
                file_in_use = any(audio_track.file == removed.file for audio_track in self.data.audio_tracks)
                if path is not None and path.exists() and not file_in_use:
                    path.unlink()
                self.dirty = True
                return removed
        return None

    def delete_frame(self, index: int) -> Frame | None:
        if index < 0 or index >= len(self.data.frames):
            return None
        frame = self.data.frames.pop(index)
        if self.root is not None:
            for relative in (frame.original, frame.preview, frame.correction):
                if relative:
                    path = self.root / relative
                    if path.exists():
                        path.unlink()
        self.dirty = True
        return frame

    def remove_last_frame(self) -> Frame | None:
        if not self.data.frames:
            return None
        frame = self.data.frames.pop()
        if self.root is not None:
            for relative in (frame.original, frame.preview, frame.correction):
                if relative:
                    path = self.root / relative
                    if path.exists():
                        path.unlink()
        self.dirty = True
        return frame

    def set_edit_settings(self, frame_id: str, settings: dict) -> None:
        for frame in self.data.frames:
            if frame.id == frame_id:
                frame.edit_settings = dict(settings)
                self.dirty = True
                return

    def set_motion_points(self, frame_id: str, points: list[list[float]]) -> None:
        self.data.motion_paths[frame_id] = [list(point) for point in points]
        for frame in self.data.frames:
            if frame.id == frame_id:
                frame.motion_points = [list(point) for point in points]
                break
        self.dirty = True

    def get_motion_points(self, frame_id: str) -> list[list[float]]:
        stored = self.data.motion_paths.get(frame_id)
        if stored is not None:
            return [list(point) for point in stored]
        for frame in self.data.frames:
            if frame.id == frame_id:
                return [list(point) for point in frame.motion_points]
        return []

    def create_motion_track(self) -> dict:
        if self.root is None:
            raise ValueError("Creare o aprire un progetto prima di aggiungere una traiettoria")
        number = 1
        existing_ids = {track.get("id") for track in self.data.motion_tracks}
        while f"motion_{number:03d}" in existing_ids:
            number += 1
        track = {
            "id": f"motion_{number:03d}",
            "name": f"Traiettoria {number}",
            "points": [],
            "curve": True,
        }
        self.data.motion_tracks.append(track)
        self.dirty = True
        return track

    def update_motion_track(self, track_id: str, **changes) -> None:
        for track in self.data.motion_tracks:
            if track.get("id") == track_id:
                track.update(changes)
                self.dirty = True
                return

    def remove_motion_track(self, track_id: str) -> bool:
        original_count = len(self.data.motion_tracks)
        self.data.motion_tracks = [
            track for track in self.data.motion_tracks if track.get("id") != track_id
        ]
        if len(self.data.motion_tracks) == original_count:
            return False
        self.dirty = True
        return True

    def replace_frames(self, frames: list[Frame]) -> None:
        self.data.frames = frames
        self.dirty = True

    def duplicate_frames(self, indices: list[int]) -> list[Frame]:
        duplicates: list[Frame] = []
        for index in sorted(set(indices)):
            if 0 <= index < len(self.data.frames):
                original = self.data.frames[index]
                frame_index = len(self.data.frames) + len(duplicates) + 1
                duplicate = Frame(
                    id=f"frame_{frame_index:06d}",
                    original=original.original,
                    preview=original.preview,
                    duration=original.duration,
                    correction=original.correction,
                    motion_points=deepcopy(original.motion_points),
                    edit_settings=deepcopy(original.edit_settings),
                    scene_id=original.scene_id,
                )
                duplicates.append(duplicate)
        for duplicate in duplicates:
            self.data.frames.append(duplicate)
        if duplicates:
            self.dirty = True
        return duplicates

    def move_frames(self, indices: list[int], target_index: int) -> None:
        unique = sorted(set(indices))
        if not unique:
            return
        moving = [self.data.frames[index] for index in unique]
        for index in reversed(unique):
            self.data.frames.pop(index)
        target_index = max(0, min(target_index, len(self.data.frames)))
        self.data.frames[target_index:target_index] = moving
        self.dirty = True

    def recover(self) -> bool:
        target = self.recovery_file()
        if target is None:
            return False
        payload = json.loads(target.read_text(encoding="utf-8"))
        frames = [Frame(**frame) for frame in payload.pop("frames", [])]
        scenes = [Scene(**scene) for scene in payload.pop("scenes", [])]
        audio_tracks = [AudioTrack(**track) for track in payload.pop("audio_tracks", [])]
        self.data = ProjectData(**payload, frames=frames, scenes=scenes, audio_tracks=audio_tracks)
        self.dirty = True
        return True

    def autosave(self) -> Path:
        if self.root is None:
            raise ValueError("Nessun progetto aperto")
        target = self.root / "temp" / "autosave.json"
        if not self.dirty:
            return target
        target.write_text(json.dumps(asdict(self.data), ensure_ascii=False, indent=2), encoding="utf-8")
        return target

    def recovery_file(self) -> Path | None:
        if self.root is None or self.project_file is None:
            return None
        target = self.root / "temp" / "autosave.json"
        if not target.exists():
            return None
        if self.project_file.exists():
            try:
                saved_data = json.loads(self.project_file.read_text(encoding="utf-8"))
                recovery_data = json.loads(target.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return target
            if recovery_data == saved_data:
                return None
        return target

    def discard_recovery(self) -> None:
        if self.root is None:
            return
        target = self.root / "temp" / "autosave.json"
        target.unlink(missing_ok=True)

    def duration_seconds(self) -> float:
        if not self.data.frames:
            return 0.0
        return sum(max(0.01, frame.duration) for frame in self.data.frames) / max(self.data.fps, 1)

    def _create_structure(self, root: Path) -> None:
        for directory in SUBDIRECTORIES:
            (root / directory).mkdir(parents=True, exist_ok=True)

    def _copy_project_assets(self, old_root: Path, new_root: Path) -> None:
        for directory in ("originals", "previews", "audio", "exports", "corrections"):
            source = old_root / directory
            if not source.exists():
                continue
            for item in source.rglob("*"):
                if item.is_file():
                    destination = new_root / directory / item.relative_to(source)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, destination)
