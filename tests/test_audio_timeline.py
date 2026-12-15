import os
import shutil
import sys
import subprocess
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
import soundfile as sf
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from stopmotionstudio.core.project import AudioTrack, Frame, ProjectManager
from stopmotionstudio.core.preferences import PreferenceManager
from stopmotionstudio.ui.audio_timeline import AudioTimelineWidget, LANE_HEIGHT, TOP_PADDING
from stopmotionstudio.ui.main_window import MainWindow
from stopmotionstudio.ui.timeline import TimelineWidget


def _app():
    return QApplication.instance() or QApplication([sys.argv[0]])


def _make_wav(path: Path, duration: float = 4.0) -> None:
    sample_rate = 8000
    samples = np.sin(np.linspace(0, 2 * np.pi * 440 * duration, int(sample_rate * duration), dtype=np.float32))
    sf.write(str(path), samples, sample_rate)


def _context_menu(widget: AudioTimelineWidget, point: QPoint) -> None:
    event = QContextMenuEvent(
        QContextMenuEvent.Mouse,
        point,
        widget.mapToGlobal(point),
    )
    QApplication.sendEvent(widget, event)
    _app().processEvents()


def test_audio_tracks_have_separate_visible_lanes_and_waveform(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio)
    tracks = [
        AudioTrack("voice", "Voice", audio.name, offset_seconds=1.0),
        AudioTrack("music", "Music", audio.name, offset_seconds=2.0),
    ]
    widget = AudioTimelineWidget()
    widget.resize(400, 2 * LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, tracks, duration_seconds=10.0, content_width=1000)
    widget.show()
    _app().processEvents()

    voice_rect = widget.clip_rect("voice")
    music_rect = widget.clip_rect("music")
    assert voice_rect is not None
    assert music_rect is not None
    assert voice_rect.left() == 100
    assert music_rect.left() == 200
    assert music_rect.top() - voice_rect.top() == LANE_HEIGHT
    assert widget.height() >= 2 * LANE_HEIGHT
    assert widget._clips_by_id["voice"].waveform
    assert widget._clips_by_id["voice"].fallback_label is None

    widget.close()


def test_audio_clip_can_move_and_trim_with_change_signals(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio)
    track = AudioTrack("voice", "Voice", audio.name, offset_seconds=1.0)
    widget = AudioTimelineWidget()
    widget.resize(1000, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, [track], duration_seconds=10.0, content_width=1000)
    widget.show()
    _app().processEvents()

    changes = []
    selected = []
    finished = []
    widget.track_changed.connect(lambda track_id, values: changes.append((track_id, values)))
    widget.track_selected.connect(selected.append)
    widget.edit_finished.connect(lambda: finished.append(True))

    rect = widget.clip_rect("voice")
    center = QPoint(round(rect.center().x()), round(rect.center().y()))
    QTest.mousePress(widget, Qt.LeftButton, pos=center)
    QTest.mouseMove(widget, center + QPoint(50, 0), delay=1)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=center + QPoint(50, 0))
    _app().processEvents()

    assert changes[-1] == ("voice", {"offset_seconds": 1.5})
    assert selected[-1] == "voice"
    assert finished
    assert track.offset_seconds == 1.0

    rect = widget.clip_rect("voice")
    move_handle = widget._move_handle_rect(rect).center().toPoint()
    QTest.mousePress(widget, Qt.LeftButton, pos=move_handle)
    QTest.mouseMove(widget, move_handle + QPoint(30, 0), delay=1)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=move_handle + QPoint(30, 0))
    assert changes[-1] == ("voice", {"offset_seconds": 1.8})

    rect = widget.clip_rect("voice")
    left = QPoint(round(rect.left() + 1), round(rect.center().y()))
    QTest.mousePress(widget, Qt.LeftButton, pos=left)
    QTest.mouseMove(widget, left + QPoint(20, 0), delay=1)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=left + QPoint(20, 0))
    assert any("trim_start" in values for _, values in changes)

    rect = widget.clip_rect("voice")
    right = QPoint(round(rect.right() - 1), round(rect.center().y()))
    QTest.mousePress(widget, Qt.LeftButton, pos=right)
    QTest.mouseMove(widget, right - QPoint(20, 0), delay=1)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=right - QPoint(20, 0))
    assert any("trim_end" in values for _, values in changes)
    assert len(finished) == 4

    widget.close()


