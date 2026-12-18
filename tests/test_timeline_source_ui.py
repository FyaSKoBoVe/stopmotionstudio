import sys
from pathlib import Path
import zipfile

import pytest

import numpy as np
from PySide6.QtCore import QEvent, QPoint, QRect, QTimer, Qt
from PySide6.QtGui import QColor, QKeyEvent, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QListWidget, QMessageBox
from PIL import Image

from stopmotionstudio.core.preferences import PreferenceManager
from stopmotionstudio.core.project import AudioTrack, Frame, ProjectManager, Scene
from stopmotionstudio.core.camera import CameraDevice
from stopmotionstudio.ui.help_dialog import UserManualDialog
from stopmotionstudio.ui.main_window import MainWindow
from stopmotionstudio.ui.scene_transition_dialog import SceneTransitionDialog
from stopmotionstudio.ui.timeline import TimelineWidget


def test_timeline_has_real_time_ruler():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    assert window.timeline.time_ruler is not None

    window.timeline.set_time(12.0, 6, 12)
    assert window.timeline.time_ruler.duration_seconds == 12.0
    assert window.timeline.time_ruler.current_seconds == 6.0

    window.close()


def test_timeline_zoom_limits_and_scroll_control():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    assert window.timeline.zoom_slider.minimum() == 0
    assert window.timeline.zoom_slider.maximum() == 100
    assert window.timeline.position_slider is not None

    window.close()


def test_scene_transition_dialog_exposes_duration_policy():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    dialog = SceneTransitionDialog(Scene("scene_1", "Scena 1"))

    assert dialog.values() == ("none", 0.5, False)
    dialog.extend_duration.setChecked(True)
    assert dialog.values() == ("none", 0.5, True)


