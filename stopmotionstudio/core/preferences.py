"""Persistent application preferences and shortcuts."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path


DEFAULT_PREFERENCES = {
    "theme": "dark",
    "shortcuts": {
        "capture": "Space",
        "save": "Ctrl+S",
        "undo": "Ctrl+Z",
        "redo": "Ctrl+Y",
        "previous_frame": "Left",
        "next_frame": "Right",
        "delete_frame": "Delete",
        "play_preview": "F5",
    },
    "last_directory": "",
    "recent_projects": [],
    "defaults": {
        "fps": 12,
        "width": 1920,
        "height": 1080,
    },
}


class PreferenceManager:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or Path.home() / ".stopmotionstudio" / "preferences.json"
        self.data = deepcopy(DEFAULT_PREFERENCES)

    def load(self) -> dict:
        if self.path.exists():
            try:
                stored = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = self._merge(self.data, stored)
            except (OSError, json.JSONDecodeError):
                pass
        return deepcopy(self.data)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def reset(self) -> dict:
        self.data = deepcopy(DEFAULT_PREFERENCES)
        self.save()
        return deepcopy(self.data)

    def _merge(self, default: dict, stored: dict) -> dict:
        result = deepcopy(default)
        for key, value in stored.items():
            if isinstance(value, dict) and isinstance(result.get(key), dict):
                result[key] = self._merge(result[key], value)
            else:
                result[key] = value
        return result