def test_audio_fade_handles_update_fade_duration(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio)
    track = AudioTrack("voice", "Voice", audio.name, fade_in=0.5, fade_out=0.5)
    widget = AudioTimelineWidget()
    widget.resize(400, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, [track], duration_seconds=4.0, content_width=400)
    widget.show()
    _app().processEvents()

    changes = []
    widget.track_changed.connect(lambda track_id, values: changes.append((track_id, values)))
    rect = widget.clip_rect("voice")
    handle = QPoint(round(rect.left() + 50), round(rect.top() + 3))
    QTest.mousePress(widget, Qt.LeftButton, pos=handle)
    QTest.mouseMove(widget, handle + QPoint(20, 0), delay=1)
    QTest.mouseRelease(widget, Qt.LeftButton, pos=handle + QPoint(20, 0))

    assert changes[-1] == ("voice", {"fade_in": 0.7})
    assert widget.selected_fades() == (0.7, 0.5)
    widget.close()


def test_context_menu_split_uses_clicked_timeline_time_and_blocks_clip_edges(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio)
    track = AudioTrack("voice", "Voice", audio.name, offset_seconds=1.0)
    widget = AudioTimelineWidget()
    widget.resize(300, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, [track], duration_seconds=10.0, content_width=1000, scroll_offset=100)
    widget.show()
    _app().processEvents()

    split_requests = []
    widget.split_requested.connect(lambda track_id, seconds: split_requests.append((track_id, seconds)))
    clip = widget.clip_rect("voice")
    interior = QPoint(100, round(clip.center().y()))
    _context_menu(widget, interior)
    split_action = next(action for action in widget._context_menu.actions() if action.text() == "Dividi qui")
    assert split_action.isEnabled()
    split_action.trigger()
    assert split_requests == [("voice", 2.0)]

    edge = QPoint(round(clip.left()), round(clip.center().y()))
    _context_menu(widget, edge)
    split_action = next(action for action in widget._context_menu.actions() if action.text() == "Dividi qui")
    assert not split_action.isEnabled()
    assert split_requests == [("voice", 2.0)]

    widget.close()


def test_context_menu_emits_remove_request(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio)
    widget = AudioTimelineWidget()
    widget.resize(400, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, [AudioTrack("music", "Music", audio.name)], 10.0, 1000)
    widget.show()
    _app().processEvents()

    removed = []
    widget.remove_requested.connect(removed.append)
    rect = widget.clip_rect("music")
    _context_menu(widget, QPoint(round(rect.center().x()), round(rect.center().y())))
    remove_action = next(action for action in widget._context_menu.actions() if action.text() == "Rimuovi clip")
    remove_action.trigger()

    assert removed == ["music"]
    widget.close()


