"""Main application window for StopMotion Studio."""

from PySide6.QtCore import Qt, QTimer, QSettings, QByteArray, QUrl, QThread, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPixmap, QPainter, QPen
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QMenu,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSplitter,
    QToolBar,
    QVBoxLayout,
    QHBoxLayout,
    QWidget,
)

from pathlib import Path
import json
import cv2
import os
import shutil
import subprocess
from copy import deepcopy

from ..core.project import PROJECT_FILE, ProjectManager, Frame, AudioTrack, Scene
from ..core.history import ProjectHistory
from ..core.camera import GPhotoCamera, enumerate_gphoto_cameras, enumerate_webcams, mirror_frame
from ..core.live_capture import LiveCaptureThread
from ..core.motion_track import analyze_motion
from ..core.playback import frame_duration_seconds
from ..core.audio import ffprobe_duration
from .camera_panel import CameraPanel
from .live_view import LiveViewWidget
from .flicker_dialog import FlickerDialog
from .image_editor_dialog import ImageEditorDialog
from .audio_studio_dialog import AudioStudioDialog
from .export_dialog import ExportDialog
from .help_dialog import UserManualDialog
from .scene_transition_dialog import SceneTransitionDialog
from .preferences_dialog import PreferencesDialog
from .theme import apply_modern_theme
from ..core.preferences import PreferenceManager
from ..resources import application_icon
from .project_panel import ProjectPanel
from .timeline import TimelineWidget


class CameraDiscoveryThread(QThread):
    completed = Signal(object, object, str)
    failed = Signal(str)

    def run(self) -> None:
        try:
            webcams = enumerate_webcams()
            dslrs, gphoto_status = enumerate_gphoto_cameras()
        except (OSError, RuntimeError, cv2.error) as error:
            self.failed.emit(str(error))
            return
        self.completed.emit(webcams, dslrs, gphoto_status)