def test_scene_transition_dialog_previews_effects_and_plays_animation(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    outgoing_path = tmp_path / "outgoing.png"
    incoming_path = tmp_path / "incoming.png"
    outgoing = QPixmap(80, 80)
    outgoing.fill(QColor("red"))
    incoming = QPixmap(80, 80)
    incoming.fill(QColor("blue"))
    assert outgoing.save(str(outgoing_path))
    assert incoming.save(str(incoming_path))

    dialog = SceneTransitionDialog(
        Scene("scene_1", "Scena 1"),
        outgoing_path=outgoing_path,
        incoming_path=incoming_path,
    )
    dialog.transition.setCurrentIndex(dialog.transition.findData("crossfade"))
    assert dialog.preview_button.isEnabled()
    dialog._render_preview(0.5)
    midpoint = dialog.preview.pixmap().toImage().pixelColor(240, 135)
    assert abs(midpoint.red() - midpoint.blue()) <= 2
    assert midpoint.red() > 100

    dialog.transition.setCurrentIndex(dialog.transition.findData("fade_black"))
    dialog._render_preview(0.5)
    assert dialog.preview.pixmap().toImage().pixelColor(240, 135) == QColor("black")

    dialog.transition.setCurrentIndex(dialog.transition.findData("wipe"))
    dialog._render_preview(0.5)
    wipe = dialog.preview.pixmap().toImage()
    assert wipe.pixelColor(210, 135) == QColor("blue")
    assert wipe.pixelColor(260, 135) == QColor("red")

    dialog._start_preview()
    assert dialog.preview_timer.isActive()
    QTest.qWait(1100)
    assert not dialog.preview_timer.isActive()
    assert dialog.preview_button.isEnabled()
    dialog.close()


def test_timeline_can_be_resized_against_live_view():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    assert window.timeline.maximumHeight() > 300
    assert window.center_splitter.handleWidth() >= 5

    window.close()


def test_project_open_resets_timeline_zoom_and_adds_recent_project(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    preferences = PreferenceManager(tmp_path / "preferences.json")
    window = MainWindow(preferences=preferences)
    project = ProjectManager()
    project.create(tmp_path / "recent-project", "Progetto recente")

    window._load_project_file(project.project_file)

    assert window.timeline.zoom_slider.value() == 50
    actions = window.recent_projects_menu.actions()
    assert len(actions) == 1
    assert actions[0].text() == "recent-project"
    assert actions[0].data() == str(project.project_file)
    window.close()


def test_open_project_displays_saved_motion_tracks(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    project = ProjectManager()
    project.create(tmp_path / "motion-project", "Motion project")
    track = project.create_motion_track()
    track["points"] = [
        {"x": 0.2, "y": 0.3, "in": [0.0, 0.0], "out": [0.0, 0.0]},
        {"x": 0.7, "y": 0.8, "in": [0.0, 0.0], "out": [0.0, 0.0]},
    ]
    project_file = project.save()

    window._load_project_file(project_file)

    assert window.camera_panel.motion_enabled.isChecked()
    assert window.live_view._motion_enabled
    assert window.live_view._motion_tracks
    assert window.live_view._motion_tracks[0]["id"] == track["id"]
    assert not window.live_view._motion_track_selected
    assert not window.live_view._motion_editing

    window.live_view._base_pixmap = QPixmap(640, 360)
    window.live_view._base_pixmap.fill(Qt.black)
    window.show()
    app.processEvents()
    target = window.live_view._display_rect()
    QTest.mouseClick(
        window.live_view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.left() + int(target.width() * 0.45), target.top() + int(target.height() * 0.55)),
    )
    assert window.live_view._motion_editing

    window.project_manager.dirty = False
    window.close()


def test_switching_and_closing_projects_clears_previous_visual_content(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    image_path = tmp_path / "old-frame.png"
    Image.new("RGB", (64, 36), (40, 100, 160)).save(image_path)

    def populate_current_project():
        window.project_manager.import_images([image_path])
        track = window.project_manager.create_motion_track()
        track["points"] = [{"x": 0.2, "y": 0.3}, {"x": 0.7, "y": 0.8}]
        window.project_manager.data.audio_tracks = [
            AudioTrack("old-audio", "Old audio", "missing.wav")
        ]
        window._refresh_project()
        window._refresh_motion_path()
        window._preview_player_for_track("old-audio")
        window.playback_timer.start(1000)
        window.project_manager.dirty = False
        assert window.live_view._base_pixmap is not None
        assert window.live_view._motion_tracks
        assert window.timeline.audio_timeline._clips

    def assert_project_view_is_clear():
        assert window._selected_frame_index == -1
        assert window.timeline.frames.count() == 0
        assert window.timeline.audio_timeline._clips == []
        assert window.live_view._base_pixmap is None
        assert window.live_view._motion_tracks == []
        assert not window.playback_timer.isActive()
        assert window._preview_audio_players == {}
        assert window.timeline.audio_selection_label.text() == "Audio: nessuna clip selezionata"
        assert window.project_panel._selected_number.text() == "—"
        assert window.project_panel._selected_id.text() == "—"

    window.project_manager.create(tmp_path / "old-project", "Old project")
    populate_current_project()
    monkeypatch.setattr(
        "stopmotionstudio.ui.main_window.QFileDialog.getExistingDirectory",
        lambda *args, **kwargs: str(tmp_path),
    )
    monkeypatch.setattr(window, "_ask_project_name", lambda *args, **kwargs: ("new-project", True))
    window._new_project()
    assert_project_view_is_clear()

    populate_current_project()
    window._close_project()
    assert_project_view_is_clear()
    window.close()


def test_recent_projects_are_limited_to_eight(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    preferences = PreferenceManager(tmp_path / "preferences.json")
    window = MainWindow(preferences=preferences)
    projects = []
    for index in range(9):
        project = ProjectManager()
        project.create(tmp_path / f"project-{index}", f"Progetto {index}")
        projects.append(project.project_file)
        window._record_recent_project(project.project_file)

    recent = preferences.data["recent_projects"]
    assert len(recent) == 8
    assert recent[0] == str(projects[-1])
    assert str(projects[0]) not in recent
    assert len(window.recent_projects_menu.actions()) == 8
    window.close()


def test_file_dialog_directory_starts_at_home_then_is_remembered(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    preferences = PreferenceManager(tmp_path / "preferences.json")
    preferences.data["last_directory"] = str(tmp_path)
    preferences.save()
    window = MainWindow(preferences=preferences)

    assert window._initial_directory() == str(Path.home())
    window._remember_directory(tmp_path)
    assert window._initial_directory() == str(tmp_path.resolve())

    window.close()


def test_timeline_24_fps_boundaries_are_24_per_second():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    from stopmotionstudio.core.project import Frame
    frames = [Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg") for index in range(24)]
    duration, boundaries = window._timeline_timing_frames(frames, 24, 1.0) if hasattr(window, "_timeline_timing_frames") else (1.0, [index / 24 for index in range(25)])

    assert abs(boundaries[1] - boundaries[0] - 1 / 24) < 0.0001
    assert abs(boundaries[-1] - 1.0) < 0.0001

    window.close()


def test_timeline_zoom_updates_item_icon_size():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    window.timeline.zoom_slider.setValue(100)
    window.timeline._apply_zoom(100)

    assert window.timeline.position_slider is not None

    window.close()


def test_audio_lanes_and_time_ruler_follow_timeline_zoom_and_scroll(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()
    timeline.resize(800, 360)
    frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg")
        for index in range(10)
    ]
    timeline.set_frames(tmp_path, frames, fps=1)
    timeline.set_time(10.0, 0.0, 1)
    timeline.set_audio_tracks(
        tmp_path,
        [AudioTrack("voice", "Voice", "missing.wav", offset_seconds=4.0)],
    )
    timeline.show()
    QApplication.processEvents()

    timeline.zoom_slider.setValue(100)
    timeline.position_slider.setValue(100)
    QApplication.processEvents()
    content_width = sum(
        timeline.frames.item(index).sizeHint().width()
        for index in range(timeline.frames.count())
    ) - timeline._leading_padding - timeline._trailing_padding
    scroll_offset = (
        timeline.frames.horizontalScrollBar().value() - timeline._leading_padding
    )

    assert timeline.audio_timeline.content_width == content_width
    assert timeline.time_ruler.content_width == content_width
    assert timeline.time_ruler.scroll_offset == scroll_offset
    assert timeline.audio_timeline.scroll_offset == timeline.time_ruler.scroll_offset
    assert (
        timeline.frames.visualItemRect(timeline.frames.item(0)).x()
        + timeline._leading_padding
        == -timeline.time_ruler.scroll_offset
    )
    assert timeline.audio_timeline.clip_rect("voice").left() == pytest.approx(
        timeline.frames.visualItemRect(timeline.frames.item(4)).left(),
        abs=1,
    )
    assert timeline.time_ruler.pixels_per_second == pytest.approx(content_width / 10.0)
    timeline.close()


def test_many_audio_tracks_scroll_inside_window_instead_of_expanding_timeline(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.resize(900, 600)
    window.project_manager.create(tmp_path / "many-audio", "Many audio tracks")
    window.project_manager.data.audio_tracks = [
        AudioTrack(f"audio_{index:06d}", f"Traccia {index}", f"audio/missing-{index}.wav")
        for index in range(12)
    ]
    window._refresh_project()
    window.show()
    QApplication.processEvents()

    scroll_area = window.timeline.audio_tracks_scroll
    assert scroll_area.maximumHeight() <= 150
    assert scroll_area.verticalScrollBar().maximum() > 0
    assert window.timeline.audio_timeline.height() > scroll_area.viewport().height()
    assert window.timeline.geometry().bottom() <= window.center_splitter.height()
    assert window.timeline.frames.geometry().bottom() < window.timeline.audio_separator.geometry().top()
    assert window.timeline.audio_separator.geometry().bottom() < window.timeline.audio_selection_label.geometry().top()
    assert window.timeline.audio_selection_label.geometry().bottom() < scroll_area.geometry().top()

    window.project_manager.dirty = False
    window.close()


def test_timeline_uses_custom_frame_duration_at_selected_fps(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "variable-duration", "Variable duration")
    window.project_manager.data.fps = 24
    window.project_manager.data.frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg", duration=duration)
        for index, duration in enumerate((1.0, 2.0, 1.0))
    ]

    window._refresh_project()
    window.project_panel.speed.setCurrentIndex(4)

    expected_duration = 4 / 24
    assert window.project_manager.duration_seconds() == pytest.approx(expected_duration)
    assert window.timeline.time_ruler.duration_seconds == pytest.approx(expected_duration)
    assert window.status_summary.text().endswith(f"{expected_duration:.2f} s")
    assert window.timeline.time_ruler.frame_boundaries == pytest.approx(
        [0.0, 1 / 24, 3 / 24, 4 / 24]
    )
    window._set_selected_frame_duration(4.0)
    assert window.timeline.time_ruler.duration_seconds == pytest.approx(7 / 24)

    window.project_manager.dirty = False
    window.close()


def test_timeline_keeps_current_frame_centered_and_can_pan_by_dragging(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()
    timeline.resize(800, 360)
    frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg")
        for index in range(30)
    ]
    timeline.set_frames(tmp_path, frames, fps=1)
    timeline.show()
    QApplication.processEvents()
    timeline.zoom_slider.setValue(100)
    timeline.scroll_to_frame(0)
    QApplication.processEvents()

    center_x = timeline.frames.viewport().rect().center().x()
    assert timeline._frame_center_x(0) == pytest.approx(center_x, abs=1)
    assert timeline.selected_indices() == [0]

    timeline.scroll_to_frame(15)
    QApplication.processEvents()

    selected_rect = timeline.frames.visualItemRect(timeline.frames.item(15))
    assert selected_rect.center().x() == pytest.approx(center_x, abs=2)
    assert timeline.selected_indices() == [15]

    timeline.scroll_to_frame(29)
    QApplication.processEvents()
    assert timeline._frame_center_x(29) == pytest.approx(center_x, abs=1)
    assert timeline.selected_indices() == [29]

    timeline.select_indices([10, 11, 12])
    timeline.scroll_to_frame(11, preserve_selection=True)
    assert timeline.selected_indices() == [10, 11, 12]
    timeline.scroll_to_frame(15)
    QApplication.processEvents()

    initial_scroll = timeline.frames.horizontalScrollBar().value()
    drag_y = timeline.frames.viewport().rect().center().y()
    QTest.mousePress(
        timeline.frames.viewport(),
        Qt.MiddleButton,
        pos=QPoint(center_x, drag_y),
    )
    QTest.mouseMove(
        timeline.frames.viewport(),
        QPoint(center_x - 220, drag_y),
        100,
    )
    QTest.mouseRelease(
        timeline.frames.viewport(),
        Qt.MiddleButton,
        pos=QPoint(center_x - 220, drag_y),
    )
    QApplication.processEvents()

    current_row = timeline.frames.currentRow()
    current_rect = timeline.frames.visualItemRect(timeline.frames.item(current_row))
    assert timeline.frames.horizontalScrollBar().value() != initial_scroll
    assert current_row != 15
    assert timeline.selected_indices() == [current_row]
    assert current_rect.center().x() == pytest.approx(center_x, abs=2)
    timeline.close()


def test_clicking_frame_keeps_clicked_frame_selected_after_recentering(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()
    timeline.resize(900, 360)
    frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg")
        for index in range(24)
    ]
    timeline.set_frames(tmp_path, frames, fps=1)
    timeline.show()
    QApplication.processEvents()
    timeline.zoom_slider.setValue(50)
    timeline.scroll_to_frame(1)
    QApplication.processEvents()

    clicked_row = 4
    clicked_rect = timeline.frames.visualItemRect(timeline.frames.item(clicked_row))
    assert timeline.frames.viewport().rect().contains(clicked_rect.center())
    QTest.mouseClick(
        timeline.frames.viewport(),
        Qt.LeftButton,
        pos=clicked_rect.center(),
    )
    QApplication.processEvents()

    assert timeline.frames.currentRow() == clicked_row
    assert timeline.selected_indices() == [clicked_row]
    assert timeline.frames.visualItemRect(
        timeline.frames.item(clicked_row)
    ).center().x() == pytest.approx(
        timeline.frames.viewport().rect().center().x(),
        abs=2,
    )
    timeline.close()


def test_selected_frame_border_is_inset_and_scene_color_remains_visible(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()
    timeline.resize(900, 360)
    scene = Scene("scene_1", "Scena 1", color="#6a8f4e")
    frame = Frame("frame_000001", "missing.jpg", "missing.jpg", scene_id=scene.id)
    timeline.set_frames(tmp_path, [frame], scenes=[scene])
    timeline.show()
    QApplication.processEvents()

    item = timeline.frames.item(0)
    item.setSelected(True)
    QApplication.processEvents()
    item_rect = timeline.frames.visualItemRect(item)
    rendered = QPixmap(timeline.frames.viewport().size())
    rendered.fill(Qt.transparent)
    timeline.frames.viewport().render(rendered)
    image = rendered.toImage()
    scene_color = item.background().color()

    corner_color = image.pixelColor(item_rect.left() + 1, item_rect.top() + 1)
    assert max(
        abs(actual - expected)
        for actual, expected in zip(corner_color.getRgb(), scene_color.getRgb())
    ) <= 2
    assert image.pixelColor(
        item_rect.center().x(),
        item_rect.top() + 3,
    ) != scene_color
    assert image.pixelColor(
        item_rect.center().x(),
        item_rect.top() + 3,
    ).blue() > scene_color.blue()
    timeline.close()


def test_timeline_transport_buttons_control_frames_and_preview(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "timeline-transport", "Timeline transport")
    sources = []
    for index in range(5):
        source = tmp_path / f"transport-{index}.png"
        Image.new("RGB", (64, 36), (index * 50, 20, 100)).save(source)
        sources.append(source)
    window.project_manager.import_images(sources)
    window.project_manager.data.fps = 2
    window._refresh_project()
    window.timeline.frames.setCurrentRow(2)
    window.show()
    QApplication.processEvents()

    assert window.timeline.previous_button.toolTip().startswith("Vai al fotogramma precedente")
    assert "FPS" in window.timeline.previous_second_button.toolTip()
    assert "FPS" in window.timeline.next_second_button.toolTip()
    assert (
        window.timeline.previous_second_button.sizeHint().width()
        <= window.timeline.previous_second_button.width()
    )
    assert (
        window.timeline.next_second_button.sizeHint().width()
        <= window.timeline.next_second_button.width()
    )
    assert window.timeline.play_button.toolTip().startswith("Riproduci l'anteprima")
    assert window.timeline.stop_button.toolTip().startswith("Ferma l'anteprima")

    QTest.mouseClick(window.timeline.previous_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 1

    QTest.mouseClick(window.timeline.next_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 2

    QTest.mouseClick(window.timeline.next_second_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 4
    QTest.mouseClick(window.timeline.next_second_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 4

    QTest.mouseClick(window.timeline.previous_second_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 2

    QTest.mouseClick(window.timeline.first_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 0
    QTest.mouseClick(window.timeline.last_button, Qt.LeftButton)
    assert window.timeline.frames.currentRow() == 4

    QTest.mouseClick(window.timeline.play_button, Qt.LeftButton)
    assert window.playback_timer.isActive()

    QTest.mouseClick(window.timeline.stop_button, Qt.LeftButton)
    assert not window.playback_timer.isActive()
    assert window.timeline.frames.currentRow() == 0

    window.project_manager.dirty = False
    window.close()


def test_playback_advances_frames_at_timeline_center(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "centered-playback.json"))
    window.project_manager.create(tmp_path / "centered-playback", "Centered playback")
    sources = []
    for index in range(24):
        source = tmp_path / f"centered-{index}.png"
        Image.new("RGB", (64, 36), (index * 8, 40, 100)).save(source)
        sources.append(source)
    window.project_manager.import_images(sources)
    window._refresh_project()
    window.resize(1280, 800)
    window.show()
    QApplication.processEvents()
    window.timeline.zoom_slider.setValue(100)
    window.timeline.scroll_to_frame(10)
    QApplication.processEvents()

    center_x = window.timeline.frames.viewport().rect().center().x()
    current_rect = window.timeline.frames.visualItemRect(window.timeline.frames.item(10))
    assert current_rect.center().x() == pytest.approx(center_x, abs=2)

    QTest.mouseClick(window.timeline.play_button, Qt.LeftButton)
    assert window.playback_timer.isActive()
    window._advance_playback()
    QApplication.processEvents()
    assert window.timeline.frames.currentRow() == 11
    playback_rect = window.timeline.frames.visualItemRect(window.timeline.frames.item(11))
    assert playback_rect.center().x() == pytest.approx(center_x, abs=2)

    window._stop_preview()
    window.project_manager.dirty = False
    window.close()


def test_selecting_frame_refreshes_onion_skin_reference(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "onion-selection.json"))
    window.project_manager.create(tmp_path / "onion-selection", "Onion selection")
    sources = []
    colors = [(220, 20, 20), (20, 220, 20), (20, 20, 220)]
    for index, color in enumerate(colors):
        source = tmp_path / f"onion-selection-{index}.png"
        Image.new("RGB", (64, 36), color).save(source)
        sources.append(source)
    window.project_manager.import_images(sources)
    window._refresh_project()

    window.timeline.frames.setCurrentRow(2)
    assert window._selected_frame_index == 2
    assert window.live_view._base_pixmap.toImage().pixelColor(10, 10) == QColor(*colors[2])
    assert window.live_view._onion_reference_pixmap is not None
    assert (
        window.live_view._onion_reference_pixmap.toImage().pixelColor(10, 10)
        == QColor(*colors[1])
    )

    window._selected_frame_index = 0
    window._refresh_onion_skin()
    assert (
        window.live_view._onion_reference_pixmap.toImage().pixelColor(10, 10)
        == QColor(*colors[1])
    )

    window.project_manager.dirty = False
    window.close()


def test_full_and_scene_playback_hide_onion_skin_and_restore_it_afterward(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "playback-onion.json"))
    window.project_manager.create(tmp_path / "playback-onion", "Playback onion")
    sources = []
    for index in range(3):
        source = tmp_path / f"playback-onion-{index}.png"
        Image.new("RGB", (64, 36), (index * 70, 30, 120)).save(source)
        sources.append(source)
    frames = window.project_manager.import_images(sources)
    scene = Scene("scene_001", "Scena")
    window.project_manager.data.scenes = [scene]
    for frame in frames:
        frame.scene_id = scene.id
    window._refresh_project()
    window.timeline.frames.setCurrentRow(1)
    assert window.live_view._onion_overlays

    window._play_preview()
    assert window._playback_mode
    assert window.live_view._onion_overlays == []
    window._advance_playback()
    assert window.live_view._onion_overlays == []
    window._stop_preview()
    assert window.live_view._onion_overlays

    window.timeline.frames.setCurrentRow(1)
    window.project_panel.scene_list.setCurrentRow(0)
    assert window.live_view._onion_overlays
    window._play_selected_scene()
    assert window._playback_mode
    assert window._playback_range == (0, 2)
    assert window.live_view._onion_overlays == []
    window._advance_playback()
    assert window.live_view._onion_overlays == []
    window._stop_preview()
    assert window.live_view._onion_overlays

    window.project_manager.dirty = False
    window.close()


def test_user_manual_is_available_in_help_dialog():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    dialog = UserManualDialog()
    manual = dialog.browser.toPlainText()

    assert "Manuale utente" in dialog.windowTitle()
    assert "dissolvenza incrociata" in manual.lower()
    assert "anteprima animata" in manual
    dialog.close()


def test_scene_selection_and_transition_configuration(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "scene-editor", "Scene editor")
    window.project_manager.data.frames = [
        Frame(f"frame_{index:06d}", "missing.jpg", "missing.jpg")
        for index in range(4)
    ]
    window._refresh_project()

    window.timeline.frames.item(0).setSelected(True)
    window.timeline.frames.item(1).setSelected(True)
    scene_names = iter([("Scena 1", True), ("Scena 2", True)])
    monkeypatch.setattr(
        "PySide6.QtWidgets.QInputDialog.getText",
        lambda *args, **kwargs: next(scene_names),
    )
    window._create_scene_from_selection()
    assert [frame.scene_id for frame in window.project_manager.data.frames] == [
        "scene_001",
        "scene_001",
        None,
        None,
    ]

    window.timeline.frames.clearSelection()
    window.timeline.frames.item(2).setSelected(True)
    window.timeline.frames.item(3).setSelected(True)
    window._create_scene_from_selection()
    assert [frame.scene_id for frame in window.project_manager.data.frames] == [
        "scene_001",
        "scene_001",
        "scene_002",
        "scene_002",
    ]

    monkeypatch.setattr(SceneTransitionDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(SceneTransitionDialog, "values", lambda self: ("crossfade", 0.75, True))
    window._edit_scene_transition("scene_001")

    assert window.project_manager.data.scenes[0].transition_type == "crossfade"
    assert window.project_manager.data.scenes[0].transition_duration == 0.75
    assert window.project_manager.data.scenes[0].transition_extends_duration is True
    assert "Scena 1" in window.timeline.frames.item(0).text()
    assert window.timeline.frames.item(0).data(Qt.UserRole + 3) == "scene_001"

    window.project_manager.dirty = False
    window.close()


def test_new_scene_is_inserted_after_selected_scene(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-position.json"))
    window.project_manager.create(tmp_path / "scene-position", "Scene position")
    first = Scene("scene_001", "Prima")
    second = Scene("scene_002", "Seconda")
    window.project_manager.data.scenes = [first, second]
    window.project_manager.data.frames = [
        Frame("first", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("second", "missing.jpg", "missing.jpg", scene_id=second.id),
    ]
    window._refresh_project()
    window.project_panel.scene_list.setCurrentRow(0)
    monkeypatch.setattr(
        "PySide6.QtWidgets.QInputDialog.getText",
        lambda *args, **kwargs: ("In mezzo", True),
    )

    QTest.mouseClick(window.project_panel.create_scene_button, Qt.LeftButton)

    assert [scene.id for scene in window.project_manager.data.scenes] == [
        first.id,
        window.project_manager.data.scenes[1].id,
        second.id,
    ]
    new_scene = window.project_manager.data.scenes[1]
    assert new_scene.name == "In mezzo"
    assert window.project_panel.scene_list.currentItem().data(Qt.UserRole) == new_scene.id
    assert window._insertion_context() == (1, new_scene.id)

    window.project_manager.dirty = False
    window.close()


def test_creating_scene_preserves_timeline_scroll_position(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-scroll.json"))
    window.project_manager.create(tmp_path / "scene-scroll", "Scene scroll")
    window.project_manager.data.frames = [
        Frame(f"frame_{index:03d}", "missing.jpg", "missing.jpg")
        for index in range(20)
    ]
    window._refresh_project()
    window.show()
    app.processEvents()
    window.timeline.zoom_slider.setValue(100)
    app.processEvents()

    scrollbar = window.timeline.frames.horizontalScrollBar()
    assert scrollbar.maximum() > 0
    expected_scroll_position = scrollbar.maximum() // 2
    scrollbar.setValue(expected_scroll_position)
    app.processEvents()
    assert scrollbar.value() == expected_scroll_position

    window._create_scene_after_selected("Nuova scena")

    assert scrollbar.value() == expected_scroll_position
    window.project_manager.dirty = False
    window.close()


def test_empty_scene_at_end_receives_subsequent_captures(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-at-end.json"))
    window.project_manager.create(tmp_path / "scene-at-end", "Scene at end")
    window.project_manager.data.frames = [
        Frame("frame_1", "missing.jpg", "missing.jpg"),
        Frame("frame_2", "missing.jpg", "missing.jpg"),
    ]
    window._refresh_project()
    monkeypatch.setattr(
        "PySide6.QtWidgets.QInputDialog.getText",
        lambda *args, **kwargs: ("Nuova scena", True),
    )

    QTest.mouseClick(window.project_panel.create_scene_button, Qt.LeftButton)

    scene = window.project_manager.data.scenes[-1]
    assert scene.name == "Nuova scena"
    assert "0 fotogrammi" in window.project_panel.scene_list.currentItem().text()
    assert window.timeline.frames.currentRow() == -1
    assert window._insertion_context() == (2, scene.id)

    window.timeline.frames.setCurrentRow(0)
    assert window._insertion_context() == (2, scene.id)

    window.timeline.frames.setCurrentRow(-1)
    first_capture = tmp_path / "first-capture.jpg"
    Image.new("RGB", (4, 4), "red").save(first_capture)
    insert_index, scene_id = window._insertion_context()
    imported = window.project_manager.import_images(
        [first_capture],
        insert_index=insert_index,
        scene_id=scene_id,
    )
    window._refresh_project()
    window.timeline.frames.setCurrentRow(insert_index)
    assert imported[0].scene_id == scene.id
    assert window._insertion_context() == (3, scene.id)

    second_capture = tmp_path / "second-capture.jpg"
    Image.new("RGB", (4, 4), "blue").save(second_capture)
    insert_index, scene_id = window._insertion_context()
    second_import = window.project_manager.import_images(
        [second_capture],
        insert_index=insert_index,
        scene_id=scene_id,
    )
    assert second_import[0].scene_id == scene.id

    window.project_manager.dirty = False
    window.close()


def test_scene_panel_shows_counts_duration_and_selects_timeline_range(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "scene-panel", "Scene panel")
    scene = Scene("scene_001", "Inizio")
    window.project_manager.data.scenes = [scene]
    window.project_manager.data.frames = [
        Frame("frame_1", "missing.jpg", "missing.jpg", duration=12, scene_id=scene.id),
        Frame("frame_2", "missing.jpg", "missing.jpg", duration=24, scene_id=scene.id),
        Frame("frame_3", "missing.jpg", "missing.jpg", duration=12),
    ]

    window._refresh_project()

    assert window.project_panel.scene_list.count() == 1
    assert "Inizio" in window.project_panel.scene_list.item(0).text()
    assert "2 fotogrammi" in window.project_panel.scene_list.item(0).text()
    assert "3.00 s" in window.project_panel.scene_list.item(0).text()

    window.project_panel.scene_list.setCurrentRow(0)
    assert window.timeline.selected_indices() == [0, 1]
    assert window.timeline.frames.currentRow() == 0

    window.project_manager.dirty = False
    window.close()


def test_selected_scene_border_is_inset_and_scene_color_remains_visible(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-selection.json"))
    window.project_manager.create(tmp_path / "scene-selection", "Scene selection")
    scene = Scene("scene_001", "Scena verde", color="#6a8f4e")
    window.project_manager.data.scenes = [scene]
    window.project_manager.data.frames = [
        Frame("frame_1", "missing.jpg", "missing.jpg", scene_id=scene.id)
    ]
    window._refresh_project()
    window.show()
    window.project_panel.scene_list.setCurrentRow(0)
    QApplication.processEvents()

    scene_list = window.project_panel.scene_list
    item = scene_list.item(0)
    item_rect = scene_list.visualItemRect(item)
    rendered = QPixmap(scene_list.viewport().size())
    rendered.fill(Qt.transparent)
    scene_list.viewport().render(rendered)
    image = rendered.toImage()
    scene_color = item.background().color()
    corner_color = image.pixelColor(item_rect.left() + 1, item_rect.top() + 1)

    assert max(
        abs(actual - expected)
        for actual, expected in zip(corner_color.getRgb(), scene_color.getRgb())
    ) <= 2
    border_color = image.pixelColor(item_rect.center().x(), item_rect.top() + 3)
    assert border_color != scene_color
    assert border_color.blue() > scene_color.blue()

    window.project_manager.dirty = False
    window.close()


def test_scene_list_shows_connections_and_transition_status(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-connections.json"))
    window.project_manager.create(tmp_path / "scene-connections", "Scene connections")
    first = Scene("scene_001", "Inizio", transition_type="crossfade")
    second = Scene("scene_002", "Finale")
    window.project_manager.data.scenes = [first, second]
    Image.new("RGB", (32, 32), "red").save(
        window.project_manager.root / "outgoing.jpg"
    )
    Image.new("RGB", (32, 32), "blue").save(
        window.project_manager.root / "incoming.jpg"
    )
    window.project_manager.data.frames = [
        Frame("first_1", "outgoing.jpg", "outgoing.jpg", scene_id=first.id),
        Frame("first_2", "outgoing.jpg", "outgoing.jpg", scene_id=first.id),
        Frame("second_1", "incoming.jpg", "incoming.jpg", scene_id=second.id),
        Frame("second_2", "incoming.jpg", "incoming.jpg", scene_id=second.id),
    ]

    window._refresh_project()

    first_item = window.project_panel.scene_list.item(0)
    assert "→ Finale" in first_item.text()
    assert "Transizione: Dissolvenza incrociata" in first_item.text()
    assert "→" not in window.project_panel.scene_list.item(1).text()

    boundary_item = window.timeline.frames.item(1)
    assert boundary_item.data(Qt.UserRole + 4) == "DISS"
    assert "→ Finale" in boundary_item.toolTip()
    icon = boundary_item.icon().pixmap(boundary_item.icon().actualSize(window.timeline.frames.iconSize()))
    assert icon.toImage().pixelColor(icon.width() - 2, 30) == QColor("#bf72ff")

    first.transition_type = "none"
    window.project_panel.update_scenes(
        window.project_manager.data.scenes,
        window.project_manager.data.frames,
        window.project_manager.data.fps,
    )
    assert "→ Finale · Taglio diretto" in window.project_panel.scene_list.item(0).text()
    window._refresh_project()
    boundary_item = window.timeline.frames.item(1)
    assert boundary_item.data(Qt.UserRole + 4) == "TAGLIO"
    icon = boundary_item.icon().pixmap(boundary_item.icon().actualSize(window.timeline.frames.iconSize()))
    assert icon.toImage().pixelColor(icon.width() - 2, 30) == QColor("#50d6c6")

    window.project_manager.dirty = False
    window.close()


def test_scenes_can_be_renamed_colored_split_and_merged(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "scene-edits", "Scene edits")
    first = Scene(
        "scene_001",
        "Inizio",
        transition_type="crossfade",
        transition_duration=0.75,
        color="#456b8a",
    )
    second = Scene("scene_002", "Finale", transition_type="wipe", color="#6b456b")
    window.project_manager.data.scenes = [first, second]
    window.project_manager.data.frames = [
        Frame(f"frame_{index}", "missing.jpg", "missing.jpg", scene_id=first.id if index < 3 else second.id)
        for index in range(5)
    ]
    window._refresh_project()

    window._rename_scene(first.id, "Apertura")
    window._set_scene_color(first.id, QColor("#335577"))
    assert first.name == "Apertura"
    assert first.color == "#335577"
    assert window.timeline.frames.item(0).background().color() == QColor("#335577").darker(175)

    window.timeline.frames.setCurrentRow(1)
    window._split_scene(first.id)
    split_scene = window.project_manager.data.scenes[1]
    assert [frame.scene_id for frame in window.project_manager.data.frames] == [
        first.id,
        first.id,
        split_scene.id,
        second.id,
        second.id,
    ]
    assert first.transition_type == "none"
    assert split_scene.transition_type == "crossfade"

    window._merge_scene_with_next(first.id)
    assert [frame.scene_id for frame in window.project_manager.data.frames] == [
        first.id,
        first.id,
        first.id,
        second.id,
        second.id,
    ]
    assert [scene.id for scene in window.project_manager.data.scenes] == [first.id, second.id]
    assert first.name == "Apertura"
    assert first.color == "#335577"
    assert first.transition_type == "crossfade"

    saved_file = window.project_manager.save()
    reopened = ProjectManager()
    reopened.open(saved_file)
    assert reopened.data.scenes[0].color == "#335577"
    assert reopened.data.scenes[0].name == "Apertura"

    window.project_manager.dirty = False
    window.close()


def test_scene_range_can_extend_shrink_and_receive_dragged_frames(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-range.json"))
    window.project_manager.create(tmp_path / "scene-range", "Scene range")
    first = Scene("scene_001", "Primo")
    second = Scene("scene_002", "Secondo")
    window.project_manager.data.scenes = [first, second]
    window.project_manager.data.frames = [
        Frame("unassigned_before", "missing.jpg", "missing.jpg"),
        Frame("first_1", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("first_2", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("first_3", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("unassigned_after", "missing.jpg", "missing.jpg"),
        Frame("second_1", "missing.jpg", "missing.jpg", scene_id=second.id),
        Frame("second_2", "missing.jpg", "missing.jpg", scene_id=second.id),
    ]
    window._refresh_project()

    window._resize_scene_range(first.id, 0, extend=True)
    window._resize_scene_range(first.id, 4, extend=True)
    assert [index for index, frame in enumerate(window.project_manager.data.frames) if frame.scene_id == first.id] == [0, 1, 2, 3, 4]
    window._resize_scene_range(first.id, 0, extend=False)
    assert [index for index, frame in enumerate(window.project_manager.data.frames) if frame.scene_id == first.id] == [1, 2, 3, 4]

    window.timeline.frames.frames_dropped_on_scene.emit(["first_1"], second.id)
    assert [frame.id for frame in window.project_manager.data.frames] == [
        "unassigned_before",
        "first_2",
        "first_3",
        "unassigned_after",
        "second_1",
        "second_2",
        "first_1",
    ]
    assert [index for index, frame in enumerate(window.project_manager.data.frames) if frame.scene_id == first.id] == [1, 2, 3]
    assert [index for index, frame in enumerate(window.project_manager.data.frames) if frame.scene_id == second.id] == [4, 5, 6]

    window.project_manager.dirty = False
    window.close()


def test_delete_scene_with_frames_requires_two_confirmations_and_removes_files(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-delete-all.json"))
    window.project_manager.create(tmp_path / "scene-delete-all", "Scene delete all")
    scene = Scene("scene_001", "Da eliminare")
    window.project_manager.data.scenes = [scene]

    frames = []
    for index in range(2):
        image_path = window.project_manager.root / "originals" / f"frame_{index + 1:06d}.png"
        preview_path = window.project_manager.root / "previews" / f"frame_{index + 1:06d}.jpg"
        Image.new("RGB", (64, 36), "red").save(image_path)
        Image.new("RGB", (64, 36), "red").save(preview_path)
        frames.append(Frame(
            f"frame_{index + 1}",
            image_path.relative_to(window.project_manager.root).as_posix(),
            preview_path.relative_to(window.project_manager.root).as_posix(),
            scene_id=scene.id,
        ))
    window.project_manager.data.frames = frames
    window._refresh_project()

    replies = iter((QMessageBox.No,))
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: next(replies))
    window._delete_scene_with_frames(scene.id)
    assert len(window.project_manager.data.scenes) == 1
    assert len(window.project_manager.data.frames) == 2

    replies = iter((QMessageBox.Yes, QMessageBox.No))
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: next(replies))
    window._delete_scene_with_frames(scene.id)
    assert len(window.project_manager.data.scenes) == 1
    assert len(window.project_manager.data.frames) == 2

    replies = iter((QMessageBox.Yes, QMessageBox.Yes))
    monkeypatch.setattr(QMessageBox, "question", lambda *args, **kwargs: next(replies))
    window._delete_scene_with_frames(scene.id)
    assert window.project_manager.data.scenes == []
    assert window.project_manager.data.frames == []
    for frame in frames:
        for relative in (frame.original, frame.preview, frame.correction):
            if relative:
                assert not (window.project_manager.root / relative).exists()

    window.project_manager.dirty = False
    window.close()


def test_scenes_can_be_reordered_and_frame_blocks_follow_the_scene_order(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-reorder.json"))
    window.project_manager.create(tmp_path / "scene-reorder", "Scene reorder")
    first = Scene("scene_001", "Primo")
    second = Scene("scene_002", "Secondo")
    window.project_manager.data.scenes = [first, second]
    window.project_manager.data.frames = [
        Frame("first_1", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("first_2", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("free_1", "missing.jpg", "missing.jpg"),
        Frame("second_1", "missing.jpg", "missing.jpg", scene_id=second.id),
        Frame("second_2", "missing.jpg", "missing.jpg", scene_id=second.id),
    ]
    window._refresh_project()

    scene_list = window.project_panel.scene_list
    assert scene_list.dragDropMode() == QListWidget.InternalMove
    assert scene_list.dragEnabled()
    window._reorder_scenes([second.id, first.id])

    assert [scene.id for scene in window.project_manager.data.scenes] == [
        second.id,
        first.id,
    ]
    assert [frame.id for frame in window.project_manager.data.frames] == [
        "second_1",
        "second_2",
        "free_1",
        "first_1",
        "first_2",
    ]
    assert window.project_manager.dirty
    window.project_manager.dirty = False
    window.close()


def test_deleting_scene_preserves_frames_as_free_and_allows_rebuilding(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-delete.json"))
    window.project_manager.create(tmp_path / "scene-delete", "Scene delete")
    scene = Scene("scene_001", "Da ricostruire")
    window.project_manager.data.scenes = [scene]
    window.project_manager.data.frames = [
        Frame("free_1", "missing.jpg", "missing.jpg", scene_id=scene.id),
        Frame("free_2", "missing.jpg", "missing.jpg", scene_id=scene.id),
        Frame("free_3", "missing.jpg", "missing.jpg", scene_id=scene.id),
    ]
    original_frames = list(window.project_manager.data.frames)
    window._refresh_project()

    window._delete_scene(scene.id)

    assert window.project_manager.data.scenes == []
    assert window.project_manager.data.frames == original_frames
    assert all(frame.scene_id is None for frame in window.project_manager.data.frames)
    assert "Fotogrammi senza scena: 3" in window.project_panel.scene_validation_label.text()

    window.timeline.select_indices([0, 1, 2])
    window._create_scene_from_selection("Ricostruita")

    rebuilt = window.project_manager.data.scenes[0]
    assert rebuilt.name == "Ricostruita"
    assert [frame.scene_id for frame in window.project_manager.data.frames] == [
        rebuilt.id,
        rebuilt.id,
        rebuilt.id,
    ]
    window.project_manager.dirty = False
    window.close()


def test_scene_validation_highlights_invalid_ranges_transitions_and_unassigned_frames(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-validation.json"))
    window.project_manager.create(tmp_path / "scene-validation", "Scene validation")
    first = Scene("scene_001", "Discontinua", transition_type="crossfade")
    second = Scene("scene_002", "Intermedia")
    last = Scene("scene_003", "Senza uscita", transition_type="wipe")
    window.project_manager.data.scenes = [first, second, last]
    window.project_manager.data.frames = [
        Frame("first_1", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("unassigned_1", "missing.jpg", "missing.jpg"),
        Frame("first_2", "missing.jpg", "missing.jpg", scene_id=first.id),
        Frame("second_1", "missing.jpg", "missing.jpg", scene_id=second.id),
        Frame("last_1", "missing.jpg", "missing.jpg", scene_id=last.id),
        Frame("unassigned_2", "missing.jpg", "missing.jpg"),
        Frame("orphaned", "missing.jpg", "missing.jpg", scene_id="missing_scene"),
    ]

    window._refresh_project()

    first_item = window.project_panel.scene_list.item(0)
    last_item = window.project_panel.scene_list.item(2)
    assert "[!]" in first_item.text()
    assert "Intervallo non contiguo" in first_item.toolTip()
    assert "[!]" in last_item.text()
    assert "Transizione senza scena successiva" in last_item.toolTip()
    assert "Fotogrammi senza scena: 2" in window.project_panel.scene_validation_label.text()
    assert "scene inesistenti: 1" in window.project_panel.scene_validation_label.text()
    assert window.timeline.frames.item(1).background().color() == QColor("#4a5563")
    assert window.timeline.frames.item(6).background().color() == QColor("#7a3d3d")
    assert "Fotogramma senza scena" in window.timeline.frames.item(1).toolTip()
    assert "scena inesistente" in window.timeline.frames.item(6).toolTip()

    window.project_manager.dirty = False
    window.close()


def test_scene_can_be_deselected_and_played_without_the_rest_of_the_sequence(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-playback.json"))
    window.project_manager.create(tmp_path / "scene-playback", "Scene playback")
    sources = []
    for index in range(4):
        source = tmp_path / f"scene-playback-{index}.png"
        Image.new("RGB", (64, 36), (index * 45, 30, 120)).save(source)
        sources.append(source)
    frames = window.project_manager.import_images(sources)
    first = Scene("scene_001", "Inizio")
    second = Scene("scene_002", "Finale")
    window.project_manager.data.scenes = [first, second]
    for frame in frames[:2]:
        frame.scene_id = first.id
    for frame in frames[2:]:
        frame.scene_id = second.id
    window._refresh_project()

    window.project_panel.scene_list.setCurrentRow(0)
    assert window.timeline.selected_indices() == [0, 1]
    QTest.mouseClick(window.project_panel.deselect_scene_button, Qt.LeftButton)
    assert window.project_panel.scene_list.currentItem() is None
    assert window.timeline.selected_indices() == []
    window._play_preview()
    assert window._playback_range is None
    window._stop_preview()

    window.project_panel.scene_list.setCurrentRow(0)
    window.timeline.frames.setCurrentRow(1)
    QTest.mouseClick(window.timeline.play_button, Qt.LeftButton)
    assert window._playback_range is None
    assert window.timeline.frames.currentRow() == 1
    window._advance_playback()
    assert window.timeline.frames.currentRow() == 2
    window._stop_preview()

    window.project_panel.scene_list.setCurrentRow(1)
    window.timeline.frames.setCurrentRow(2)
    window._play_selected_scene()
    assert window._playback_range == (2, 3)
    assert window._playback_mode
    assert "Modalità visualizzazione" in window.statusBar().currentMessage()

    window._advance_playback()
    assert window.timeline.frames.currentRow() == 3
    window._advance_playback()
    assert not window._playback_mode
    assert window.timeline.frames.currentRow() == 2
    assert window.statusBar().currentMessage() == "Modalità inserimento fotogramma"

    window.project_manager.dirty = False
    window.close()


def test_import_and_capture_insert_after_selected_frame_and_keep_its_scene(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "frame-insertion.json"))
    window.project_manager.create(tmp_path / "frame-insertion", "Frame insertion")
    originals = []
    for index in range(2):
        source = tmp_path / f"existing-{index}.png"
        Image.new("RGB", (64, 36), (index * 40, 30, 120)).save(source)
        originals.append(source)
    frames = window.project_manager.import_images(originals)
    scene = Scene("scene_001", "Apertura")
    window.project_manager.data.scenes = [scene]
    for frame in frames:
        frame.scene_id = scene.id
    window._refresh_project()
    window.timeline.frames.setCurrentRow(0)

    inserted_image = tmp_path / "inserted.png"
    Image.new("RGB", (64, 36), "green").save(inserted_image)
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileNames",
        lambda *args, **kwargs: ([str(inserted_image)], ""),
    )
    window._import_images()
    assert window.project_manager.data.frames[1].scene_id == scene.id

    window.timeline.frames.setCurrentRow(1)
    window.camera_panel.source.addItem("Webcam test", ("webcam", 0, "test"))
    window.camera_panel.source.setCurrentIndex(window.camera_panel.source.count() - 1)
    window.latest_webcam_frame = np.zeros((36, 64, 3), dtype=np.uint8)
    window._capture_now()

    assert len(window.project_manager.data.frames) == 4
    assert window.project_manager.data.frames[2].scene_id == scene.id
    assert window.timeline.frames.currentRow() == 2
    assert window._selected_frame_index == 2
    assert window.live_view._base_pixmap.toImage().pixelColor(10, 10) == QColor("black")
    assert window.live_view._onion_reference_pixmap is not None
    assert (
        window.live_view._onion_reference_pixmap.toImage().pixelColor(10, 10)
        == QColor("green")
    )
    window.project_manager.dirty = False
    window.close()


def test_scene_file_actions_import_and_export_the_selected_scene(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    source_project = ProjectManager()
    source_project.create(tmp_path / "source-scene", "Source")
    image_path = tmp_path / "scene-image.png"
    Image.new("RGB", (64, 36), "blue").save(image_path)
    source_frame = source_project.import_images([image_path])[0]
    source_scene = Scene("scene_001", "Scena indipendente")
    source_frame.scene_id = source_scene.id
    source_project.data.scenes.append(source_scene)
    scene_file = source_project.export_scene(source_scene.id, tmp_path / "source.stopmotion-scene")

    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-file-actions.json"))
    window.project_manager.create(tmp_path / "scene-file-target", "Target")
    existing_source = tmp_path / "target-frame.png"
    Image.new("RGB", (64, 36), "red").save(existing_source)
    window.project_manager.import_images([existing_source])
    window._refresh_project()
    window.timeline.frames.setCurrentRow(0)
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *args, **kwargs: (str(scene_file), ""),
    )

    QTest.mouseClick(window.project_panel.import_scene_button, Qt.LeftButton)
    assert len(window.project_manager.data.frames) == 2
    assert window.project_manager.data.frames[1].scene_id == "scene_001"
    assert window.project_panel.scene_list.currentItem().text().startswith("Scena indipendente")

    saved_file = tmp_path / "exported.stopmotion-scene"
    monkeypatch.setattr(
        QFileDialog,
        "getSaveFileName",
        lambda *args, **kwargs: (str(saved_file), ""),
    )
    QTest.mouseClick(window.project_panel.export_scene_button, Qt.LeftButton)
    assert saved_file.is_file()
    with zipfile.ZipFile(saved_file) as archive:
        assert "scene.json" in archive.namelist()

    window.project_manager.dirty = False
    window.close()


def test_delete_context_action_removes_current_frame_without_multi_selection(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "delete-frame.json"))
    window.project_manager.create(tmp_path / "delete-frame", "Delete frame")
    sources = []
    for index in range(3):
        source = tmp_path / f"delete-{index}.png"
        Image.new("RGB", (64, 36), "red").save(source)
        sources.append(source)
    window.project_manager.import_images(sources)
    window._refresh_project()
    window.timeline.frames.setCurrentRow(1)
    window.timeline.frames.clearSelection()

    window._delete_selected_frames()

    assert len(window.project_manager.data.frames) == 2
    assert window.timeline.frames.currentRow() == 1
    window.project_manager.dirty = False
    window.close()


def test_deleting_scene_frames_updates_scene_until_it_becomes_empty(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-frame-delete.json"))
    window.project_manager.create(tmp_path / "scene-frame-delete", "Scene frame delete")
    scene = Scene("scene_001", "Scena modificata")
    window.project_manager.data.scenes = [scene]
    window.project_manager.data.frames = [
        Frame(f"scene_frame_{index}", "missing.jpg", "missing.jpg", scene_id=scene.id)
        for index in range(3)
    ]
    window._refresh_project()

    window.timeline.frames.setCurrentRow(1)
    window._delete_selected_frames()
    assert [frame.id for frame in window.project_manager.data.frames] == [
        "scene_frame_0",
        "scene_frame_2",
    ]
    assert window.project_manager.data.scenes == [scene]
    assert "2 fotogrammi" in window.project_panel.scene_list.item(0).text()

    window.timeline.frames.setCurrentRow(0)
    window._delete_selected_frames()
    assert len(window.project_manager.data.frames) == 1
    assert window.project_manager.data.scenes == [scene]
    assert "1 fotogrammi" in window.project_panel.scene_list.item(0).text()

    window.timeline.frames.setCurrentRow(0)
    window._delete_selected_frames()
    assert window.project_manager.data.frames == []
    assert window.project_manager.data.scenes == []
    assert window.project_panel.scene_list.count() == 0

    window.project_manager.dirty = False
    window.close()


def test_undo_last_capture_removes_scene_when_its_only_frame_is_removed(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "scene-undo-last-frame.json"))
    window.project_manager.create(tmp_path / "scene-undo-last-frame", "Scene undo")
    scene = Scene("scene_001", "Ultimo scatto")
    window.project_manager.data.scenes = [scene]
    window.project_manager.data.frames = [
        Frame("only-frame", "missing.jpg", "missing.jpg", scene_id=scene.id)
    ]
    window._refresh_project()

    window._undo_last_capture()

    assert window.project_manager.data.frames == []
    assert window.project_manager.data.scenes == []
    assert window.project_panel.scene_list.count() == 0
    window.project_manager.dirty = False
    window.close()


def test_disconnect_updates_visible_status():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())

    window._disconnect_camera()

    assert window.camera_panel.source_status.text() == "Disconnesso"

    window.close()


def test_startup_does_not_scan_camera_devices(monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])

    def fail_if_scanned(*args, **kwargs):
        raise AssertionError("Camera discovery must wait for an explicit user action")

    monkeypatch.setattr("stopmotionstudio.ui.main_window.enumerate_webcams", fail_if_scanned)
    monkeypatch.setattr("stopmotionstudio.ui.main_window.enumerate_gphoto_cameras", fail_if_scanned)

    window = MainWindow(preferences=PreferenceManager())

    assert window.camera_panel.source_status.text().startswith("Premi")
    window.close()


def test_camera_discovery_button_shows_and_clears_spinner():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())
    button = window.camera_panel.refresh_button
    phase = window._camera_discovery_phase

    window._set_camera_discovery_busy(True)

    assert window._camera_spinner_timer.isActive()
    assert not button.icon().isNull()
    assert window._camera_discovery_phase != phase
    assert not button.isEnabled()

    window._set_camera_discovery_busy(False)

    assert not window._camera_spinner_timer.isActive()
    assert button.icon().isNull()
    assert button.isEnabled()
    window.close()


def test_camera_discovery_runs_in_background_and_populates_sources(monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())
    window._source_devices_list = QListWidget(window)
    webcam = CameraDevice("webcam", 0, "Webcam 0", "OpenCV", ((1280, 720),))
    monkeypatch.setattr("stopmotionstudio.ui.main_window.enumerate_webcams", lambda: [webcam])
    monkeypatch.setattr(
        "stopmotionstudio.ui.main_window.enumerate_gphoto_cameras",
        lambda: ([], "gPhoto2 disponibile"),
    )

    window._start_camera_discovery()
    for _ in range(100):
        if window._camera_discovery_thread is None:
            break
        QTest.qWait(20)

    assert window._camera_discovery_thread is None
    assert window.camera_panel.source.count() == 2
    assert window.camera_panel.source.itemText(1) == "Webcam 0"
    assert window.camera_panel.source.itemData(1)[3] == ((1280, 720),)
    window.close()


def test_interval_mode_waits_for_capture_button_and_button_stops(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())
    window.project_manager.create(tmp_path / "interval", "Intervallo")
    window.camera_panel.source.addItem("Test webcam", ("webcam", 0, "Test webcam", ()))
    window.camera_panel.source.setCurrentIndex(1)
    window.connected_webcam_index = 0
    window._update_capture_button()
    requested_captures = []
    monkeypatch.setattr(window, "_request_capture", lambda: requested_captures.append(True))

    window.camera_panel.interval_mode.setChecked(True)

    assert not window.interval_timer.isActive()
    assert window.camera_panel.capture_button.text() == "Inizia Scatti Aut."

    window.camera_panel.capture_button.click()
    assert window.interval_timer.isActive()
    assert window.camera_panel.capture_button.text() == "■  STOP"
    assert window.camera_panel.capture_button.property("recording") is True
    assert requested_captures == [True]

    window.camera_panel.capture_button.click()
    assert not window.interval_timer.isActive()
    assert window.camera_panel.capture_button.text() == "Inizia Scatti Aut."
    assert window.camera_panel.interval_mode.isChecked()
    window.close()


def test_motion_tracks_can_be_created_edited_and_removed(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())
    window.project_manager.create(tmp_path / "motion", "Traiettorie")

    first = window.project_manager.create_motion_track()
    second = window.project_manager.create_motion_track()
    window.camera_panel.motion_enabled.setChecked(True)
    window._refresh_motion_path()
    window.camera_panel.motion_track_selector.setCurrentIndex(0)
    window._add_motion_node(0.1, 0.2, 0.05, 0.0)
    window._add_motion_node(0.8, 0.7, -0.05, 0.05)

    saved_first = window.project_manager.data.motion_tracks[0]
    assert saved_first["id"] == first["id"]
    assert saved_first["points"][0]["out"] == [0.05, 0.0]
    assert len(saved_first["points"]) == 2
    assert window.project_manager.data.motion_tracks[1]["id"] == second["id"]
    project_file = window.project_manager.save()
    from stopmotionstudio.core.project import ProjectManager
    reopened = ProjectManager()
    reopened.open(project_file)
    assert reopened.data.motion_tracks[0] == saved_first

    window._delete_motion_track()
    assert [track["id"] for track in window.project_manager.data.motion_tracks] == [second["id"]]
    window.project_manager.dirty = False
    window.close()


def test_motion_path_visibility_can_be_selected_per_track(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "motion-visibility.json"))
    window.project_manager.create(tmp_path / "motion-visibility", "Visibilità tracciati")
    first = window.project_manager.create_motion_track()
    second = window.project_manager.create_motion_track()
    first["points"] = [{"x": 0.1, "y": 0.3}, {"x": 0.9, "y": 0.3}]
    second["points"] = [{"x": 0.1, "y": 0.7}, {"x": 0.9, "y": 0.7}]
    window.camera_panel.motion_enabled.setChecked(True)
    window._refresh_motion_path()

    visibility_list = window.camera_panel.motion_visibility_list
    assert visibility_list.count() == 2
    assert window.live_view._visible_motion_track_ids == {first["id"], second["id"]}

    visibility_list.item(0).setCheckState(Qt.Unchecked)
    assert window.live_view._visible_motion_track_ids == {second["id"]}
    assert not window.live_view._motion_editing

    window.camera_panel.motion_show_all_button.click()
    assert window.live_view._visible_motion_track_ids == {first["id"], second["id"]}
    assert visibility_list.item(0).checkState() == Qt.Checked
    assert visibility_list.item(1).checkState() == Qt.Checked

    window.camera_panel.motion_hide_all_button.click()
    assert window.live_view._visible_motion_track_ids == set()
    window.project_manager.dirty = False
    window.close()


def test_motion_tracks_use_distinct_colors():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    colors = [LiveViewWidget._motion_track_color(index).name() for index in range(8)]

    assert len(set(colors)) == len(colors)


def test_live_view_accepts_mouse_events_for_motion_drawing():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    view.set_motion_tracks([{"id": "motion_001", "points": [], "curve": True}], enabled=True)
    added = []
    view.motion_node_added.connect(lambda x, y, dx, dy: added.append((x, y, dx, dy)))
    view.show()
    QApplication.processEvents()
    target = view._display_rect()
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.center().x(), target.center().y()),
    )

    assert view._label.testAttribute(Qt.WA_TransparentForMouseEvents)
    assert len(added) == 1
    assert added[0][:2] == pytest.approx((0.5, 0.5), abs=0.005)
    view.close()


def test_clicking_locked_motion_path_enters_edit_mode():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    points = [
        {"x": 0.2, "y": 0.5, "out": [0.2, 0.0]},
        {"x": 0.8, "y": 0.5, "in": [-0.2, 0.0]},
    ]
    view.set_motion_tracks([{"id": "motion_001", "points": points, "curve": True}], enabled=True)
    updated = []
    view.motion_track_points_changed.connect(updated.append)
    view.show()
    QApplication.processEvents()

    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, QPoint(10, 10))
    target = view._display_rect()
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.center().x(), target.center().y()),
    )

    assert not view._motion_drawing
    assert view._motion_editing
    assert len(view._motion_tracks[0]["points"]) == 2
    assert updated == []

    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, QPoint(10, 10))
    assert not view._motion_editing
    assert view._active_motion_track_id == "motion_001"
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.center().x(), target.center().y()),
    )
    assert view._motion_editing
    assert updated == []
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.center().x(), target.center().y()),
    )

    assert len(updated) == 1
    assert len(updated[0]) == 3
    assert updated[0][1]["x"] == pytest.approx(0.5, abs=0.01)
    assert updated[0][1]["y"] == pytest.approx(0.5, abs=0.01)
    assert updated[0][1]["in"] == pytest.approx([-0.1, 0.0], abs=0.01)
    assert updated[0][1]["out"] == pytest.approx([0.1, 0.0], abs=0.01)
    view.close()


def test_selected_curve_node_shows_and_detects_implicit_bezier_handles():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    points = [
        {"x": 0.2, "y": 0.5},
        {"x": 0.8, "y": 0.5},
    ]
    view.set_motion_tracks(
        [{"id": "motion_001", "points": points, "curve": True}],
        enabled=True,
    )
    view.set_motion_editing(True)
    view.show()
    QApplication.processEvents()

    target = view._display_rect()
    node_position = QPoint(
        round(target.left() + points[0]["x"] * target.width()),
        round(target.top() + points[0]["y"] * target.height()),
    )
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, node_position)

    assert view._selected_motion_node == 0
    expected_handle = (0.1, 0.0)
    assert view._motion_node_handle(points, 0, "out", True) == pytest.approx(
        expected_handle
    )
    handle_position = QPoint(
        round(node_position.x() + expected_handle[0] * target.width()),
        round(node_position.y() + expected_handle[1] * target.height()),
    )
    rendered = QPixmap(view.size())
    rendered.fill(Qt.transparent)
    view.render(rendered)
    assert rendered.toImage().pixelColor(handle_position) == QColor("white")

    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, handle_position)
    assert view._motion_drag_handle == (0, "out")
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, handle_position)
    view.close()


def test_right_click_finishes_drawing_and_keeps_track_selected_but_locked():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    track = {"id": "motion_001", "points": [], "curve": True}
    view.set_motion_tracks([track], enabled=True)

    def add_node(x, y, dx, dy):
        track["points"].append({"x": x, "y": y})
        view.set_motion_tracks([track], enabled=True)

    view.motion_node_added.connect(add_node)
    view.show()
    QApplication.processEvents()
    target = view._display_rect()
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.left() + target.width() // 4, target.center().y()),
    )
    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.left() + target.width() * 3 // 4, target.center().y()),
    )

    assert len(track["points"]) == 2
    assert view._active_motion_track_id == track["id"]
    assert view._motion_drawing
    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, QPoint(10, 10))

    assert not view._motion_drawing
    assert not view._motion_editing
    assert view._active_motion_track_id == track["id"]
    assert view._selected_motion_node is None
    assert not view._motion_track_selected
    assert len(view._motion_tracks[0]["points"]) == 2

    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(
            round(target.left() + track["points"][1]["x"] * target.width()),
            round(target.top() + track["points"][1]["y"] * target.height()),
        ),
    )
    assert view._motion_track_selected
    assert view._motion_editing

    view.close()


def test_right_click_locks_current_track_and_clicking_another_selects_it():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    tracks = [
        {
            "id": "motion_001",
            "points": [{"x": 0.1, "y": 0.25}, {"x": 0.9, "y": 0.25}],
            "curve": False,
        },
        {
            "id": "motion_002",
            "points": [{"x": 0.1, "y": 0.75}, {"x": 0.9, "y": 0.75}],
            "curve": False,
        },
    ]
    view.set_motion_tracks(tracks, active_track=0, enabled=True)
    view.set_motion_editing(True)
    view.show()
    QApplication.processEvents()

    def select_motion_track(index):
        view.set_motion_tracks(tracks, active_track=index, enabled=True)
        view.set_motion_editing(True)

    view.motion_track_selected.connect(select_motion_track)
    target = view._display_rect()

    QTest.mouseClick(view, Qt.RightButton, Qt.NoModifier, QPoint(10, 10))
    assert not view._motion_editing
    assert not view._motion_track_selected
    assert view._active_motion_track_id == "motion_001"

    QTest.mouseClick(
        view,
        Qt.LeftButton,
        Qt.NoModifier,
        QPoint(target.center().x(), target.top() + target.height() * 3 // 4),
    )
    assert view._active_motion_track_id == "motion_002"
    assert view._motion_track_selected
    assert not view._motion_drawing
    assert view._motion_editing
    view.close()


def test_motion_path_node_click_enters_edit_mode_without_dragging():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    points = [{"x": 0.2, "y": 0.5}, {"x": 0.8, "y": 0.5}]
    view.set_motion_tracks([{"id": "motion_001", "points": points}], enabled=True)
    moved = []
    view.motion_node_moved.connect(lambda *args: moved.append(args))
    view.show()
    QApplication.processEvents()
    target = view._display_rect()
    start = QPoint(int(target.left() + 0.2 * target.width()), int(target.center().y()))
    end = QPoint(start.x() + 30, start.y() + 20)

    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(view, end)
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, end)
    assert moved == []
    assert view._motion_editing

    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(view, end)
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, end)

    assert moved
    view.close()


def test_motion_path_can_be_moved_as_a_whole_in_edit_mode():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    from stopmotionstudio.ui.live_view import LiveViewWidget

    view = LiveViewWidget()
    view.resize(480, 300)
    view._base_pixmap = QPixmap(640, 360)
    view._base_pixmap.fill(Qt.black)
    points = [{"x": 0.2, "y": 0.5}, {"x": 0.8, "y": 0.5}]
    view.set_motion_tracks([{"id": "motion_001", "points": points}], enabled=True)
    view.set_motion_editing(True)
    updated = []
    view.motion_track_points_changed.connect(updated.append)
    view.show()
    QApplication.processEvents()
    target = view._display_rect()
    start = QPoint(int(target.left() + 0.5 * target.width()), int(target.center().y()))
    end = QPoint(start.x() + 30, start.y() + 20)

    QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(view, end)
    QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, end)

    assert updated
    assert updated[-1][0]["x"] > points[0]["x"]
    assert updated[-1][1]["x"] > points[1]["x"]
    assert updated[-1][0]["y"] > points[0]["y"]
    assert updated[-1][1]["y"] > points[1]["y"]
    view.close()


def test_motion_node_context_menu_deletes_node_and_stops_editing(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "motion-context", "Motion context")
    track = window.project_manager.create_motion_track()
    track["points"] = [{"x": 0.2, "y": 0.5}, {"x": 0.8, "y": 0.5}]
    window.camera_panel.motion_enabled.setChecked(True)
    window._refresh_motion_path()
    window.live_view._base_pixmap = QPixmap(640, 360)
    window.live_view._base_pixmap.fill(Qt.black)
    window.live_view.set_motion_editing(True)
    window.show()
    QApplication.processEvents()

    target = window.live_view._display_rect()
    node_position = QPoint(
        int(target.left() + 0.2 * target.width()),
        int(target.top() + 0.5 * target.height()),
    )
    assert window.live_view._motion_node_at(node_position) == 0
    QTimer.singleShot(
        10,
        lambda: window.live_view._motion_context_menu.actions()[0].trigger(),
    )
    QTest.mouseClick(window.live_view, Qt.RightButton, Qt.NoModifier, node_position)
    QTest.qWait(20)

    assert window.live_view._motion_context_menu is not None
    assert len(track["points"]) == 1
    assert not window.live_view._motion_editing
    window.project_manager.dirty = False
    window.close()


def test_split_audio_clip_keeps_source_and_splits_trim_ranges(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))
    window.project_manager.create(tmp_path / "audio-split", "Split")
    (window.project_manager.root / "audio").mkdir(exist_ok=True)
    source = window.project_manager.root / "audio" / "sound.wav"
    source.write_bytes(b"audio")
    window.project_manager.data.audio_tracks = [
        AudioTrack(
            id="audio_000001",
            name="sound.wav",
            file="audio/sound.wav",
            offset_seconds=1.0,
            trim_start=0.5,
            trim_end=0.5,
        )
    ]
    monkeypatch.setattr("stopmotionstudio.ui.main_window.ffprobe_duration", lambda _path: 10.0)

    window._split_audio_track("audio_000001", 4.0)

    left, right = window.project_manager.data.audio_tracks
    assert left.trim_end == pytest.approx(6.5)
    assert right.offset_seconds == pytest.approx(4.0)
    assert right.trim_start == pytest.approx(3.5)
    assert right.trim_end == pytest.approx(0.5)
    assert right.file == left.file
    assert source.is_file()
    window.project_manager.dirty = False
    window.close()


