"""Project and frame data management for StopMotion Studio."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
import json
import shutil
from dataclasses import dataclass
from copy import deepcopy
from typing import Iterable

from PIL import Image, ImageOps


PROJECT_FILE = "project.stopmotion.json"
SUBDIRECTORIES = ("originals", "previews", "audio", "temp", "exports", "corrections")
SUPPORTED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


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

    def import_images(self, paths: Iterable[Path]) -> list[Frame]:
        if self.root is None:
            raise ValueError("Creare o aprire un progetto prima di importare immagini")

        originals = self.root / "originals"
        previews = self.root / "previews"
        imported: list[Frame] = []

        for source in paths:
            source = source.expanduser().resolve()
            if source.suffix.lower() not in SUPPORTED_IMAGE_SUFFIXES:
                continue

            index = len(self.data.frames) + len(imported) + 1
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
            )
            imported.append(frame)

        self.data.frames.extend(imported)
        if imported:
            self.dirty = True
        return imported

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
        self.dirty = True
        return frame

    def remove_last_frame(self) -> Frame | None:
        if not self.data.frames:
            return None
        frame = self.data.frames.pop()
        if self.root is not None:
            for relative in (frame.original, frame.preview):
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