class MainWindow(QMainWindow):
    def __init__(self, parent=None, preferences: PreferenceManager | None = None):
        super().__init__(parent)
        self.setWindowTitle("StopMotion Studio")
        self.setWindowIcon(application_icon())
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)

        self.preferences = preferences or PreferenceManager()
        self.preferences.load()
        self.preferences.data["last_directory"] = str(Path.home())
        self.settings = QSettings("StopMotion Studio", "StopMotionStudio")
        self._layout_reset_requested = False
        self._capture_actions = []
        self._camera_discovery_thread: CameraDiscoveryThread | None = None
        self._camera_discovery_buttons: list[QPushButton] = []
        self._camera_discovery_phase = 0
        self.project_manager = ProjectManager()
        self._motion_visibility_project_root: Path | None = None
        self.project_history = ProjectHistory()
        self._clipboard_frames: list[Frame] = []
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(60_000)
        self.autosave_timer.timeout.connect(self._autosave)
        self.live_thread: LiveCaptureThread | None = None
        self.connected_webcam_index: int | None = None
        self.latest_webcam_frame = None
        self.gphoto_camera = GPhotoCamera()
        self._selected_frame_index = -1
        self._motion_track_mode = False
        self._onion_colors = {
            "previous": QColor("#ff3b30"),
            "second": QColor("#ff9500"),
            "next": QColor("#34c759"),
        }
        self.delay_timer = QTimer(self)
        self.delay_timer.setSingleShot(True)
        self.delay_timer.timeout.connect(self._capture_now)
        self.interval_timer = QTimer(self)
        self.interval_timer.timeout.connect(self._request_capture)
        self.playback_timer = QTimer(self)
        self.playback_timer.timeout.connect(self._advance_playback)
        self._playback_paused = False
        self._playback_mode = False
        self._playback_resume_index: int | None = None
        self._playback_range: tuple[int, int] | None = None
        self._capture_in_progress = False
        self._preview_audio_players: dict[str, tuple[QMediaPlayer, QAudioOutput]] = {}
        self._preview_audio_durations: dict[tuple[str, int, int], float] = {}
        self._camera_spinner_timer = QTimer(self)
        self._camera_spinner_timer.setInterval(70)
        self._camera_spinner_timer.timeout.connect(self._animate_camera_discovery)

        self._build_menu()
        self._build_toolbar()
        self._build_central_layout()
        self._build_status_bar()
        self._restore_layout()
        self.center_splitter.setHandleWidth(7)

    def _build_menu(self) -> None:
        menubar = self.menuBar()

        menus = {
            "File": [
                "Nuovo progetto",
                "Apri progetto…",
                "__recent_projects__",
                "Salva",
                "Salva con nome…",
                None,
                "Esci",
            ],
            "Modifica": ["Annulla", "Ripristina", None, "Taglia", "Copia", "Incolla", None, "Editing immagini", "Preferenze"],
            "Progetto": ["Importa immagini…", "Proprietà del progetto", "Gestisci cartelle", None, "Chiudi progetto"],
            "Fotocamera": ["Rileva dispositivi", "Connetti", "Disconnetti", None, "Registra", "Live View"],
            "Animazione": ["Scatta", "Scatto a intervalli", "Annulla ultimo scatto", None, "Analisi flicker", "Motion Path", "Impostazioni acquisizione"],
            "Timeline": ["Fotogramma precedente", "Fotogramma successivo", None, "Elimina fotogramma/selezione", "Duplica selezione", "Zoom timeline"],
            "Audio": ["Importa audio", "Registra audio", "Gestisci tracce", "Apri Audio Studio"],
            "Esporta": ["Esporta animazione…", "Esporta video…", "Esporta GIF…", "Esporta sequenza immagini…"],
            "Visualizza": ["Tema chiaro", "Tema scuro", None, "Riproduci anteprima", "Pausa", "Stop", "Schermo intero", "Ripristina layout"],
            "Aiuto": ["Guida", "Informazioni su StopMotion Studio"],
        }

        for menu_name, entries in menus.items():
            menu = menubar.addMenu(menu_name)
            for entry in entries:
                if entry is None:
                    menu.addSeparator()
                elif entry == "__recent_projects__":
                    self.recent_projects_menu = menu.addMenu("Progetti recenti")
                else:
                    action = menu.addAction(entry)
                    if entry == "Scatta":
                        self._capture_actions.append(action)
                    handler = self._phase2_action_handler(entry)
                    action.triggered.connect(handler)

        self._refresh_recent_projects_menu()
        self.findChild(QWidget)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Strumenti principali", self)
        toolbar.setMovable(False)
        toolbar.setObjectName("mainToolbar")
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        actions = [
            ("Nuovo", "Nuovo progetto"),
            ("Apri", "Apri progetto"),
            ("Salva", "Salva progetto"),
            ("Connetti", "Connetti fotocamera"),
            ("Scatta", "Scatta fotogramma"),
            ("Play", "Riproduci anteprima"),
            ("Pause", "Pausa anteprima"),
            ("Stop", "Stop anteprima"),
            ("Fullscreen", "Schermo intero"),
        ]
        for label, message in actions:
            action = toolbar.addAction(label)
            if label == "Scatta":
                self._capture_actions.append(action)
            if label in {"Nuovo", "Apri", "Salva"}:
                handler = self._phase2_action_handler(message)
                action.triggered.connect(handler)
            elif label == "Connetti":
                action.triggered.connect(self._connect_camera)
            elif label == "Scatta":
                action.triggered.connect(self._capture_action)
            elif label == "Play":
                action.triggered.connect(self._play_preview)
            elif label == "Pause":
                action.triggered.connect(self._pause_preview)
            elif label == "Stop":
                action.triggered.connect(self._stop_preview)
            elif label == "Fullscreen":
                action.triggered.connect(self._toggle_fullscreen_preview)
            else:
                action.triggered.connect(lambda checked=False, text=message: self._announce(text))

    def _build_central_layout(self) -> None:
        main_splitter = QSplitter(Qt.Horizontal)

        self.project_panel = ProjectPanel()
        self.project_panel.setMinimumWidth(230)
        self.project_panel.setMaximumWidth(520)

        center_splitter = QSplitter(Qt.Vertical)
        self.live_view = LiveViewWidget()
        self.timeline = TimelineWidget()
        timeline = self.timeline
        timeline.setMinimumHeight(max(190, timeline.minimumSizeHint().height()))
        center_splitter.addWidget(self.live_view)
        center_splitter.addWidget(timeline)
        center_splitter.setStretchFactor(0, 4)
        center_splitter.setStretchFactor(1, 1)
        center_splitter.setSizes([470, 240])
        center_splitter.setChildrenCollapsible(False)

        self.camera_panel = CameraPanel()
        self.camera_panel.setMinimumWidth(260)
        self.camera_panel.setMaximumWidth(520)

        main_splitter.addWidget(self.project_panel)
        main_splitter.addWidget(center_splitter)
        main_splitter.addWidget(self.camera_panel)
        main_splitter.setSizes([230, 760, 260])
        self.main_splitter = main_splitter
        self.center_splitter = center_splitter
        main_splitter.setChildrenCollapsible(False)

        self.timeline.frame_selected.connect(self._show_selected_frame)
        self.timeline.order_changed.connect(self._sync_timeline_order)
        self.timeline.frames.frames_dropped_on_scene.connect(self._move_frames_to_scene)
        self.project_panel.scene_list.currentRowChanged.connect(self._select_scene_in_timeline)
        self.project_panel.scene_list.model().rowsMoved.connect(
            lambda *args: self._reorder_scenes_from_list()
        )
        self.project_panel.scene_list.customContextMenuRequested.connect(self._show_scene_context_menu)
        self.project_panel.import_scene_button.clicked.connect(self._import_scene)
        self.project_panel.export_scene_button.clicked.connect(self._export_selected_scene)
        self.project_panel.create_scene_button.clicked.connect(
            lambda checked=False: self._create_scene_after_selected()
        )
        self.project_panel.play_scene_button.clicked.connect(self._play_selected_scene)
        self.project_panel.deselect_scene_button.clicked.connect(self._deselect_scene)
        self.timeline.first_button.clicked.connect(self._first_frame)
        self.timeline.previous_second_button.clicked.connect(self._previous_second)
        self.timeline.previous_button.clicked.connect(self._previous_frame)
        self.timeline.play_button.clicked.connect(self._play_preview)
        self.timeline.stop_button.clicked.connect(self._stop_preview)
        self.timeline.next_button.clicked.connect(self._next_frame)
        self.timeline.next_second_button.clicked.connect(self._next_second)
        self.timeline.last_button.clicked.connect(self._last_frame)
        self.project_panel.fps.currentTextChanged.connect(self._fps_changed)
        self.project_panel.width.valueChanged.connect(self._size_changed)
        self.project_panel.height.valueChanged.connect(self._size_changed)
        self.project_panel.loop.toggled.connect(self._loop_changed)
        self.project_panel.speed.currentIndexChanged.connect(self._playback_settings_changed)

        self.camera_panel.refresh_button.clicked.connect(self._open_source_dialog)
        self.camera_panel.connect_button.clicked.connect(self._connect_camera)
        self.camera_panel.disconnect_button.clicked.connect(self._disconnect_camera)
        self.camera_panel.capture_button.clicked.connect(self._capture_webcam)
        self.camera_panel.brightness.valueChanged.connect(self._change_brightness)
        self.camera_panel.contrast.valueChanged.connect(self._change_contrast)
        self.camera_panel.resolution.currentIndexChanged.connect(self._change_resolution)
        self.camera_panel.mirror.toggled.connect(self._update_webcam_preview)
        self.camera_panel.undo_button.clicked.connect(self._undo_last_capture)
        self.camera_panel.interval_mode.toggled.connect(self._toggle_interval_capture)
        self.camera_panel.interval_mode.toggled.connect(self._update_capture_button)
        self.camera_panel.onion_enabled.toggled.connect(self._refresh_onion_skin)
        self.camera_panel.onion_compare.toggled.connect(self._set_comparison_mode)
        self.camera_panel.onion_difference.toggled.connect(self._set_difference_mode)
        self.camera_panel.onion_blend.toggled.connect(self._set_blend_mode)
        self.camera_panel.blend_current_weight.valueChanged.connect(self._set_blend_current_weight)
        self.camera_panel.onion_alignment_grid.toggled.connect(self.live_view.set_onion_alignment_grid)
        self.camera_panel.onion_motion_vectors.toggled.connect(self._refresh_onion_skin)
        self.camera_panel.onion_auto_align.toggled.connect(self._refresh_onion_skin)
        self.camera_panel.difference_sensitivity.valueChanged.connect(self._set_difference_sensitivity)
        self.camera_panel.previous_count.valueChanged.connect(self._refresh_onion_skin)
        self.camera_panel.next_count.valueChanged.connect(self._refresh_onion_skin)
        self.camera_panel.previous_opacity.valueChanged.connect(self._refresh_onion_skin)
        self.camera_panel.next_opacity.valueChanged.connect(self._refresh_onion_skin)
        self.camera_panel.previous_color_button.clicked.connect(lambda: self._choose_onion_color("previous"))
        self.camera_panel.second_previous_color_button.clicked.connect(lambda: self._choose_onion_color("second"))
        self.camera_panel.next_color_button.clicked.connect(lambda: self._choose_onion_color("next"))
        self.camera_panel.motion_enabled.toggled.connect(self._refresh_motion_path)
        self.camera_panel.motion_track_selector.currentIndexChanged.connect(self._refresh_motion_path)
        self.camera_panel.motion_visibility_list.itemChanged.connect(
            self._update_motion_track_visibility
        )
        self.camera_panel.motion_show_all_button.clicked.connect(
            lambda: self._set_all_motion_tracks_visible(True)
        )
        self.camera_panel.motion_hide_all_button.clicked.connect(
            lambda: self._set_all_motion_tracks_visible(False)
        )
        self.camera_panel.motion_add_track_button.clicked.connect(self._add_motion_track)
        self.camera_panel.motion_delete_track_button.clicked.connect(self._delete_motion_track)
        self.camera_panel.motion_curve_enabled.toggled.connect(self._set_motion_curve)
        self._set_blend_mode(self.camera_panel.onion_blend.isChecked())
        self.camera_panel.iso.activated.connect(lambda value: self._set_dslr_config("iso", self.camera_panel.iso.currentText()))
        self.camera_panel.shutter.activated.connect(lambda value: self._set_dslr_config("shutterspeed", self.camera_panel.shutter.currentText()))
        self.camera_panel.aperture.activated.connect(lambda value: self._set_dslr_config("aperture", self.camera_panel.aperture.currentText()))
        self.camera_panel.white_balance.activated.connect(lambda value: self._set_dslr_config("whitebalance", self.camera_panel.white_balance.currentText()))
        self.live_view.motion_point_added.connect(self._add_motion_point)
        self.live_view.motion_point_moved.connect(self._move_motion_point)
        self.live_view.motion_node_added.connect(self._add_motion_node)
        self.live_view.motion_node_moved.connect(self._move_motion_node)
        self.live_view.motion_handle_moved.connect(self._move_motion_handle)
        self.live_view.motion_track_points_changed.connect(self._replace_motion_track_points)
        self.live_view.motion_node_delete_requested.connect(self._delete_motion_node)
        self.live_view.motion_track_selected.connect(self._select_motion_track_from_view)
        self.live_view.motion_drawing_changed.connect(self._motion_drawing_mode_changed)
        self.live_view.motion_editing_changed.connect(self._motion_editing_mode_changed)
        self.timeline.audio_timeline.track_changed.connect(self._edit_audio_track)
        self.timeline.audio_timeline.edit_finished.connect(self._finish_audio_timeline_edit)
        self.timeline.audio_timeline.remove_requested.connect(self._remove_audio_timeline_track)
        self.timeline.audio_timeline.split_requested.connect(self._split_audio_track)
        self.project_panel.frame_duration.valueChanged.connect(self._set_selected_frame_duration)

        self.timeline.frames.setContextMenuPolicy(Qt.CustomContextMenu)
        self.timeline.frames.customContextMenuRequested.connect(self._show_timeline_context_menu)

        self.setCentralWidget(main_splitter)
        self.camera_panel.source_status.setText("Premi «Rileva dispositivi» per cercare una sorgente")
        self.camera_panel.source_status.setStyleSheet("color: #aeb8c6; font-weight: 600;")

    def _build_status_bar(self) -> None:
        status = self.statusBar()
        status.showMessage("Pronto")
        self.status_summary = QLabel("0 fotogrammi  •  12 FPS  •  0.00 s")
        status.addPermanentWidget(self.status_summary)

    def _phase2_action_handler(self, text: str):
        handlers = {
            "Nuovo progetto": self._new_project,
            "Nuovo": self._new_project,
            "Apri progetto": self._open_project,
            "Apri progetto…": self._open_project,
            "Salva": self._save_project,
            "Salva progetto": self._save_project,
            "Salva con nome…": self._save_project_as,
            "Importa immagini…": self._import_images,
            "Importa scena…": self._import_scene,
            "Chiudi progetto": self._close_project,
            "Rileva dispositivi": self._open_source_dialog,
            "Connetti": self._connect_camera,
            "Disconnetti": self._disconnect_camera,
            "Scatta": self._capture_action,
            "Scatto a intervalli": self._toggle_interval_from_menu,
            "Annulla ultimo scatto": self._undo_last_capture,
            "Analisi flicker": self._open_flicker_dialog,
            "Motion Path": lambda checked=False: self.camera_panel.motion_enabled.setChecked(True),
            "Editing immagini": self._open_image_editor,
            "Importa audio": self._open_audio_studio,
            "Registra audio": self._open_audio_studio,
            "Gestisci tracce": self._open_audio_studio,
            "Apri Audio Studio": self._open_audio_studio,
            "Esporta animazione…": self._open_export_dialog,
            "Esporta video…": lambda checked=False: self._open_export_dialog("MP4"),
            "Esporta GIF…": lambda checked=False: self._open_export_dialog("GIF"),
            "Esporta sequenza immagini…": self._export_sequence_images,
            "Proprietà del progetto": self._show_project_properties,
            "Gestisci cartelle": self._open_project_folder,
            "Registra": self._connect_camera,
            "Impostazioni acquisizione": self._open_acquisition_settings,
            "Zoom timeline": self._toggle_timeline_zoom,
            "Guida": self._show_help,
            "Informazioni su StopMotion Studio": self._show_about,
            "Annulla": self._undo_edit,
            "Ripristina": self._redo_edit,
            "Taglia": self._cut_frames,
            "Copia": self._copy_frames,
            "Incolla": self._paste_frames,
            "Elimina fotogramma/selezione": self._delete_selected_frames,
            "Duplica selezione": self._duplicate_selected_frames,
            "Fotogramma precedente": self._previous_frame,
            "Fotogramma successivo": self._next_frame,
            "Riproduci anteprima": self._play_preview,
            "Pausa": self._pause_preview,
            "Stop": self._stop_preview,
            "Schermo intero": self._toggle_fullscreen_preview,
            "Live View": self._connect_camera,
            "Tema chiaro": lambda checked=False: self._set_theme("light"),
            "Tema scuro": lambda checked=False: self._set_theme("dark"),
            "Preferenze": self._open_preferences,
            "Ripristina layout": self._reset_layout,
            "Esci": self.close,
        }
        return handlers.get(text, lambda checked=False: self._announce(text))

    def _remember_directory(self, directory: Path) -> None:
        directory = directory.expanduser()
        if directory.is_file():
            directory = directory.parent
        if directory.exists():
            self.preferences.data["last_directory"] = str(directory.resolve())

    def _initial_directory(self) -> str:
        last_directory = self.preferences.data.get("last_directory", "")
        if last_directory:
            path = Path(last_directory).expanduser()
            if path.is_dir():
                return str(path)
        return str(Path.home())

    def _recent_project_paths(self) -> list[Path]:
        stored = self.preferences.data.get("recent_projects", [])
        if not isinstance(stored, list):
            return []
        paths = []
        seen = set()
        for value in stored:
            if not isinstance(value, str) or not value:
                continue
            path = Path(value).expanduser()
            if path.is_file() and path not in seen:
                paths.append(path)
                seen.add(path)
            if len(paths) == 8:
                break
        return paths

    def _refresh_recent_projects_menu(self) -> None:
        self.recent_projects_menu.clear()
        for project_file in self._recent_project_paths():
            action = self.recent_projects_menu.addAction(project_file.parent.name)
            action.setToolTip(str(project_file))
            action.setData(str(project_file))
            action.triggered.connect(
                lambda checked=False, path=project_file: self._open_recent_project(path)
            )
        if not self.recent_projects_menu.actions():
            action = self.recent_projects_menu.addAction("Nessun progetto recente")
            action.setEnabled(False)

    def _record_recent_project(self, project_file: Path) -> None:
        project_file = project_file.expanduser().resolve()
        recent = [project_file]
        recent.extend(path for path in self._recent_project_paths() if path != project_file)
        self.preferences.data["recent_projects"] = [str(path) for path in recent[:8]]
        try:
            self.preferences.save()
        except OSError as error:
            QMessageBox.warning(
                self,
                "Preferenze non salvate",
                f"Il progetto è stato aperto, ma l'elenco dei progetti recenti non è stato salvato:\n{error}",
            )
        self._refresh_recent_projects_menu()

    def _new_project(self) -> None:
        if not self._confirm_close_project():
            return
        parent = QFileDialog.getExistingDirectory(self, "Scegli la cartella del nuovo progetto", self._initial_directory())
        if not parent:
            return
        name, ok = self._ask_project_name("Nuovo progetto", "Nome progetto:", "Animazione")
        if not ok:
            return
        folder = Path(parent) / name
        self._remember_directory(Path(parent))
        self.project_manager.create(folder, name)
        defaults = self.preferences.data["defaults"]
        self.project_manager.data.fps = defaults["fps"]
        self.project_manager.data.width = defaults["width"]
        self.project_manager.data.height = defaults["height"]
        self.project_manager.save()
        if self.project_manager.project_file is not None:
            self._record_recent_project(self.project_manager.project_file)
        self.autosave_timer.start()
        self._reset_project_view()
        self._refresh_project()
        self.statusBar().showMessage("Nuovo progetto creato", 4000)

    def _ask_project_name(self, title: str, label: str, default: str):
        from PySide6.QtWidgets import QInputDialog
        return QInputDialog.getText(self, title, label, text=default)

    def _open_project(self) -> None:
        if not self._confirm_close_project():
            return
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Apri progetto StopMotion Studio",
            self._initial_directory(),
            "StopMotion Studio (*.stopmotion.json)",
        )
        if not file_name:
            return
        self._load_project_file(Path(file_name))

    def _open_recent_project(self, project_file: Path) -> None:
        if not self._confirm_close_project():
            return
        self._load_project_file(project_file)

    def _load_project_file(self, project_file: Path) -> None:
        try:
            self.project_manager.open(project_file)
            self._reset_project_view()
            self._remember_directory(project_file)
            self.timeline.zoom_slider.setValue(50)
            recovery = self.project_manager.recovery_file()
            if recovery is not None:
                reply = QMessageBox.question(
                    self,
                    "Recupero progetto",
                    "È disponibile un salvataggio automatico. Vuoi recuperarlo?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes,
                )
                if reply == QMessageBox.Yes:
                    self.project_manager.recover()
                else:
                    self.project_manager.discard_recovery()
            self.camera_panel.motion_enabled.setChecked(bool(self.project_manager.data.motion_tracks))
            if self.project_manager.project_file is not None:
                self._record_recent_project(self.project_manager.project_file)
            self.autosave_timer.start()
            self._refresh_project()
            self.live_view.deselect_motion_track()
            self.statusBar().showMessage("Progetto aperto", 4000)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            QMessageBox.critical(self, "Errore apertura progetto", str(error))

    def _save_project(self) -> None:
        if self.project_manager.root is None:
            self._save_project_as()
            return
        try:
            saved = self.project_manager.save()
            self.statusBar().showMessage(f"Progetto salvato: {saved}", 4000)
        except OSError as error:
            QMessageBox.critical(self, "Errore salvataggio", str(error))

    def _save_project_as(self) -> None:
        parent = QFileDialog.getExistingDirectory(self, "Scegli la cartella del progetto", self._initial_directory())
        if not parent:
            return
        name = self.project_manager.data.name
        name, ok = self._ask_project_name("Salva progetto con nome", "Nome progetto:", name)
        if not ok:
            return
        folder = Path(parent) / name
        self._remember_directory(Path(parent))
        try:
            saved = self.project_manager.save_as(folder, name)
            self._record_recent_project(saved)
            self.autosave_timer.start()
            self._refresh_project()
            self.statusBar().showMessage(f"Progetto salvato: {saved}", 4000)
        except OSError as error:
            QMessageBox.critical(self, "Errore salvataggio", str(error))

    def _import_images(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Crea o apri un progetto prima di importare immagini.")
            return
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Importa fotogrammi",
            self._initial_directory(),
            "Immagini (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp)",
        )
        if not files:
            return
        self._remember_directory(Path(files[0]))
        try:
            insert_index, scene_id = self._insertion_context()
            imported = self.project_manager.import_images(
                (Path(file_name) for file_name in files),
                insert_index=insert_index,
                scene_id=scene_id,
            )
            self._refresh_project()
            if imported:
                self.timeline.frames.setCurrentRow(insert_index + len(imported) - 1)
            self.statusBar().showMessage(f"Importati {len(imported)} fotogrammi", 4000)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Errore importazione", str(error))

    def _insertion_context(self) -> tuple[int, str | None]:
        frame_count = len(self.project_manager.data.frames)
        selected_scene = self.project_panel.scene_list.currentItem()
        if selected_scene is not None:
            selected_scene_id = selected_scene.data(Qt.UserRole)
            selected_indices = self._scene_indices(selected_scene_id)
            if not selected_indices:
                scene_position = next(
                    (
                        index
                        for index, scene in enumerate(self.project_manager.data.scenes)
                        if scene.id == selected_scene_id
                    ),
                    -1,
                )
                if 0 <= scene_position:
                    for following_scene in self.project_manager.data.scenes[scene_position + 1:]:
                        following_indices = self._scene_indices(following_scene.id)
                        if following_indices:
                            return following_indices[0], selected_scene_id
                return frame_count, selected_scene_id

        current_row = self.timeline.frames.currentRow()
        if not 0 <= current_row < frame_count:
            return frame_count, None
        return current_row + 1, self.project_manager.data.frames[current_row].scene_id

    def _create_scene_at_end(self, scene_name: str | None = None) -> None:
        self._create_scene_after_selected(scene_name)

    def _create_scene_after_selected(self, scene_name: str | None = None) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(
                self,
                "Nessun progetto",
                "Crea o apri un progetto prima di creare una scena.",
            )
            return

        scene_id = self._next_scene_id()
        number = int(scene_id.rsplit("_", 1)[1])
        if scene_name is None:
            from PySide6.QtWidgets import QInputDialog

            scene_name, accepted = QInputDialog.getText(
                self,
                "Crea scena dopo la selezionata",
                "Nome scena:",
                text=f"Scena {number}",
            )
            if not accepted:
                return
        scene_name = scene_name.strip()
        if not scene_name:
            return

        scene = Scene(scene_id, scene_name)
        selected_scene = self.project_panel.scene_list.currentItem()
        if selected_scene is not None:
            selected_scene_id = selected_scene.data(Qt.UserRole)
            selected_position = next(
                (
                    index
                    for index, existing in enumerate(self.project_manager.data.scenes)
                    if existing.id == selected_scene_id
                ),
                -1,
            )
            insert_position = selected_position + 1 if 0 <= selected_position else len(self.project_manager.data.scenes)
        else:
            insert_position = len(self.project_manager.data.scenes)
        self.project_manager.data.scenes.insert(insert_position, scene)
        self.project_manager.dirty = True
        self.project_manager.autosave()
        timeline_scroll_position = self.timeline.frames.horizontalScrollBar().value()
        self._refresh_project()
        scene_row = next(
            (
                index
                for index in range(self.project_panel.scene_list.count())
                if self.project_panel.scene_list.item(index).data(Qt.UserRole) == scene.id
            ),
            -1,
        )
        if scene_row >= 0:
            self.project_panel.scene_list.setCurrentRow(scene_row)
        self.timeline.frames.clearSelection()
        self.timeline.frames.setCurrentRow(-1)
        self.timeline.frames.horizontalScrollBar().setValue(timeline_scroll_position)
        self.statusBar().showMessage(
            f"Scena «{scene.name}» creata dopo la scena selezionata. I prossimi fotogrammi saranno assegnati a questa scena.",
            5000,
        )

    def _import_scene(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Crea o apri un progetto prima di importare una scena.")
            return
        file_name, _ = QFileDialog.getOpenFileName(
            self,
            "Importa scena",
            self._initial_directory(),
            "Scene StopMotion Studio (*.stopmotion-scene)",
        )
        if not file_name:
            return
        scene_file = Path(file_name)
        try:
            insert_index, _scene_id = self._insertion_context()
            scene = self.project_manager.import_scene(scene_file, insert_index)
            self._remember_directory(scene_file)
            self.project_manager.autosave()
            self._refresh_project()
            scene_row = next(
                (
                    index
                    for index in range(self.project_panel.scene_list.count())
                    if self.project_panel.scene_list.item(index).data(Qt.UserRole) == scene.id
                ),
                -1,
            )
            if scene_row >= 0:
                self.project_panel.scene_list.setCurrentRow(scene_row)
            self.statusBar().showMessage(f"Scena importata: {scene.name}", 4000)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Errore importazione scena", str(error))

    def _export_selected_scene(self) -> None:
        item = self.project_panel.scene_list.currentItem()
        if item is None:
            QMessageBox.information(self, "Salva scena", "Seleziona una scena da salvare.")
            return
        self._export_scene_to_file(item.data(Qt.UserRole))

    def _export_scene_to_file(self, scene_id: str) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return
        file_name, _ = QFileDialog.getSaveFileName(
            self,
            "Salva scena",
            str(Path(self._initial_directory()) / f"{scene.name}.stopmotion-scene"),
            "Scene StopMotion Studio (*.stopmotion-scene)",
        )
        if not file_name:
            return
        destination = Path(file_name)
        if destination.suffix != ".stopmotion-scene":
            destination = destination.with_suffix(".stopmotion-scene")
        try:
            saved = self.project_manager.export_scene(scene_id, destination)
            self._remember_directory(saved)
            self.statusBar().showMessage(f"Scena salvata: {saved}", 4000)
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Errore salvataggio scena", str(error))

    def _deselect_scene(self) -> None:
        scene_list = self.project_panel.scene_list
        scene_list.blockSignals(True)
        scene_list.setCurrentRow(-1)
        scene_list.clearSelection()
        scene_list.blockSignals(False)
        self.timeline.frames.clearSelection()
        self.statusBar().showMessage("Selezione scena rimossa", 3000)

    def _play_selected_scene(self) -> None:
        if self.project_panel.scene_list.currentItem() is None:
            QMessageBox.information(self, "Riproduci scena", "Seleziona una scena da riprodurre.")
            return
        self._play_preview(selected_scene_only=True)

    def _close_project(self) -> None:
        if not self._confirm_close_project():
            return
        self.autosave_timer.stop()
        self._reset_project_view()
        self.project_manager = ProjectManager()
        self._refresh_project()
        self.statusBar().showMessage("Progetto chiuso", 4000)

    def _reset_project_view(self) -> None:
        self.playback_timer.stop()
        self._stop_preview_audio()
        for player, audio_output in self._preview_audio_players.values():
            player.deleteLater()
            audio_output.deleteLater()
        self._preview_audio_players.clear()
        self._playback_paused = False
        self._playback_mode = False
        self._playback_resume_index = None
        self._playback_range = None
        self._selected_frame_index = -1
        self._update_capture_button()
        self.timeline.frames.setCurrentRow(-1)
        self.live_view.clear_preview()
        self.project_panel.update_selected_frame(-1, None)

    def _confirm_close_project(self) -> bool:
        if self.project_manager.root is None:
            return True
        if not self.project_manager.dirty:
            return True
        reply = QMessageBox.question(
            self,
            "Chiusura progetto",
            "Il progetto contiene modifiche non salvate. Vuoi salvare prima di continuare?",
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
            QMessageBox.Save,
        )
        if reply == QMessageBox.Cancel:
            return False
        if reply == QMessageBox.Save:
            self._save_project()
        return True

    def _timeline_timing(self) -> tuple[float, list[float]]:
        fps = max(1, self.project_manager.data.fps)
        boundaries = [0.0]
        elapsed = 0.0
        for frame in self.project_manager.data.frames:
            elapsed += frame_duration_seconds(frame.duration, fps)
            boundaries.append(elapsed)
        return elapsed, boundaries

    def _refresh_project(self, select_last: bool = False) -> None:
        data = self.project_manager.data
        count = len(data.frames)
        duration, boundaries = self._timeline_timing()
        self.project_panel.update_project(data.name, count, duration, data.fps)
        self.project_panel.update_scenes(data.scenes, data.frames, data.fps)
        self.project_panel.width.setValue(data.width)
        self.project_panel.height.setValue(data.height)
        self.project_panel.loop.setChecked(data.loop_preview)
        self.timeline.set_frames(
            self.project_manager.root,
            data.frames,
            data.fps,
            self.project_panel.speed.currentData() or 1.0,
            selected_index=(count - 1 if select_last and count else None),
            scenes=data.scenes,
        )
        if not count:
            self._selected_frame_index = -1
            self.live_view.clear_preview()
            self.project_panel.update_selected_frame(-1, None)
        current_frame = max(0, self.timeline.frames.currentRow())
        current_seconds = boundaries[min(current_frame, len(boundaries) - 1)]
        self.timeline.set_time(duration, current_seconds, data.fps, boundaries)
        self.timeline.set_audio_tracks(self.project_manager.root, data.audio_tracks)
        self.status_summary.setText(f"{count} fotogrammi  •  {data.fps} FPS  •  {duration:.2f} s")
        self.camera_panel.frame_counter.setText(f"Fotogrammi acquisiti: {count}")
        self.camera_panel.undo_button.setEnabled(count > 0)
        self._refresh_onion_skin()
        if not count:
            self._refresh_motion_path()

    def _select_scene_in_timeline(self, row: int) -> None:
        if not 0 <= row < self.project_panel.scene_list.count():
            return
        scene_id = self.project_panel.scene_list.item(row).data(Qt.UserRole)
        indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]
        if indices:
            self.timeline.select_indices(indices)

    def _show_scene_context_menu(self, position) -> None:
        item = self.project_panel.scene_list.itemAt(position)
        if item is None:
            return
        scene_id = item.data(Qt.UserRole)
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return

        indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]
        current_row = self.timeline.frames.currentRow()
        has_split = (
            bool(indices)
            and indices == list(range(indices[0], indices[-1] + 1))
            and indices[0] <= current_row < indices[-1]
        )
        next_scene_id = (
            self.project_manager.data.frames[indices[-1] + 1].scene_id
            if indices and indices[-1] + 1 < len(self.project_manager.data.frames)
            else None
        )
        next_scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == next_scene_id),
            None,
        )
        merge_indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if next_scene is not None and frame.scene_id == next_scene.id
        ]
        can_merge = (
            next_scene is not None
            and merge_indices
            and merge_indices == list(range(indices[-1] + 1, merge_indices[-1] + 1))
        )

        menu = QMenu(self)
        menu.addAction(
            "Salva scena come file…",
            lambda: self._export_scene_to_file(scene.id),
        )
        menu.addAction(
            "Elimina scena (mantieni fotogrammi)",
            lambda: self._delete_scene(scene.id),
        )
        menu.addAction(
            "Elimina scena e fotogrammi…",
            lambda: self._delete_scene_with_frames(scene.id),
        )
        menu.addAction("Rinomina scena…", lambda: self._rename_scene(scene.id))
        menu.addAction("Colore scena…", lambda: self._set_scene_color(scene.id))
        split_action = menu.addAction(
            "Dividi dopo il fotogramma corrente",
            lambda: self._split_scene(scene.id),
        )
        split_action.setEnabled(has_split)
        merge_action = menu.addAction(
            f"Unisci con «{next_scene.name}»" if next_scene else "Unisci con scena successiva",
            lambda: self._merge_scene_with_next(scene.id),
        )
        merge_action.setEnabled(bool(can_merge))
        menu.exec(self.project_panel.scene_list.mapToGlobal(position))

    def _rename_scene(self, scene_id: str, name: str | None = None) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return
        if name is None:
            from PySide6.QtWidgets import QInputDialog

            name, accepted = QInputDialog.getText(
                self,
                "Rinomina scena",
                "Nome scena:",
                text=scene.name,
            )
            if not accepted:
                return
        name = name.strip()
        if not name or name == scene.name:
            return
        scene.name = name
        self._save_scene_changes(scene_id)

    def _set_scene_color(self, scene_id: str, color: QColor | None = None) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return
        if color is None:
            from PySide6.QtWidgets import QColorDialog

            color = QColorDialog.getColor(QColor(scene.color), self, "Colore scena")
        if not color.isValid():
            return
        scene.color = color.name()
        self._save_scene_changes(scene_id)

    def _save_scene_changes(self, scene_id: str | None = None) -> None:
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()
        if scene_id is not None:
            scene_index = next(
                (
                    index
                    for index in range(self.project_panel.scene_list.count())
                    if self.project_panel.scene_list.item(index).data(Qt.UserRole) == scene_id
                ),
                -1,
            )
            if scene_index >= 0:
                self.project_panel.scene_list.setCurrentRow(scene_index)

    def _next_scene_id(self) -> str:
        existing_ids = {scene.id for scene in self.project_manager.data.scenes}
        number = 1
        while f"scene_{number:03d}" in existing_ids:
            number += 1
        return f"scene_{number:03d}"

    def _split_scene(self, scene_id: str) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        current_row = self.timeline.frames.currentRow()
        indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]
        if (
            scene is None
            or not indices
            or indices != list(range(indices[0], indices[-1] + 1))
            or not indices[0] <= current_row < indices[-1]
        ):
            return

        next_scene = Scene(
            self._next_scene_id(),
            f"{scene.name} (2)",
            transition_type=scene.transition_type,
            transition_duration=scene.transition_duration,
            transition_extends_duration=scene.transition_extends_duration,
            color=scene.color,
        )
        for frame_index in range(current_row + 1, indices[-1] + 1):
            self.project_manager.data.frames[frame_index].scene_id = next_scene.id
        scene.transition_type = "none"
        scene.transition_duration = 0.5
        scene.transition_extends_duration = False
        self.project_manager.data.scenes.insert(
            self.project_manager.data.scenes.index(scene) + 1,
            next_scene,
        )
        self._save_scene_changes(next_scene.id)

    def _merge_scene_with_next(self, scene_id: str) -> None:
        scenes = self.project_manager.data.scenes
        scene = next((entry for entry in scenes if entry.id == scene_id), None)
        indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]
        if scene is None or not indices or indices != list(range(indices[0], indices[-1] + 1)):
            return
        next_index = indices[-1] + 1
        if next_index >= len(self.project_manager.data.frames):
            return
        next_scene_id = self.project_manager.data.frames[next_index].scene_id
        next_scene = next((entry for entry in scenes if entry.id == next_scene_id), None)
        next_indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == next_scene_id
        ]
        if (
            next_scene is None
            or not next_indices
            or next_indices != list(range(next_index, next_indices[-1] + 1))
        ):
            return

        for frame_index in next_indices:
            self.project_manager.data.frames[frame_index].scene_id = scene.id
        scene.transition_type = next_scene.transition_type
        scene.transition_duration = next_scene.transition_duration
        scene.transition_extends_duration = next_scene.transition_extends_duration
        scenes.remove(next_scene)
        self._save_scene_changes(scene.id)

    def _fps_changed(self, value: str) -> None:
        if not value:
            return
        self.project_manager.data.fps = int(value)
        self.project_manager.dirty = True
        self._refresh_project()

    def _size_changed(self) -> None:
        self.project_manager.data.width = self.project_panel.width.value()
        self.project_manager.data.height = self.project_panel.height.value()
        self.project_manager.dirty = True

    def _show_selected_frame(self, index: int) -> None:
        if self.project_manager.root is None or index < 0:
            return
        frames = self.project_manager.data.frames
        if index >= len(frames):
            return
        self._selected_frame_index = index
        frame = frames[index]
        relative = frame.correction or frame.original
        preview = self.project_manager.root / relative
        self.project_panel.update_selected_frame(index, frame)
        self.live_view.set_preview(preview)
        self._refresh_onion_skin()
        self._refresh_motion_path()
        duration, boundaries = self._timeline_timing()
        current_seconds = boundaries[min(index, len(boundaries) - 1)]
        self.timeline.set_time(duration, current_seconds, self.project_manager.data.fps, boundaries)

    def _motion_frame_id(self) -> str | None:
        index = self._selected_frame_index
        if index < 0:
            index = self.timeline.frames.currentRow()
        if 0 <= index < len(self.project_manager.data.frames):
            return self.project_manager.data.frames[index].id
        return None

    def _refresh_motion_path(self, *args) -> None:
        enabled = self.camera_panel.motion_enabled.isChecked()
        frame_id = self._motion_frame_id()
        tracks = self.project_manager.data.motion_tracks
        selector = self.camera_panel.motion_track_selector
        current_id = selector.currentData()
        selector.blockSignals(True)
        selector.clear()
        for track in tracks:
            selector.addItem(track.get("name", "Traiettoria"), track.get("id"))
        active_index = selector.findData(current_id)
        if active_index < 0 and tracks:
            active_index = 0
        if active_index >= 0:
            selector.setCurrentIndex(active_index)
        selector.blockSignals(False)
        visibility_list = self.camera_panel.motion_visibility_list
        previous_visibility = {
            visibility_list.item(index).data(Qt.UserRole):
            visibility_list.item(index).checkState() == Qt.Checked
            for index in range(visibility_list.count())
        }
        if self.project_manager.root != self._motion_visibility_project_root:
            previous_visibility = {}
            self._motion_visibility_project_root = self.project_manager.root
        visibility_list.blockSignals(True)
        visibility_list.clear()
        for track in tracks:
            track_id = track.get("id")
            item = QListWidgetItem(track.get("name", "Traiettoria"))
            item.setData(Qt.UserRole, track_id)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            item.setCheckState(
                Qt.Checked if previous_visibility.get(track_id, True) else Qt.Unchecked
            )
            visibility_list.addItem(item)
        visibility_list.blockSignals(False)
        visibility_list.setEnabled(bool(tracks))
        self.camera_panel.motion_show_all_button.setEnabled(bool(tracks))
        self.camera_panel.motion_hide_all_button.setEnabled(bool(tracks))
        self._update_motion_track_visibility()
        length = 100
        if tracks:
            track = tracks[active_index]
            self.camera_panel.motion_curve_enabled.blockSignals(True)
            self.camera_panel.motion_curve_enabled.setChecked(bool(track.get("curve", True)))
            self.camera_panel.motion_curve_enabled.blockSignals(False)
            self.camera_panel.motion_delete_track_button.setEnabled(True)
            self.live_view.set_motion_tracks(tracks, active_index, enabled, length)
            points = track.get("points", [])
            analysis_points = [[point["x"], point["y"]] for point in points]
        else:
            self.camera_panel.motion_delete_track_button.setEnabled(False)
            points = self.project_manager.get_motion_points(frame_id) if frame_id else []
            analysis_points = points
            self.live_view.set_motion_path(points, enabled, length, frame_id)
        if enabled and len(analysis_points) >= 2:
            analysis = analyze_motion(analysis_points, self.project_panel.width.value(), self.project_panel.height.value())
            self.statusBar().showMessage(
                f"Motion Path: {analysis.distance_pixels:.1f} px, regolarità {analysis.regularity:.0%}",
                5000,
            )

    def _active_motion_track(self) -> dict | None:
        track_id = self.camera_panel.motion_track_selector.currentData()
        return next(
            (track for track in self.project_manager.data.motion_tracks if track.get("id") == track_id),
            None,
        )

    def _add_motion_track(self) -> None:
        try:
            track = self.project_manager.create_motion_track()
        except ValueError as error:
            QMessageBox.warning(self, "Motion Path", str(error))
            return
        self.camera_panel.motion_enabled.setChecked(True)
        self._refresh_motion_path()
        self.camera_panel.motion_track_selector.setCurrentIndex(
            self.camera_panel.motion_track_selector.findData(track["id"])
        )
        self.statusBar().showMessage("Tracciato creato: clicca sull’immagine per aggiungere nodi; trascina per curvare", 6000)

    def _delete_motion_track(self) -> None:
        track = self._active_motion_track()
        if track is None:
            return
        self.project_manager.remove_motion_track(track["id"])
        self._refresh_motion_path()
        self.project_manager.autosave()

    def _set_motion_curve(self, enabled: bool) -> None:
        track = self._active_motion_track()
        if track is None:
            return
        self.project_manager.update_motion_track(track["id"], curve=enabled)
        self._refresh_motion_path()
        self.project_manager.autosave()

    def _add_motion_node(self, x: float, y: float, dx: float, dy: float) -> None:
        track = self._active_motion_track()
        if track is None:
            self._add_motion_track()
            track = self._active_motion_track()
        if track is None:
            return
        points = list(track.get("points", []))
        node = {"x": x, "y": y}
        if self.camera_panel.motion_curve_enabled.isChecked() and (dx or dy):
            node["in"] = [-dx, -dy]
            node["out"] = [dx, dy]
        points.append(node)
        self.project_manager.update_motion_track(track["id"], points=points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _move_motion_node(self, index: int, x: float, y: float) -> None:
        track = self._active_motion_track()
        if track is None:
            return
        points = [dict(node) for node in track.get("points", [])]
        if not 0 <= index < len(points):
            return
        points[index]["x"], points[index]["y"] = x, y
        self.project_manager.update_motion_track(track["id"], points=points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _move_motion_handle(self, index: int, handle_name: str, x: float, y: float) -> None:
        track = self._active_motion_track()
        if track is None or handle_name not in {"in", "out"}:
            return
        points = [dict(node) for node in track.get("points", [])]
        if not 0 <= index < len(points):
            return
        dx, dy = x - points[index]["x"], y - points[index]["y"]
        points[index][handle_name] = [dx, dy]
        opposite = "out" if handle_name == "in" else "in"
        points[index][opposite] = [-dx, -dy]
        self.project_manager.update_motion_track(track["id"], points=points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _replace_motion_track_points(self, points: list[dict]) -> None:
        track = self._active_motion_track()
        if track is None:
            return
        self.project_manager.update_motion_track(track["id"], points=points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _delete_motion_node(self, index: int) -> None:
        track = self._active_motion_track()
        if track is not None:
            points = [dict(node) for node in track.get("points", [])]
            if not 0 <= index < len(points):
                return
            points.pop(index)
            self.project_manager.update_motion_track(track["id"], points=points)
        else:
            frame_id = self._motion_frame_id()
            if frame_id is None:
                return
            points = self.project_manager.get_motion_points(frame_id)
            if not 0 <= index < len(points):
                return
            points.pop(index)
            self.project_manager.set_motion_points(frame_id, points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _select_motion_track_from_view(self, index: int) -> None:
        if 0 <= index < self.camera_panel.motion_track_selector.count():
            self.camera_panel.motion_track_selector.setCurrentIndex(index)
            self.live_view.set_motion_editing(True)

    def _update_motion_track_visibility(self, *_args) -> None:
        visibility_list = self.camera_panel.motion_visibility_list
        visible_ids = {
            visibility_list.item(index).data(Qt.UserRole)
            for index in range(visibility_list.count())
            if visibility_list.item(index).checkState() == Qt.Checked
        }
        self.live_view.set_visible_motion_tracks(visible_ids)

    def _set_all_motion_tracks_visible(self, visible: bool) -> None:
        visibility_list = self.camera_panel.motion_visibility_list
        visibility_list.blockSignals(True)
        state = Qt.Checked if visible else Qt.Unchecked
        for index in range(visibility_list.count()):
            visibility_list.item(index).setCheckState(state)
        visibility_list.blockSignals(False)
        self._update_motion_track_visibility()

    def _motion_drawing_mode_changed(self, drawing: bool) -> None:
        self._update_motion_hint(drawing)

    def _motion_editing_mode_changed(self, editing: bool) -> None:
        self._update_motion_hint(self.live_view._motion_drawing)

    def _update_motion_hint(self, drawing: bool) -> None:
        if self.live_view._motion_editing:
            text = "Modifica attiva: trascina i nodi, la curva intera o clicca per aggiungere punti."
        elif drawing:
            text = "Disegno attivo: clicca per aggiungere nodi. Tasto destro per terminare."
        else:
            text = "Tracciato bloccato. Clicca sul tracciato per modificarlo."
        self.camera_panel.motion_hint.setText(text)

    def _add_motion_point(self, x: float, y: float) -> None:
        frame_id = self._motion_frame_id()
        if frame_id is None:
            return
        points = self.project_manager.get_motion_points(frame_id)
        points.append([x, y])
        self.project_manager.set_motion_points(frame_id, points)
        self.project_manager.autosave()
        self._refresh_motion_path()

    def _move_motion_point(self, index: int, x: float, y: float) -> None:
        frame_id = self._motion_frame_id()
        if frame_id is None:
            return
        points = self.project_manager.get_motion_points(frame_id)
        if 0 <= index < len(points):
            points[index] = [x, y]
            self.project_manager.set_motion_points(frame_id, points)
            self.project_manager.autosave()
            self._refresh_motion_path()

    def _set_comparison_mode(self, enabled: bool) -> None:
        if enabled:
            self._uncheck_onion_modes(self.camera_panel.onion_difference, self.camera_panel.onion_blend)
        self.live_view.set_comparison_mode(enabled)

    def _set_difference_mode(self, enabled: bool) -> None:
        if enabled:
            self._uncheck_onion_modes(self.camera_panel.onion_compare, self.camera_panel.onion_blend)
        self.live_view.set_difference_mode(
            enabled,
            self.camera_panel.difference_sensitivity.value(),
        )

    def _set_blend_mode(self, enabled: bool) -> None:
        if enabled:
            self._uncheck_onion_modes(self.camera_panel.onion_compare, self.camera_panel.onion_difference)
        self.live_view.set_blend_mode(
            enabled,
            self.camera_panel.blend_current_weight.value(),
        )

    def _uncheck_onion_modes(self, *checkboxes) -> None:
        for checkbox in checkboxes:
            checkbox.blockSignals(True)
            checkbox.setChecked(False)
            checkbox.blockSignals(False)
        self.camera_panel.update_onion_control_states()

    def _set_difference_sensitivity(self, value: int) -> None:
        self.live_view.set_difference_sensitivity(value)

    def _set_blend_current_weight(self, value: int) -> None:
        self.live_view.set_blend_mode(
            self.camera_panel.onion_blend.isChecked(),
            value,
        )

    def _choose_onion_color(self, key: str) -> None:
        from PySide6.QtWidgets import QColorDialog
        color = QColorDialog.getColor(self._onion_colors[key], self, "Scegli colore Onion Skin")
        if color.isValid():
            self._onion_colors[key] = color
            self._refresh_onion_skin()

    def _refresh_onion_skin(self, *args) -> None:
        if self._playback_mode:
            self.live_view.clear_onion_overlays()
            return
        if not self.camera_panel.onion_enabled.isChecked():
            self.live_view.clear_onion_overlays()
            return
        if self.project_manager.root is None:
            self.live_view.clear_onion_overlays()
            return

        index = self.timeline.frames.currentRow()
        frames = self.project_manager.data.frames
        if not frames or not 0 <= index < len(frames):
            self.live_view.clear_onion_overlays()
            return
        overlays = []
        previous_reference = None
        previous_references = []

        previous_count = self.camera_panel.previous_count.value()
        previous_opacity = self.camera_panel.previous_opacity.value() / 100
        for distance in range(1, previous_count + 1):
            frame_index = index - distance
            if frame_index < 0:
                break
            image_path = frames[frame_index].correction or frames[frame_index].original
            pixmap = QPixmap(str(self.project_manager.root / image_path))
            if pixmap.isNull():
                continue
            if distance == 1:
                previous_reference = pixmap
            previous_references.append(pixmap)
            color = self._onion_colors["previous"] if distance == 1 else (
                self._onion_colors["second"] if distance == 2 else QColor("#9b59b6")
            )
            opacity = previous_opacity * (0.65 ** (distance - 1))
            overlays.append((pixmap, color, opacity))

        next_count = self.camera_panel.next_count.value()
        next_opacity = self.camera_panel.next_opacity.value() / 100
        for distance in range(1, next_count + 1):
            frame_index = index + distance
            if frame_index >= len(frames):
                break
            image_path = frames[frame_index].correction or frames[frame_index].original
            pixmap = QPixmap(str(self.project_manager.root / image_path))
            if pixmap.isNull():
                continue
            opacity = next_opacity * (0.65 ** (distance - 1))
            overlays.append((pixmap, self._onion_colors["next"], opacity))

        if self.camera_panel.onion_auto_align.isChecked() and self.live_view._base_pixmap is not None:
            aligned_overlays = []
            alignment_failed = False
            for pixmap, color, opacity in overlays:
                aligned = self.live_view.register_pixmap(pixmap, self.live_view._base_pixmap)
                if aligned is None:
                    alignment_failed = True
                    aligned = pixmap
                if pixmap is previous_reference:
                    previous_reference = aligned
                for reference_index, reference_pixmap in enumerate(previous_references):
                    if pixmap is reference_pixmap:
                        previous_references[reference_index] = aligned
                aligned_overlays.append((aligned, color, opacity))
            overlays = aligned_overlays
            if alignment_failed:
                self.statusBar().showMessage(
                    "Allineamento non riuscito per uno o più fotogrammi; visualizzati senza correzione.",
                    5000,
                )

        self.live_view.set_onion_overlays(
            overlays,
            previous_reference=previous_reference,
            previous_references=previous_references,
            motion_vectors=self.camera_panel.onion_motion_vectors.isChecked(),
            require_previous_reference=True,
        )

    def _autosave(self) -> None:
        if self.project_manager.root is None:
            return
        try:
            self.project_manager.autosave()
        except OSError:
            pass

    def _open_source_dialog(self) -> None:
        dialog = QDialog(self)
        dialog.setWindowTitle("Sorgenti disponibili")
        dialog.resize(520, 360)
        layout = QVBoxLayout(dialog)
        devices = QListWidget()
        layout.addWidget(QLabel("Dispositivi connessi"))
        layout.addWidget(devices)
        devices.addItem("Rilevamento dispositivi in corso…")

        buttons = QHBoxLayout()
        connect_button = QPushButton("Connetti selezionata")
        refresh_button = QPushButton("Rileva di nuovo")
        close_button = QPushButton("Chiudi")
        buttons.addWidget(connect_button)
        buttons.addWidget(refresh_button)
        buttons.addWidget(close_button)
        layout.addLayout(buttons)

        def connect_selected() -> None:
            item = devices.currentItem()
            data = item.data(Qt.UserRole) if item else None
            if data is None:
                QMessageBox.information(dialog, "Sorgente", "Seleziona un dispositivo dall'elenco.")
                return
            self.camera_panel.source.clear()
            self.camera_panel.source.addItem(data[2], data)
            self.camera_panel.source.setCurrentIndex(0)
            self._connect_camera()
            dialog.accept()

        def refresh_selected() -> None:
            devices.clear()
            devices.addItem("Rilevamento dispositivi in corso…")
            self._start_camera_discovery(refresh_button)

        connect_button.clicked.connect(connect_selected)
        refresh_button.clicked.connect(refresh_selected)
        close_button.clicked.connect(dialog.close)
        devices.itemDoubleClicked.connect(lambda item: connect_selected())
        self._source_devices_list = devices
        dialog.finished.connect(lambda _result: self._clear_source_dialog(dialog, refresh_button))
        self._start_camera_discovery(refresh_button)
        dialog.exec()

    def _clear_source_dialog(self, dialog: QDialog, refresh_button: QPushButton) -> None:
        if refresh_button in self._camera_discovery_buttons:
            self._camera_discovery_buttons.remove(refresh_button)
        if getattr(self, "_source_dialog", None) is dialog:
            self._source_dialog = None
            self._source_devices_list = None

    def _start_camera_discovery(self, dialog_button: QPushButton | None = None) -> None:
        if self._camera_discovery_thread is not None and self._camera_discovery_thread.isRunning():
            return
        if dialog_button is not None and dialog_button not in self._camera_discovery_buttons:
            self._camera_discovery_buttons.append(dialog_button)
        self._source_dialog = dialog_button.parentWidget() if dialog_button is not None else getattr(
            self, "_source_dialog", None
        )
        self._set_camera_discovery_busy(True)
        thread = CameraDiscoveryThread(self)
        thread.completed.connect(self._camera_discovery_completed)
        thread.failed.connect(self._camera_discovery_failed)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._camera_discovery_finished)
        self._camera_discovery_thread = thread
        thread.start()

    def _set_camera_discovery_busy(self, busy: bool) -> None:
        buttons = [self.camera_panel.refresh_button, *self._camera_discovery_buttons]
        if busy:
            self._camera_spinner_timer.start()
            for button in buttons:
                button.setEnabled(False)
            self._animate_camera_discovery()
            self.camera_panel.source_status.setText("Ricerca dispositivi in corso…")
            return
        self._camera_spinner_timer.stop()
        for button in buttons:
            button.setIcon(QIcon())
            button.setEnabled(True)
        self._camera_discovery_buttons.clear()

    def _animate_camera_discovery(self) -> None:
        self._camera_discovery_phase = (self._camera_discovery_phase + 1) % 12
        pixmap = QPixmap(18, 18)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        for index in range(12):
            alpha = 40 + ((index - self._camera_discovery_phase) % 12) * 18
            color = QColor("#5b8def")
            color.setAlpha(min(255, alpha))
            painter.setPen(QPen(color, 2, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(9, 2, 9, 5)
            painter.translate(9, 9)
            painter.rotate(30)
            painter.translate(-9, -9)
        painter.end()
        for button in [self.camera_panel.refresh_button, *self._camera_discovery_buttons]:
            button.setIcon(QIcon(pixmap))
            button.setIconSize(pixmap.size())

    def _camera_discovery_completed(self, webcams, dslrs, gphoto_status: str) -> None:
        devices_list = getattr(self, "_source_devices_list", None)
        if devices_list is not None:
            devices_list.clear()
        entries = []
        for device in webcams:
            resolution = device.max_resolution
            resolution_label = (
                f" — max {resolution[0]} × {resolution[1]}"
                if resolution
                else " — risoluzione non rilevata"
            )
            entries.append(
                (f"{device.name}{resolution_label}", (device.kind, device.index, device.name, device.resolutions))
            )
        for device in dslrs:
            entries.append(
                (f"{device.name} — risoluzione non rilevata", (device.kind, device.index, device.name, ()))
            )

        if devices_list is not None:
            if not entries:
                item = QListWidgetItem("Nessuna sorgente rilevata")
                item.setData(Qt.UserRole, None)
                devices_list.addItem(item)
            else:
                for name, data in entries:
                    item = QListWidgetItem(name)
                    item.setData(Qt.UserRole, data)
                    devices_list.addItem(item)
        if dslrs:
            self.camera_panel.dslr_status.setText(
                f"{gphoto_status}: {len(dslrs)} dispositivo/i rilevato/i"
            )
        elif gphoto_status:
            self.camera_panel.dslr_status.setText(gphoto_status)
        self.camera_panel.source.clear()
        self.camera_panel.source.addItem("Nessuna sorgente", None)
        for _name, data in entries:
            self.camera_panel.source.addItem(data[2], data)
        self.statusBar().showMessage(f"Rilevati {len(entries)} dispositivo/i", 4000)

    def _camera_discovery_failed(self, message: str) -> None:
        self.statusBar().showMessage("Errore rilevamento dispositivi", 5000)
        QMessageBox.warning(self, "Errore rilevamento", message)

    def _camera_discovery_finished(self) -> None:
        self._set_camera_discovery_busy(False)
        self._camera_discovery_thread = None

    def _connect_camera(self) -> None:
        data = self.camera_panel.source.currentData()
        if data is None:
            QMessageBox.warning(self, "Nessun dispositivo", "Seleziona una webcam o una fotocamera rilevata.")
            return
        kind, index, name = data[:3]
        if kind == "dslr":
            if not self.gphoto_camera.available:
                QMessageBox.warning(self, "gPhoto2 non disponibile", "Installa gphoto2 per utilizzare fotocamere compatibili su Linux o macOS.")
                return
            self.camera_panel.disconnect_button.setEnabled(True)
            self.camera_panel.capture_button.setEnabled(True)
            self.connected_webcam_index = None
            self.camera_panel.source_status.setText("Connesso — gPhoto2")
            self.camera_panel.source_status.setStyleSheet("color: #34c759; font-weight: 600;")
            self._load_dslr_configs()
            self.statusBar().showMessage(f"Adapter gPhoto2 pronto: {name}", 4000)
            return

        self._disconnect_camera()
        resolutions = data[3] if len(data) > 3 else ()
        self.camera_panel.set_resolutions(resolutions)
        width, height = self.camera_panel.resolution.currentData()
        thread = LiveCaptureThread(index, width, height)
        thread.frame_ready.connect(self._on_webcam_frame)
        thread.connection_failed.connect(self._on_webcam_error)
        thread.finished.connect(self._on_webcam_thread_finished)
        self.live_thread = thread
        self.connected_webcam_index = index
        self.camera_panel.source_status.setText("Connessione in corso…")
        self.camera_panel.source_status.setStyleSheet("color: #fbbf24; font-weight: 600;")
        thread.start()
        self.camera_panel.disconnect_button.setEnabled(True)
        self.camera_panel.capture_button.setEnabled(True)
        self.statusBar().showMessage(f"Connessione a {name}", 4000)

    def _disconnect_camera(self) -> None:
        self.interval_timer.stop()
        self.delay_timer.stop()
        self.camera_panel.interval_mode.setChecked(False)
        self._capture_in_progress = False
        if self.live_thread is not None:
            self.live_thread.stop()
            self.live_thread.wait(2000)
            self.live_thread = None
        self.connected_webcam_index = None
        self.latest_webcam_frame = None
        self.camera_panel.disconnect_button.setEnabled(False)
        self.camera_panel.capture_button.setEnabled(False)
        self.camera_panel.source_status.setText("Disconnesso")
        self.camera_panel.source_status.setStyleSheet("color: #ff8a65; font-weight: 600;")
        self._update_capture_button()
        self.statusBar().showMessage("Fotocamera disconnessa", 4000)

    def _on_webcam_frame(self, frame) -> None:
        self.latest_webcam_frame = frame
        self.camera_panel.source_status.setText("Connesso — Live View attivo")
        self.camera_panel.source_status.setStyleSheet("color: #34c759; font-weight: 600;")
        if not self._playback_mode:
            self.live_view.set_frame(mirror_frame(frame, self.camera_panel.mirror.isChecked()))
            self._selected_frame_index = len(self.project_manager.data.frames)
            self._refresh_onion_skin()

    def _update_webcam_preview(self, enabled: bool) -> None:
        if self.latest_webcam_frame is not None and not self._playback_mode:
            self.live_view.set_frame(mirror_frame(self.latest_webcam_frame, enabled))

    def _on_webcam_error(self, message: str) -> None:
        self.camera_panel.source_status.setText("Errore — disconnesso")
        self.camera_panel.source_status.setStyleSheet("color: #ff8a65; font-weight: 600;")
        QMessageBox.warning(self, "Errore webcam", message)
        self.statusBar().showMessage(message, 5000)

    def _on_webcam_thread_finished(self) -> None:
        if self.live_thread is not None:
            self.camera_panel.disconnect_button.setEnabled(False)
            self.camera_panel.capture_button.setEnabled(False)

    def _load_dslr_configs(self) -> None:
        config_map = {
            "iso": ("/main/imgsettings/iso", self.camera_panel.iso),
            "shutterspeed": ("/main/capturesettings/shutterspeed", self.camera_panel.shutter),
            "aperture": ("/main/capturesettings/aperture", self.camera_panel.aperture),
            "whitebalance": ("/main/imgsettings/whitebalance", self.camera_panel.white_balance),
        }
        for key, (name, combo) in config_map.items():
            choices, current = self.gphoto_camera.get_config(name)
            combo.clear()
            if choices:
                combo.addItems(choices)
                if current:
                    index = combo.findText(current)
                    if index >= 0:
                        combo.setCurrentIndex(index)

    def _set_dslr_config(self, key: str, value: str) -> None:
        names = {
            "iso": "/main/imgsettings/iso",
            "shutterspeed": "/main/capturesettings/shutterspeed",
            "aperture": "/main/capturesettings/aperture",
            "whitebalance": "/main/imgsettings/whitebalance",
        }
        success, message = self.gphoto_camera.set_config(names[key], value)
        self.statusBar().showMessage(message, 4000)
        if not success:
            QMessageBox.warning(self, "Impostazione DSLR", message)

    def _change_brightness(self, value: int) -> None:
        if self.live_thread is not None:
            self.live_thread.capture.set_property(cv2.CAP_PROP_BRIGHTNESS, value)

    def _change_contrast(self, value: int) -> None:
        if self.live_thread is not None:
            self.live_thread.capture.set_property(cv2.CAP_PROP_CONTRAST, value)

    def _change_resolution(self) -> None:
        if self.live_thread is None:
            return
        width, height = self.camera_panel.resolution.currentData()
        self.live_thread.capture.set_property(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.live_thread.capture.set_property(cv2.CAP_PROP_FRAME_HEIGHT, height)

    def _request_capture(self) -> None:
        if self._playback_mode:
            return
        if self._capture_in_progress:
            return
        data = self.camera_panel.source.currentData()
        if data is None:
            QMessageBox.warning(self, "Nessun dispositivo", "Connetti una sorgente prima dello scatto.")
            return
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Crea o apri un progetto prima di acquisire.")
            return

        delay = self.camera_panel.delay.value()
        if delay > 0:
            self._capture_in_progress = True
            self.camera_panel.capture_button.setEnabled(self.interval_timer.isActive())
            self.statusBar().showMessage(f"Scatto tra {delay:g} s", int(delay * 1000))
            self.delay_timer.start(int(delay * 1000))
        else:
            self._capture_now()

    def _capture_now(self) -> None:
        if self.delay_timer.isActive():
            self.delay_timer.stop()
        self._capture_in_progress = True
        data = self.camera_panel.source.currentData()
        if data is None:
            self._capture_finished()
            return

        kind, index, name = data[:3]
        destination = self.project_manager.root / "temp" / f"capture_{len(self.project_manager.data.frames) + 1:06d}.jpg"
        if kind == "dslr":
            success, message = self.gphoto_camera.capture_to(destination)
            if not success:
                QMessageBox.critical(self, "Errore scatto", message)
                self._capture_finished()
                return
        else:
            if self.latest_webcam_frame is None:
                QMessageBox.warning(self, "Frame non disponibile", "Attendi che il Live View riceva un'immagine.")
                self._capture_finished()
                return
            frame = mirror_frame(self.latest_webcam_frame, self.camera_panel.mirror.isChecked())
            if not cv2.imwrite(str(destination), frame):
                QMessageBox.critical(self, "Errore acquisizione", "Impossibile salvare il frame acquisito")
                self._capture_finished()
                return

        try:
            insert_index, scene_id = self._insertion_context()
            imported = self.project_manager.import_images(
                [destination],
                insert_index=insert_index,
                scene_id=scene_id,
            )
            destination.unlink(missing_ok=True)
            self._refresh_project()
            if imported:
                self.timeline.frames.setCurrentRow(insert_index + len(imported) - 1)
            self.project_manager.autosave()
            self.statusBar().showMessage(
                f"Acquisito fotogramma {insert_index + len(imported)}",
                4000,
            )
        except (OSError, ValueError) as error:
            QMessageBox.critical(self, "Errore acquisizione", str(error))
        finally:
            self._capture_finished()

    def _capture_finished(self) -> None:
        self._capture_in_progress = False
        self._update_capture_button()

    def _capture_action(self) -> None:
        if self._playback_mode:
            return
        if self.camera_panel.interval_mode.isChecked():
            if self.interval_timer.isActive():
                self._stop_interval_capture()
            else:
                self._start_interval_capture()
            return
        self._request_capture()

    def _update_capture_button(self) -> None:
        data = self.camera_panel.source.currentData()
        connected = self.connected_webcam_index is not None
        if data is not None:
            connected = connected or (data[0] == "dslr" and self.gphoto_camera.available)
        running = self.interval_timer.isActive()
        button = self.camera_panel.capture_button
        if running:
            button.setText("■  STOP")
        elif self.camera_panel.interval_mode.isChecked():
            button.setText("Inizia Scatti Aut.")
        else:
            button.setText("●  SCATTA")
        button.setProperty("recording", running)
        button.style().unpolish(button)
        button.style().polish(button)
        button.setEnabled(
            connected
            and not self._playback_mode
            and (running or not self._capture_in_progress)
        )
        for action in self._capture_actions:
            action.setText("Stop scatti" if running else "Scatta")
            action.setEnabled(not self._playback_mode)

    def _capture_webcam(self) -> None:
        self._capture_action()

    def _undo_last_capture(self) -> None:
        removed = self.project_manager.remove_last_frame()
        if removed is None:
            self.statusBar().showMessage("Nessun fotogramma da annullare", 4000)
            return
        self._prune_scenes()
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()
        self.statusBar().showMessage("Ultimo fotogramma annullato", 4000)

    def _toggle_interval_capture(self, enabled: bool) -> None:
        if not enabled and self.interval_timer.isActive():
            self._stop_interval_capture()
        elif enabled:
            self.statusBar().showMessage("Modalità programmata selezionata: premi Scatta per avviare", 5000)

    def _toggle_interval_from_menu(self) -> None:
        self.camera_panel.interval_mode.setChecked(not self.camera_panel.interval_mode.isChecked())

    def _start_interval_capture(self) -> None:
        data = self.camera_panel.source.currentData()
        if data is None or self.project_manager.root is None:
            QMessageBox.warning(self, "Scatto programmato", "Connetti una sorgente e apri un progetto.")
            return
        milliseconds = max(100, int(self.camera_panel.interval.value() * 1000))
        self.interval_timer.start(milliseconds)
        self._update_capture_button()
        self.statusBar().showMessage("Scatto programmato avviato", 4000)
        self._request_capture()

    def _stop_interval_capture(self) -> None:
        self.interval_timer.stop()
        if self.delay_timer.isActive():
            self.delay_timer.stop()
            self._capture_in_progress = False
        self._update_capture_button()
        self.statusBar().showMessage("Scatto programmato fermato", 4000)

    def _open_flicker_dialog(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima dell'analisi flicker.")
            return
        dialog = FlickerDialog(
            self.project_manager,
            selected_indices=self.timeline.selected_indices(),
            parent=self,
        )
        dialog.exec()

    def _open_preferences(self) -> None:
        dialog = PreferencesDialog(self.preferences, parent=self)
        if dialog.exec():
            self._set_theme(self.preferences.data["theme"])
            self.statusBar().showMessage("Preferenze salvate", 4000)

    def _set_theme(self, theme: str) -> None:
        app = QApplication.instance()
        apply_modern_theme(app, theme)
        self.preferences.data["theme"] = theme
        self.preferences.save()

    def _restore_layout(self) -> None:
        geometry = self.settings.value("window/geometry")
        if isinstance(geometry, QByteArray):
            self.restoreGeometry(geometry)
        main_state = self.settings.value("layout/main")
        if isinstance(main_state, QByteArray):
            self.main_splitter.restoreState(main_state)
        center_state = self.settings.value("layout/center")
        if isinstance(center_state, QByteArray):
            self.center_splitter.restoreState(center_state)

    def _save_layout(self) -> None:
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("layout/main", self.main_splitter.saveState())
        self.settings.setValue("layout/center", self.center_splitter.saveState())

    def _reset_layout(self) -> None:
        self._layout_reset_requested = True
        self.resize(1280, 800)
        self.main_splitter.setSizes([230, 760, 260])
        self.center_splitter.setSizes([470, 240])
        self.settings.remove("window/geometry")
        self.settings.remove("layout/main")
        self.settings.remove("layout/center")
        self.statusBar().showMessage("Layout ripristinato", 4000)

    def _open_export_dialog(self, format_name: str | None = None) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima dell'esportazione.")
            return
        dialog = ExportDialog(self.project_manager, parent=self, preferences=self.preferences)
        if format_name:
            index = dialog.format.findText(format_name)
            if index >= 0:
                dialog.format.setCurrentIndex(index)
        dialog.exec()

    def _export_sequence_images(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima dell'esportazione.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Scegli la cartella per la sequenza", self._initial_directory())
        if not folder:
            return
        destination = Path(folder)
        self._remember_directory(destination)
        exported = 0
        for index, frame in enumerate(self.project_manager.data.frames):
            relative = frame.correction or frame.original
            source = self.project_manager.root / relative
            if source.exists():
                target = destination / f"frame_{index + 1:06d}{source.suffix.lower()}"
                shutil.copy2(source, target)
                exported += 1
        QMessageBox.information(self, "Sequenza esportata", f"Esportati {exported} fotogrammi in:\n{destination}")

    def _show_project_properties(self) -> None:
        data = self.project_manager.data
        QMessageBox.information(
            self,
            "Proprietà progetto",
            f"Nome: {data.name}\nFotogrammi: {len(data.frames)}\nFPS: {data.fps}\nRisoluzione: {data.width} × {data.height}",
        )

    def _open_project_folder(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto.")
            return
        folder = str(self.project_manager.root)
        if os.name == "nt":
            os.startfile(folder)
        elif hasattr(os, "uname") and os.uname().sysname == "Darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])

    def _open_acquisition_settings(self) -> None:
        self.camera_panel.delay.setFocus()
        self.statusBar().showMessage("Impostazioni acquisizione disponibili nel pannello fotocamera", 4000)

    def _toggle_timeline_zoom(self) -> None:
        slider = self.timeline.zoom_slider
        slider.setValue(100 if slider.value() == 0 else 0)

    def _show_help(self) -> None:
        dialog = UserManualDialog(self)
        dialog.exec()

    def _show_about(self) -> None:
        QMessageBox.about(self, "Informazioni su StopMotion Studio", "StopMotion Studio 0.1.0\nAnimazione stop motion professionale")

    def _open_audio_studio(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima di usare Audio Studio.")
            return
        dialog = AudioStudioDialog(self.project_manager, parent=self, preferences=self.preferences)
        dialog.exec()
        self.project_manager.autosave()
        self._refresh_project()

    def _edit_audio_track(self, track_id: str, changes: dict) -> None:
        track = next(
            (item for item in self.project_manager.data.audio_tracks if item.id == track_id),
            None,
        )
        if track is None:
            return
        allowed = {"offset_seconds", "trim_start", "trim_end", "fade_in", "fade_out", "volume"}
        for key, value in changes.items():
            if key in allowed:
                adjusted_value = max(0.0, float(value))
                if key == "volume":
                    adjusted_value = min(4.0, adjusted_value)
                setattr(track, key, adjusted_value)
        self.project_manager.dirty = True

    def _finish_audio_timeline_edit(self) -> None:
        if self.project_manager.root is not None and self.project_manager.dirty:
            self.project_manager.autosave()

    def _remove_audio_timeline_track(self, track_id: str) -> None:
        if self.project_manager.remove_audio_track(track_id) is None:
            return
        self.project_manager.autosave()
        self._refresh_project()

    def _split_audio_track(self, track_id: str, split_time_seconds: float) -> None:
        track = next(
            (item for item in self.project_manager.data.audio_tracks if item.id == track_id),
            None,
        )
        if track is None or self.project_manager.root is None:
            return
        try:
            source_duration = ffprobe_duration(self.project_manager.root / track.file)
        except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
            QMessageBox.warning(self, "Taglio audio", str(error))
            return
        source_split = track.trim_start + split_time_seconds - track.offset_seconds
        source_end = source_duration - track.trim_end
        if not (track.trim_start < source_split < source_end):
            return

        right_track = deepcopy(track)
        existing_ids = {item.id for item in self.project_manager.data.audio_tracks}
        number = len(existing_ids) + 1
        while f"audio_{number:06d}" in existing_ids:
            number += 1
        right_track.id = f"audio_{number:06d}"
        right_track.name = f"{track.name} (taglio)"
        right_track.offset_seconds = split_time_seconds
        right_track.trim_start = source_split
        track.fade_out = 0.0
        right_track.fade_in = 0.0
        track.trim_end = source_duration - source_split
        self.project_manager.data.audio_tracks.append(right_track)
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()

    def _open_image_editor(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima dell'editing immagini.")
            return
        selected = self.timeline.selected_indices()
        if not selected and self.timeline.frames.currentRow() >= 0:
            selected = [self.timeline.frames.currentRow()]
        dialog = ImageEditorDialog(
            self.project_manager,
            selected_indices=selected,
            parent=self,
        )
        dialog.exec()
        self._refresh_project()

    def _snapshot_frames(self) -> list[Frame]:
        return deepcopy(self.project_manager.data.frames)

    def _commit_edit(self) -> None:
        self._prune_scenes()
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()

    def _reorder_scenes_from_list(self) -> None:
        scene_ids = [
            self.project_panel.scene_list.item(index).data(Qt.UserRole)
            for index in range(self.project_panel.scene_list.count())
        ]
        self._reorder_scenes(scene_ids)

    def _reorder_scenes(self, scene_ids: list[str]) -> None:
        scenes_by_id = {scene.id: scene for scene in self.project_manager.data.scenes}
        if (
            len(scene_ids) != len(scenes_by_id)
            or len(set(scene_ids)) != len(scene_ids)
            or set(scene_ids) != set(scenes_by_id)
        ):
            self._refresh_project()
            return
        if scene_ids == [scene.id for scene in self.project_manager.data.scenes]:
            return

        frames = self.project_manager.data.frames
        scene_positions = {
            scene_id: [
                index for index, frame in enumerate(frames)
                if frame.scene_id == scene_id
            ]
            for scene_id in scene_ids
        }
        for scene_id, indices in scene_positions.items():
            if indices and indices != list(range(indices[0], indices[-1] + 1)):
                self.statusBar().showMessage(
                    "Riordina prima le scene con intervalli contigui.",
                    5000,
                )
                self._refresh_project()
                return

        ordered_scene_blocks = {
            scene_id: [frames[index] for index in indices]
            for scene_id, indices in scene_positions.items()
            if indices
        }
        scene_slots = set(ordered_scene_blocks)
        ordered_ids = iter(
            scene_id for scene_id in scene_ids if scene_id in scene_slots
        )
        reordered_frames: list[Frame] = []
        index = 0
        while index < len(frames):
            scene_id = frames[index].scene_id
            if scene_id in scene_slots:
                # Replace each scene's existing timeline slot with the new list order.
                assigned_scene_id = next(ordered_ids)
                reordered_frames.extend(ordered_scene_blocks[assigned_scene_id])
                index = scene_positions[scene_id][-1] + 1
                continue
            reordered_frames.append(frames[index])
            index += 1

        self.project_manager.data.scenes = [
            scenes_by_id[scene_id] for scene_id in scene_ids
        ]
        current_frame_id = (
            frames[self.timeline.frames.currentRow()].id
            if 0 <= self.timeline.frames.currentRow() < len(frames)
            else None
        )
        self.project_manager.replace_frames(reordered_frames)
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()
        if current_frame_id is not None:
            row = next(
                (
                    row for row, frame in enumerate(reordered_frames)
                    if frame.id == current_frame_id
                ),
                -1,
            )
            if row >= 0:
                self.timeline.frames.setCurrentRow(row)

    def _delete_scene(self, scene_id: str) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return
        for frame in self.project_manager.data.frames:
            if frame.scene_id == scene_id:
                frame.scene_id = None
        self.project_manager.data.scenes.remove(scene)
        self._commit_edit()
        self.statusBar().showMessage(
            f"Scena eliminata; {len(self._scene_free_indices())} fotogrammi restano liberi.",
            5000,
        )

    def _delete_scene_with_frames(self, scene_id: str) -> None:
        scene = next(
            (entry for entry in self.project_manager.data.scenes if entry.id == scene_id),
            None,
        )
        if scene is None:
            return

        indices = self._scene_indices(scene_id)
        frame_count = len(indices)
        first_reply = QMessageBox.question(
            self,
            "Elimina scena e fotogrammi",
            f"Eliminare definitivamente la scena «{scene.name}» e i suoi {frame_count} fotogrammi?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if first_reply != QMessageBox.Yes:
            return

        second_reply = QMessageBox.question(
            self,
            "Conferma definitiva",
            "Questa operazione cancellerà anche i file dei fotogrammi. Confermi una seconda volta?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if second_reply != QMessageBox.Yes:
            return

        self.project_history.push(self._snapshot_frames())
        for index in reversed(indices):
            self.project_manager.delete_frame(index)
        self.project_manager.data.scenes.remove(scene)
        self._commit_edit()
        self.statusBar().showMessage(
            f"Scena «{scene.name}» e {frame_count} fotogrammi eliminati",
            5000,
        )

    def _scene_free_indices(self) -> list[int]:
        existing_scene_ids = {scene.id for scene in self.project_manager.data.scenes}
        return [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id is None or frame.scene_id not in existing_scene_ids
        ]

    def _prune_scenes(self) -> None:
        assigned_scene_ids = {
            frame.scene_id for frame in self.project_manager.data.frames if frame.scene_id
        }
        self.project_manager.data.scenes = [
            scene for scene in self.project_manager.data.scenes
            if scene.id in assigned_scene_ids
        ]

    def _delete_selected_frames(self) -> None:
        indices = self.timeline.selected_indices()
        if not indices and self.timeline.frames.currentRow() >= 0:
            indices = [self.timeline.frames.currentRow()]
        if not indices:
            return
        selection_start = indices[0]
        self.project_history.push(self._snapshot_frames())
        for index in reversed(indices):
            self.project_manager.delete_frame(index)
        self._commit_edit()
        if self.project_manager.data.frames:
            self.timeline.frames.setCurrentRow(
                min(selection_start, len(self.project_manager.data.frames) - 1)
            )

    def _duplicate_selected_frames(self) -> None:
        indices = self.timeline.selected_indices()
        if not indices:
            return
        self.project_history.push(self._snapshot_frames())
        self.project_manager.duplicate_frames(indices)
        self._commit_edit()

    def _copy_frames(self) -> None:
        indices = self.timeline.selected_indices()
        if indices:
            self._clipboard_frames = deepcopy([self.project_manager.data.frames[index] for index in indices])
            self.statusBar().showMessage(f"Copiati {len(indices)} fotogrammi", 4000)

    def _cut_frames(self) -> None:
        indices = self.timeline.selected_indices()
        if not indices:
            return
        self.project_history.push(self._snapshot_frames())
        self._clipboard_frames = deepcopy([self.project_manager.data.frames[index] for index in indices])
        for index in reversed(indices):
            self.project_manager.delete_frame(index)
        self._commit_edit()

    def _paste_frames(self) -> None:
        if not self._clipboard_frames:
            return
        target = max(0, self.timeline.frames.currentRow() + 1)
        self.project_history.push(self._snapshot_frames())
        pasted = deepcopy(self._clipboard_frames)
        for offset, frame in enumerate(pasted):
            frame.id = f"frame_{len(self.project_manager.data.frames) + offset + 1:06d}"
        self.project_manager.data.frames[target:target] = pasted
        self.project_manager.dirty = True
        self._commit_edit()

    def _undo_edit(self) -> None:
        state = self.project_history.undo(self._snapshot_frames())
        if state is None:
            self.statusBar().showMessage("Nessuna modifica da annullare", 4000)
            return
        self.project_manager.replace_frames(state)
        self._commit_edit()

    def _redo_edit(self) -> None:
        state = self.project_history.redo(self._snapshot_frames())
        if state is None:
            self.statusBar().showMessage("Nessuna modifica da ripristinare", 4000)
            return
        self.project_manager.replace_frames(state)
        self._commit_edit()

    def _sync_timeline_order(self) -> None:
        if self.project_manager.root is None:
            return
        by_id = {frame.id: frame for frame in self.project_manager.data.frames}
        ordered = []
        for index in range(self.timeline.frames.count()):
            frame_id = self.timeline.frames.item(index).data(Qt.UserRole)
            if frame_id in by_id:
                ordered.append(by_id[frame_id])
        if ordered and ordered != self.project_manager.data.frames:
            self.project_history.push(self._snapshot_frames())
            self.project_manager.replace_frames(ordered)
            self._prune_scenes()
            self._commit_edit()

    def _move_frames_to_scene(self, frame_ids: list[str], target_scene_id: str) -> None:
        frames = self.project_manager.data.frames
        by_id = {frame.id: frame for frame in frames}
        moved_ids = set(frame_ids)
        if not moved_ids or len(moved_ids) != len(frame_ids) or not moved_ids.issubset(by_id):
            return
        target_scene = next(
            (scene for scene in self.project_manager.data.scenes if scene.id == target_scene_id),
            None,
        )
        if target_scene is None:
            return

        source_indices = [index for index, frame in enumerate(frames) if frame.id in moved_ids]
        if source_indices != list(range(source_indices[0], source_indices[-1] + 1)):
            self.statusBar().showMessage("Per spostare i fotogrammi trascinati, seleziona un intervallo contiguo.", 5000)
            return
        source_scene_ids = {by_id[frame_id].scene_id for frame_id in moved_ids}
        if len(source_scene_ids) != 1:
            self.statusBar().showMessage("Sposta fotogrammi appartenenti a una sola scena per volta.", 5000)
            return
        if target_scene_id in source_scene_ids:
            return
        source_scene_id = next(iter(source_scene_ids))

        remaining = [frame for frame in frames if frame.id not in moved_ids]
        target_indices = [
            index for index, frame in enumerate(remaining)
            if frame.scene_id == target_scene_id
        ]
        if not target_indices or target_indices != list(range(target_indices[0], target_indices[-1] + 1)):
            self.statusBar().showMessage("La scena di destinazione non è un intervallo contiguo.", 5000)
            return
        if source_scene_id is not None:
            remaining_source_indices = [
                index for index, frame in enumerate(remaining)
                if frame.scene_id == source_scene_id
            ]
            if (
                not remaining_source_indices
                or remaining_source_indices
                != list(range(remaining_source_indices[0], remaining_source_indices[-1] + 1))
            ):
                self.statusBar().showMessage(
                    "Sposta fotogrammi da un bordo della scena per mantenerla contigua.",
                    5000,
                )
                return

        moved_frames = [frames[index] for index in source_indices]
        self.project_history.push(self._snapshot_frames())
        for frame in moved_frames:
            frame.scene_id = target_scene_id
        insert_at = target_indices[-1] + 1
        remaining[insert_at:insert_at] = moved_frames
        self.project_manager.data.frames = remaining
        self._commit_edit()
        moved_indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.id in moved_ids
        ]
        self.timeline.select_indices(moved_indices)

    def _set_selected_frame_duration(self, value: float) -> None:
        index = self.timeline.frames.currentRow()
        if index < 0 or index >= len(self.project_manager.data.frames):
            return
        self.project_history.push(self._snapshot_frames())
        self.project_manager.data.frames[index].duration = value
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()

    def _previous_frame(self) -> None:
        row = max(0, self.timeline.frames.currentRow() - 1)
        self.timeline.frames.setCurrentRow(row)

    def _previous_second(self) -> None:
        self._step_frames(-max(1, self.project_manager.data.fps))

    def _next_frame(self) -> None:
        self._step_frames(1)

    def _next_second(self) -> None:
        self._step_frames(max(1, self.project_manager.data.fps))

    def _step_frames(self, offset: int) -> None:
        frame_count = self.timeline.frames.count()
        if frame_count == 0:
            return
        current_row = self.timeline.frames.currentRow()
        if current_row < 0:
            current_row = 0
        row = max(0, min(frame_count - 1, current_row + offset))
        self.timeline.frames.setCurrentRow(row)

    def _first_frame(self) -> None:
        self.timeline.frames.setCurrentRow(0)

    def _last_frame(self) -> None:
        frame_count = self.timeline.frames.count()
        if frame_count:
            self.timeline.frames.setCurrentRow(frame_count - 1)

    def _show_timeline_context_menu(self, position) -> None:
        row = self.timeline.frames.indexAt(position).row()
        if row >= 0 and not self.timeline.frames.item(row).isSelected():
            self.timeline.frames.clearSelection()
            self.timeline.frames.setCurrentRow(row)
            self.timeline.frames.item(row).setSelected(True)
        menu = QMenu(self)
        menu.addAction("Copia", self._copy_frames)
        menu.addAction("Taglia", self._cut_frames)
        menu.addAction("Incolla", self._paste_frames)
        menu.addSeparator()
        menu.addAction("Crea scena dalla selezione", self._create_scene_from_selection)
        if 0 <= row < len(self.project_manager.data.frames):
            frame = self.project_manager.data.frames[row]
            scene = next(
                (item for item in self.project_manager.data.scenes if item.id == frame.scene_id),
                None,
            )
            if scene is not None:
                scene_indices = self._scene_indices(scene.id)
                menu.addAction(
                    f"Transizione dopo {scene.name}…",
                    lambda checked=False, scene_id=scene.id: self._edit_scene_transition(scene_id),
                )
                menu.addAction(
                    "Rimuovi dalla scena",
                    lambda checked=False, scene_id=scene.id: self._remove_scene_assignment(scene_id),
                )
                if scene_indices == list(range(scene_indices[0], scene_indices[-1] + 1)):
                    if len(scene_indices) > 2 and row in {scene_indices[0], scene_indices[-1]}:
                        menu.addAction(
                            "Riduci scena da questo bordo",
                            lambda checked=False, scene_id=scene.id, frame_index=row: (
                                self._resize_scene_range(scene_id, frame_index, extend=False)
                            ),
                        )
                    if row == scene_indices[0] and row > 0:
                        previous_frame = self.project_manager.data.frames[row - 1]
                        if previous_frame.scene_id is None:
                            menu.addAction(
                                "Estendi scena al fotogramma precedente",
                                lambda checked=False, scene_id=scene.id, frame_index=row - 1: (
                                    self._resize_scene_range(scene_id, frame_index, extend=True)
                                ),
                            )
                    if row == scene_indices[-1] and row + 1 < len(self.project_manager.data.frames):
                        following_frame = self.project_manager.data.frames[row + 1]
                        if following_frame.scene_id is None:
                            menu.addAction(
                                "Estendi scena al fotogramma successivo",
                                lambda checked=False, scene_id=scene.id, frame_index=row + 1: (
                                    self._resize_scene_range(scene_id, frame_index, extend=True)
                                ),
                            )
            menu.addSeparator()
        menu.addAction("Duplica fotogramma/selezione", self._duplicate_selected_frames)
        menu.addAction("Elimina fotogramma/selezione", self._delete_selected_frames)
        menu.exec(self.timeline.frames.mapToGlobal(position))

    def _scene_indices(self, scene_id: str) -> list[int]:
        return [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]

    def _resize_scene_range(self, scene_id: str, frame_index: int, extend: bool) -> None:
        scene_indices = self._scene_indices(scene_id)
        if not scene_indices or scene_indices != list(range(scene_indices[0], scene_indices[-1] + 1)):
            return
        if not 0 <= frame_index < len(self.project_manager.data.frames):
            return
        frame = self.project_manager.data.frames[frame_index]
        if extend:
            is_adjacent = frame_index in {scene_indices[0] - 1, scene_indices[-1] + 1}
            if not is_adjacent or frame.scene_id is not None:
                return
            frame.scene_id = scene_id
        else:
            is_edge = frame_index in {scene_indices[0], scene_indices[-1]}
            if not is_edge or len(scene_indices) <= 2:
                return
            frame.scene_id = None
        self._save_scene_changes(scene_id)

    def _create_scene_from_selection(self, scene_name: str | None = None) -> None:
        indices = self.timeline.selected_indices()
        if len(indices) < 2:
            QMessageBox.information(
                self,
                "Crea scena",
                "Seleziona almeno due fotogrammi consecutivi per creare una scena.",
            )
            return
        if indices != list(range(indices[0], indices[-1] + 1)):
            QMessageBox.warning(
                self,
                "Selezione non contigua",
                "Una scena deve contenere fotogrammi consecutivi.",
            )
            return
        existing_scene_ids = {scene.id for scene in self.project_manager.data.scenes}
        if any(
            self.project_manager.data.frames[index].scene_id in existing_scene_ids
            for index in indices
        ):
            QMessageBox.information(
                self,
                "Selezione non libera",
                "Per ricostruire una scena, seleziona solo fotogrammi liberi.",
            )
            return

        scene_id = self._next_scene_id()
        number = int(scene_id.rsplit("_", 1)[1])
        if scene_name is None:
            from PySide6.QtWidgets import QInputDialog

            scene_name, accepted = QInputDialog.getText(
                self,
                "Crea scena",
                "Nome scena:",
                text=f"Scena {number}",
            )
            if not accepted:
                return
        scene_name = scene_name.strip()
        if not scene_name:
            return
        scene = Scene(scene_id, scene_name)
        self.project_manager.data.scenes.append(scene)
        for index in indices:
            self.project_manager.data.frames[index].scene_id = scene.id
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()
        for index in indices:
            self.timeline.frames.item(index).setSelected(True)
        self.timeline.frames.setCurrentRow(indices[0])

    def _edit_scene_transition(self, scene_id: str) -> None:
        scene = next(
            (item for item in self.project_manager.data.scenes if item.id == scene_id),
            None,
        )
        if scene is None:
            return
        scene_indices = [
            index
            for index, frame in enumerate(self.project_manager.data.frames)
            if frame.scene_id == scene_id
        ]
        if not scene_indices or scene_indices[-1] + 1 >= len(self.project_manager.data.frames):
            QMessageBox.information(
                self,
                "Transizione",
                "Aggiungi una scena successiva per applicare una transizione.",
            )
            return
        next_scene_id = self.project_manager.data.frames[scene_indices[-1] + 1].scene_id
        if not next_scene_id or next_scene_id == scene_id:
            QMessageBox.information(
                self,
                "Transizione",
                "Crea una scena successiva subito dopo questa scena.",
            )
            return
        outgoing_frame = self.project_manager.data.frames[scene_indices[-1]]
        incoming_frame = self.project_manager.data.frames[scene_indices[-1] + 1]
        dialog = SceneTransitionDialog(
            scene,
            self,
            self.project_manager.root / (outgoing_frame.correction or outgoing_frame.original),
            self.project_manager.root / (incoming_frame.correction or incoming_frame.original),
        )
        if dialog.exec() != QDialog.Accepted:
            return
        (
            scene.transition_type,
            scene.transition_duration,
            scene.transition_extends_duration,
        ) = dialog.values()
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()

    def _remove_scene_assignment(self, scene_id: str) -> None:
        selected = self.timeline.selected_indices()
        if not selected:
            return
        for index in selected:
            if self.project_manager.data.frames[index].scene_id == scene_id:
                self.project_manager.data.frames[index].scene_id = None
        self._prune_scenes()
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self._refresh_project()

    def _playback_speed(self) -> float:
        return self.project_panel.speed.currentData() or 1.0

    def _loop_changed(self, enabled: bool) -> None:
        self.project_manager.data.loop_preview = enabled
        self.project_manager.dirty = True

    def _playback_settings_changed(self) -> None:
        self._refresh_project()
        if self.playback_timer.isActive():
            self._restart_playback_timer()

    def _show_playback_frame(self, index: int) -> None:
        if not (0 <= index < len(self.project_manager.data.frames)):
            return
        frame = self.project_manager.data.frames[index]
        relative = frame.correction or frame.original
        path = self.project_manager.root / relative
        self.live_view.clear_onion_overlays()
        self.timeline.frames.setCurrentRow(index)
        self.live_view.set_preview(path)
        duration, boundaries = self._timeline_timing()
        fps = max(1, self.project_manager.data.fps)
        current_seconds = boundaries[min(index, len(boundaries) - 1)]
        self.timeline.set_time(duration, current_seconds, fps, boundaries)
        self._sync_preview_audio()

    def _restart_playback_timer(self) -> None:
        index = self.timeline.frames.currentRow()
        if not (0 <= index < len(self.project_manager.data.frames)):
            return
        frame = self.project_manager.data.frames[index]
        milliseconds = max(1, round(frame_duration_seconds(frame.duration, self.project_manager.data.fps, self._playback_speed()) * 1000))
        self.playback_timer.start(milliseconds)

    def _sync_preview_audio(self) -> None:
        if self.project_manager.root is None:
            self._stop_preview_audio()
            return
        current_index = max(0, self.timeline.frames.currentRow())
        _, boundaries = self._timeline_timing()
        current_seconds = boundaries[min(current_index, len(boundaries) - 1)]
        active_track_ids: set[str] = set()
        for track in self.project_manager.data.audio_tracks:
            path = self.project_manager.root / track.file
            if not path.exists():
                continue
            try:
                stat = path.stat()
                cache_key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
                source_duration = self._preview_audio_durations.get(cache_key)
                if source_duration is None:
                    source_duration = ffprobe_duration(path)
                    self._preview_audio_durations[cache_key] = source_duration
            except (OSError, RuntimeError, subprocess.TimeoutExpired) as error:
                self.statusBar().showMessage(f"Impossibile leggere la traccia «{track.name}»: {error}", 5000)
                continue
            clip_duration = max(0.0, source_duration - track.trim_start - track.trim_end)
            clip_end = track.offset_seconds + clip_duration
            if not (track.offset_seconds <= current_seconds < clip_end):
                continue

            active_track_ids.add(track.id)
            player, audio_output = self._preview_player_for_track(track.id)
            source = QUrl.fromLocalFile(str(path.resolve()))
            source_changed = player.source() != source
            if source_changed:
                player.setSource(source)
            audio_output.setVolume(max(0.0, min(1.0, track.volume)))
            seek_ms = max(0, int((track.trim_start + current_seconds - track.offset_seconds) * 1000))
            if source_changed or player.playbackState() != QMediaPlayer.PlayingState:
                player.setPosition(seek_ms)
                player.play()
            elif abs(player.position() - seek_ms) > 350:
                player.setPosition(seek_ms)

        project_track_ids = {track.id for track in self.project_manager.data.audio_tracks}
        for track_id, (player, audio_output) in list(self._preview_audio_players.items()):
            if track_id not in active_track_ids:
                player.stop()
            if track_id not in project_track_ids:
                player.deleteLater()
                audio_output.deleteLater()
                self._preview_audio_players.pop(track_id)

    def _preview_player_for_track(self, track_id: str) -> tuple[QMediaPlayer, QAudioOutput]:
        existing = self._preview_audio_players.get(track_id)
        if existing is not None:
            return existing
        player = QMediaPlayer(self)
        audio_output = QAudioOutput(self)
        player.setAudioOutput(audio_output)
        self._preview_audio_players[track_id] = (player, audio_output)
        return player, audio_output

    def _stop_preview_audio(self) -> None:
        for player, _ in self._preview_audio_players.values():
            player.stop()

    def _play_preview(self, selected_scene_only: bool = False) -> None:
        if not self.project_manager.data.frames:
            self.statusBar().showMessage("Nessun fotogramma da riprodurre", 4000)
            return
        if self.playback_timer.isActive():
            return

        self._playback_range = None
        selected_scene = (
            self.project_panel.scene_list.currentItem()
            if selected_scene_only
            else None
        )
        if selected_scene is not None:
            scene_id = selected_scene.data(Qt.UserRole)
            scene_indices = self._scene_indices(scene_id)
            if not scene_indices:
                self.statusBar().showMessage("La scena selezionata non contiene fotogrammi", 4000)
                return
            if scene_indices != list(range(scene_indices[0], scene_indices[-1] + 1)):
                QMessageBox.warning(
                    self,
                    "Anteprima scena",
                    "La scena non è contigua nella timeline e non può essere riprodotta da sola.",
                )
                return
            self._playback_range = (scene_indices[0], scene_indices[-1])

        index = self.timeline.frames.currentRow()
        if self._playback_range is not None:
            start, end = self._playback_range
            if not start <= index <= end:
                index = start
        elif index < 0 or index >= len(self.project_manager.data.frames):
            index = 0

        self._playback_resume_index = index
        self._playback_paused = False
        self._playback_mode = True
        self._update_capture_button()
        self._show_playback_frame(index)
        self._restart_playback_timer()
        mode = "scena selezionata" if self._playback_range is not None else "sequenza"
        self.statusBar().showMessage(f"Modalità visualizzazione — riproduzione {mode}", 4000)

    def _pause_preview(self) -> None:
        if self.playback_timer.isActive():
            self.playback_timer.stop()
            for player, _ in self._preview_audio_players.values():
                player.pause()
            self._playback_paused = True
            self.statusBar().showMessage("Anteprima in pausa", 4000)
        elif self._playback_paused:
            self._playback_paused = False
            self._sync_preview_audio()
            self._restart_playback_timer()
            self.statusBar().showMessage("Riproduzione ripresa", 4000)

    def _stop_preview(self, restore_start: bool = False) -> None:
        was_playback_mode = self._playback_mode
        resume_index = self._playback_resume_index
        scene_playback = self._playback_range is not None
        self.playback_timer.stop()
        self._stop_preview_audio()
        self._playback_paused = False
        self._playback_mode = False
        self._playback_range = None
        self._playback_resume_index = None
        if self.project_manager.data.frames:
            target_index = (
                resume_index
                if restore_start or scene_playback
                else 0
            )
            if target_index is None or not 0 <= target_index < len(self.project_manager.data.frames):
                target_index = 0
            self.timeline.frames.setCurrentRow(target_index)
            if self.latest_webcam_frame is not None and self.live_thread is not None:
                self.live_view.set_frame(
                    mirror_frame(self.latest_webcam_frame, self.camera_panel.mirror.isChecked())
                )
            self._refresh_onion_skin()
        self._update_capture_button()
        if was_playback_mode:
            self.statusBar().showMessage("Modalità inserimento fotogramma", 4000)
        else:
            self.statusBar().showMessage("Anteprima fermata", 4000)

    def _advance_playback(self) -> None:
        count = len(self.project_manager.data.frames)
        if count == 0:
            self._stop_preview()
            return
        index = self.timeline.frames.currentRow()
        next_index = index + 1
        start, end = self._playback_range or (0, count - 1)
        if next_index > end:
            if self.project_panel.loop.isChecked():
                next_index = start
            else:
                self._stop_preview(restore_start=True)
                return
        self._show_playback_frame(next_index)
        self._restart_playback_timer()

    def _toggle_fullscreen_preview(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _shortcut_matches(self, event, action: str) -> bool:
        configured = self.preferences.data["shortcuts"][action]
        try:
            actual = QKeySequence(event.keyCombination()).toString(QKeySequence.NativeText)
        except AttributeError:
            actual = ""
        wanted = QKeySequence(configured).toString(QKeySequence.NativeText)
        return bool(actual and wanted and actual.lower() == wanted.lower())

    def keyPressEvent(self, event) -> None:
        if self._shortcut_matches(event, "undo"):
            self._undo_edit()
            event.accept()
            return
        if self._shortcut_matches(event, "redo"):
            self._redo_edit()
            event.accept()
            return
        if self._shortcut_matches(event, "save"):
            self._save_project()
            event.accept()
            return
        if self._shortcut_matches(event, "play_preview"):
            self._play_preview()
            event.accept()
            return
        if self._shortcut_matches(event, "capture") and not event.isAutoRepeat():
            self._capture_action()
            event.accept()
            return
        if self._shortcut_matches(event, "delete_frame"):
            self._delete_selected_frames()
            event.accept()
            return
        if self._shortcut_matches(event, "previous_frame"):
            self._previous_frame()
            event.accept()
            return
        if self._shortcut_matches(event, "next_frame"):
            self._next_frame()
            event.accept()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        if not self._layout_reset_requested:
            self._save_layout()
        self.interval_timer.stop()
        self.delay_timer.stop()
        self.playback_timer.stop()
        self._stop_preview_audio()
        self._disconnect_camera()
        if not self._confirm_close_project():
            event.ignore()
            return
        event.accept()

    def _announce(self, text: str) -> None:
        self.statusBar().showMessage(text, 4000)