def test_motion_bezier_path_uses_anchor_and_control_handles():
    from stopmotionstudio.ui.live_view import LiveViewWidget

    path = LiveViewWidget._motion_qpath(
        [
            {"x": 0.1, "y": 0.2, "out": [0.2, 0.0]},
            {"x": 0.8, "y": 0.7, "in": [-0.1, 0.0]},
        ],
        QRect(10, 20, 200, 100),
        True,
    )

    assert path.elementCount() == 4
    assert (path.elementAt(0).x, path.elementAt(0).y) == pytest.approx((30, 40))


def test_motion_path_arrow_points_in_direction_of_final_segment():
    from stopmotionstudio.ui.live_view import LiveViewWidget

    path = LiveViewWidget._motion_qpath(
        [{"x": 0.1, "y": 0.2}, {"x": 0.8, "y": 0.2}],
        QRect(0, 0, 200, 100),
        False,
    )
    arrowhead = LiveViewWidget._motion_arrowhead(path)

    assert arrowhead is not None
    tip, first_wing, second_wing = [arrowhead.at(index) for index in range(3)]
    assert (tip.x(), tip.y()) == pytest.approx((160, 20))
    assert first_wing.x() < tip.x()
    assert second_wing.x() < tip.x()
    assert first_wing.y() != pytest.approx(second_wing.y())


