from pathlib import Path

import numpy as np
import soundfile as sf

from stopmotionstudio.core.audio import ffprobe_duration, trim_audio
from stopmotionstudio.core.project import ProjectManager


def test_import_and_persist_audio_track(tmp_path):
    manager = ProjectManager()
    manager.create(tmp_path / "project", "Audio test")
    source = tmp_path / "tone.wav"
    sf.write(str(source), np.zeros(4410, dtype="float32"), 44100)

    track = manager.import_audio(source)
    manager.save()

    reopened = ProjectManager()
    reopened.open(manager.project_file)

    assert len(reopened.data.audio_tracks) == 1
    assert reopened.data.audio_tracks[0].id == track.id


def test_audio_duration_and_trim(tmp_path):
    source = tmp_path / "tone.wav"
    destination = tmp_path / "trimmed.m4a"
    sf.write(str(source), np.zeros(44100, dtype="float32"), 44100)

    duration = ffprobe_duration(source)
    trimmed = trim_audio(source, destination, start=0.1, duration=0.5)

    assert duration >= 0.9
    assert trimmed.exists()