def test_waveform_read_failure_displays_fallback_label(tmp_path):
    _app()
    widget = AudioTimelineWidget()
    widget.resize(400, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(tmp_path, [AudioTrack("missing", "Missing audio", "missing.wav")], 10.0, 1000)
    widget.show()
    _app().processEvents()

    assert widget._clips_by_id["missing"].waveform is None
    assert widget._clips_by_id["missing"].fallback_label == "Forma d'onda non disponibile"
    widget.close()


def test_compressed_audio_waveform_uses_ffmpeg_fallback(tmp_path):
    if shutil.which("ffmpeg") is None:
        pytest.skip("FFmpeg non disponibile")
    wav = tmp_path / "tone.wav"
    m4a = tmp_path / "tone.m4a"
    _make_wav(wav)
    result = subprocess.run(
        [
            shutil.which("ffmpeg"),
            "-nostdin",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(wav),
            "-c:a",
            "aac",
            str(m4a),
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    widget = AudioTimelineWidget()
    widget.set_tracks(
        tmp_path,
        [AudioTrack("compressed", "Compressed audio", m4a.name)],
        duration_seconds=4.0,
        content_width=800,
    )

    clip = widget._clips_by_id["compressed"]
    assert clip.waveform is not None
    assert len(clip.waveform) == 512
    assert max(clip.waveform) > 0
    assert clip.fallback_label is None
    widget.close()


def test_audio_only_timeline_uses_audio_duration_for_scale(tmp_path):
    _app()
    audio = tmp_path / "tone.wav"
    _make_wav(audio, duration=4.0)
    widget = AudioTimelineWidget()
    widget.resize(600, LANE_HEIGHT + TOP_PADDING + 4)
    widget.set_tracks(
        tmp_path,
        [AudioTrack("voice", "Voice", audio.name)],
        duration_seconds=0.0,
        content_width=600,
    )

    assert widget.duration_seconds == 4.0
    assert widget.clip_rect("voice").width() == 600
    widget.close()


def test_audio_clip_and_frames_share_fps_based_time_geometry(tmp_path):
    _app()
    timeline = TimelineWidget()
    timeline.resize(800, 360)
    frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg", duration=duration)
        for index, duration in enumerate((1.0, 2.0, 1.0))
    ]
    project = ProjectManager()
    project.data.fps = 24
    project.data.frames = frames
    timeline.set_frames(tmp_path, frames, fps=24, speed=2.0)
    duration_seconds = sum(frame.duration for frame in frames) / 24
    assert project.duration_seconds() == pytest.approx(duration_seconds)
    boundaries = [0.0, 1 / 24, 3 / 24, 4 / 24]
    timeline.set_time(duration_seconds, 0.0, 24, boundaries)
    timeline.set_audio_tracks(
        tmp_path,
        [AudioTrack("voice", "Voice", "missing.wav", offset_seconds=1 / 24)],
    )
    timeline.show()
    _app().processEvents()

    frame_widths = [
        timeline.frames.item(index).sizeHint().width()
        for index in range(timeline.frames.count())
    ]
    clip = timeline.audio_timeline.clip_rect("voice")
    assert timeline._frame_content_widths[1] == pytest.approx(
        timeline._frame_content_widths[0] * 2,
        abs=1,
    )
    assert clip.left() == pytest.approx(
        timeline.frames.visualItemRect(timeline.frames.item(1)).left(),
        abs=1,
    )
    assert timeline.time_ruler.pixels_per_second == pytest.approx(
        timeline.audio_timeline._pixels_per_second()
    )
    timeline.close()


def test_main_window_shows_and_edits_imported_audio_tracks(tmp_path):
    app = _app()
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "project", "Audio timeline")
    sources = []
    for name in ("voice.wav", "music.wav"):
        source = tmp_path / name
        _make_wav(source, duration=2.0)
        sources.append(window.project_manager.import_audio(source))

    window._refresh_project()
    audio_timeline = window.timeline.audio_timeline
    assert len(audio_timeline._clips) == 2
    assert audio_timeline.clip_rect(sources[0].id).top() != audio_timeline.clip_rect(sources[1].id).top()

    audio_timeline.track_changed.emit(sources[0].id, {"offset_seconds": 0.75})
    assert sources[0].offset_seconds == 0.75
    window._finish_audio_timeline_edit()
    assert window.project_manager.root.joinpath("temp", "autosave.json").is_file()

    audio_timeline.select_track(sources[0].id)
    window.timeline._sync_audio_controls()
    assert window.timeline.audio_fade_in.isEnabled()
    assert window.timeline.audio_fade_out.isEnabled()
    assert window.timeline.audio_volume.isEnabled()
    assert window.timeline.apply_audio_fades_button.isEnabled()
    window.timeline.audio_volume.setValue(0.35)
    window.timeline.apply_audio_volume_button.click()
    assert sources[0].volume == pytest.approx(0.35)
    window.timeline.audio_fade_in.setValue(0.25)
    window.timeline.audio_fade_out.setValue(0.5)
    window.timeline.apply_audio_fades_button.click()
    assert sources[0].fade_in == 0.25
    assert sources[0].fade_out == 0.5

    window.timeline.set_time(4.0, 1.0, 12)
    assert window.timeline.split_audio_button.isEnabled()
    window.timeline.split_audio_button.click()
    assert len(window.project_manager.data.audio_tracks) == 3
    assert sources[0].fade_out == 0.0
    assert window.project_manager.data.audio_tracks[-1].fade_in == 0.0

    window._remove_audio_timeline_track(sources[1].id)
    assert len(audio_timeline._clips) == 2
    window.project_manager.dirty = False
    window.close()


def test_preview_plays_all_overlapping_audio_tracks(tmp_path):
    app = _app()
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "project", "Overlapping audio")
    tracks = []
    for name in ("music.wav", "voice.wav"):
        source = tmp_path / name
        _make_wav(source)
        tracks.append(window.project_manager.import_audio(source))
    window.project_manager.data.audio_tracks = tracks

    class FakePlayer:
        def __init__(self):
            self.current_source = None
            self.state = QMediaPlayer.StoppedState
            self.current_position = 0
            self.play_count = 0

        def source(self):
            return self.current_source

        def setSource(self, source):
            self.current_source = source

        def playbackState(self):
            return self.state

        def setPosition(self, position):
            self.current_position = position

        def position(self):
            return self.current_position

        def play(self):
            self.state = QMediaPlayer.PlayingState
            self.play_count += 1

        def stop(self):
            self.state = QMediaPlayer.StoppedState

    class FakeAudioOutput:
        def __init__(self):
            self.volume = 1.0

        def setVolume(self, volume):
            self.volume = volume

    fake_players = {}

    def fake_player_for_track(track_id):
        return fake_players.setdefault(track_id, (FakePlayer(), FakeAudioOutput()))

    window._preview_player_for_track = fake_player_for_track
    window._sync_preview_audio()

    assert set(fake_players) == {track.id for track in tracks}
    assert all(player.play_count == 1 for player, _ in fake_players.values())
    assert all(output.volume == pytest.approx(1.0) for _, output in fake_players.values())
    window.project_manager.dirty = False
    window.close()