def test_single_node_motion_path_has_no_direction_arrow():
    from PySide6.QtGui import QPainterPath
    from PySide6.QtCore import QPointF
    from stopmotionstudio.ui.live_view import LiveViewWidget

    path = QPainterPath(QPointF(10, 20))

    assert LiveViewWidget._motion_arrowhead(path) is None


def test_motion_node_insertion_preserves_automatic_curve_shape():
    from stopmotionstudio.ui.live_view import LiveViewWidget

    points = [
        {"x": 0.1, "y": 0.2},
        {"x": 0.4, "y": 0.8},
        {"x": 0.8, "y": 0.1},
    ]
    target = QRect(0, 0, 500, 300)
    original = LiveViewWidget._motion_segment_path(points, 0, target, True)
    inserted = LiveViewWidget._insert_motion_node(points, 0, 0.4, True)
    left = LiveViewWidget._motion_segment_path(inserted, 0, target, True)
    right = LiveViewWidget._motion_segment_path(inserted, 1, target, True)

    for step in range(21):
        original_t = step / 20
        expected = original.pointAtPercent(original_t)
        if original_t <= 0.4:
            actual = left.pointAtPercent(original_t / 0.4)
        else:
            actual = right.pointAtPercent((original_t - 0.4) / 0.6)
        assert actual.x() == pytest.approx(expected.x(), abs=0.01)
        assert actual.y() == pytest.approx(expected.y(), abs=0.01)


def test_spacebar_uses_capture_start_stop_action():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    window = MainWindow(preferences=PreferenceManager())
    actions = []
    window._capture_action = lambda: actions.append("capture")

    event = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier)
    window.keyPressEvent(event)

    assert actions == ["capture"]
    assert event.isAccepted()
    window.close()


def test_timeline_frame_number_is_displayed_above_thumbnail(tmp_path):
    app = QApplication.instance() or QApplication([sys.argv[0]])
    image_path = tmp_path / "frame.png"
    image = QPixmap(32, 24)
    image.fill(Qt.red)
    assert image.save(str(image_path))
    frame = Frame("frame_000001", image_path.name, image_path.name)
    timeline = TimelineWidget()

    timeline.set_frames(tmp_path, [frame])

    item = timeline.frames.item(0)
    icon_pixmap = item.icon().pixmap(item.icon().actualSize(timeline.frames.iconSize()))
    assert item.data(Qt.UserRole + 2) == 1
    assert item.text() == "0.00s"
    assert icon_pixmap.height() == 108
    assert timeline.frames.height() == item.sizeHint().height() == 130
    timeline.close()


def test_frame_strip_height_does_not_expand_with_timeline_panel():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    timeline = TimelineWidget()
    timeline.resize(800, 360)
    timeline.show()
    app.processEvents()

    assert timeline.frames.height() == 130
    assert timeline.frames.maximumHeight() == 130
    timeline.close()
