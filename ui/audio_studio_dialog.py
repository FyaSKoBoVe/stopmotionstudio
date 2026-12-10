"""Audio Studio dialog with tracks, preview and recording controls."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ..core.audio import SUPPORTED_AUDIO_SUFFIXES, ffprobe_duration, record_audio, trim_audio


class AudioStudioDialog(QDialog):
    def __init__(self, project_manager, parent=None, preferences=None):
        super().__init__(parent)
        self.project_manager = project_manager
        self.preferences = preferences
        self.setWindowTitle("Audio Studio")
        self.resize(760, 470)

        layout = QHBoxLayout(self)
        left = QVBoxLayout()
        self.track_list = QListWidget()
        self.track_list.setDragEnabled(True)
        self.track_list.setAcceptDrops(True)
        self.track_list.setDragDropMode(QListWidget.InternalMove)
        left.addWidget(QLabel("Tracce audio"))
        left.addWidget(self.track_list)

        buttons = QHBoxLayout()
        import_button = QPushButton("Importa")
        import_button.clicked.connect(self.import_audio)
        record_button = QPushButton("Registra")
        record_button.clicked.connect(self.record_audio)
        remove_button = QPushButton("Rimuovi")
        remove_button.clicked.connect(self.remove_track)
        buttons.addWidget(import_button)
        buttons.addWidget(record_button)
        buttons.addWidget(remove_button)
        left.addLayout(buttons)
        layout.addLayout(left, 2)

        right = QVBoxLayout()
        right.addWidget(QLabel("Proprietà traccia"))
        controls = QFormLayout()
        self.offset = QDoubleSpinBox(); self.offset.setRange(0, 86400); self.offset.setDecimals(2); self.offset.setSuffix(" s")
        self.trim_start = QDoubleSpinBox(); self.trim_start.setRange(0, 86400); self.trim_start.setDecimals(2); self.trim_start.setSuffix(" s")
        self.trim_end = QDoubleSpinBox(); self.trim_end.setRange(0, 86400); self.trim_end.setDecimals(2); self.trim_end.setSuffix(" s")
        self.volume = QDoubleSpinBox(); self.volume.setRange(0, 4); self.volume.setDecimals(2); self.volume.setValue(1)
        self.fade_in = QDoubleSpinBox(); self.fade_in.setRange(0, 86400); self.fade_in.setDecimals(2); self.fade_in.setSuffix(" s")
        self.fade_out = QDoubleSpinBox(); self.fade_out.setRange(0, 86400); self.fade_out.setDecimals(2); self.fade_out.setSuffix(" s")
        for label, widget in (
            ("Posizione", self.offset),
            ("Taglio inizio", self.trim_start),
            ("Taglio fine", self.trim_end),
            ("Volume", self.volume),
            ("Dissolvenza ingresso", self.fade_in),
            ("Dissolvenza uscita", self.fade_out),
        ):
            controls.addRow(label, widget)
        right.addLayout(controls)

        action_buttons = QHBoxLayout()
        preview_button = QPushButton("Anteprima")
        preview_button.clicked.connect(self.preview_track)
        stop_button = QPushButton("Stop")
        stop_button.clicked.connect(self.stop_preview)
        save_button = QPushButton("Applica")
        save_button.clicked.connect(self.apply_track_settings)
        action_buttons.addWidget(preview_button)
        action_buttons.addWidget(stop_button)
        action_buttons.addWidget(save_button)
        right.addLayout(action_buttons)

        self.status = QLabel("Nessuna traccia selezionata")
        right.addWidget(self.status)
        layout.addLayout(right, 3)

        self.track_list.currentRowChanged.connect(self.load_track)
        self.track_list.model().rowsMoved.connect(lambda *args: self.sync_track_order())
        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)

        self.refresh_tracks()

    def sync_track_order(self) -> None:
        by_id = {track.id: track for track in self.project_manager.data.audio_tracks}
        ordered = []
        for index in range(self.track_list.count()):
            track_id = self.track_list.item(index).data(32)
            if track_id in by_id:
                ordered.append(by_id[track_id])
        if ordered:
            self.project_manager.data.audio_tracks = ordered
            self.project_manager.dirty = True

    def refresh_tracks(self) -> None:
        self.track_list.clear()
        if self.project_manager.root is None:
            return
        for track in self.project_manager.data.audio_tracks:
            item = QListWidgetItem(track.name)
            item.setData(32, track.id)
            self.track_list.addItem(item)
        if self.project_manager.data.audio_tracks:
            self.track_list.setCurrentRow(0)

    def _selected_track(self):
        item = self.track_list.currentItem()
        if item is None:
            return None
        track_id = item.data(32)
        for track in self.project_manager.data.audio_tracks:
            if track.id == track_id:
                return track
        return None

    def import_audio(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Crea o apri un progetto prima di importare audio.")
            return
        remembered = self.preferences.data.get("last_directory", "") if self.preferences else ""
        initial_directory = remembered if remembered and Path(remembered).is_dir() else str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Importa audio",
            initial_directory,
            "Audio (*.wav *.mp3 *.aac *.m4a *.flac *.ogg)",
        )
        if files and self.preferences is not None:
            directory = Path(files[0]).expanduser().parent.resolve()
            self.preferences.data["last_directory"] = str(directory)
            self.preferences.save()
        for file_name in files:
            source = Path(file_name)
            if source.suffix.lower() not in SUPPORTED_AUDIO_SUFFIXES:
                continue
            try:
                self.project_manager.import_audio(source)
            except (OSError, ValueError) as error:
                QMessageBox.critical(self, "Errore importazione", str(error))
        self.project_manager.autosave()
        self.refresh_tracks()

    def record_audio(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Crea o apri un progetto prima della registrazione.")
            return
        destination = self.project_manager.root / "temp" / f"recording_{len(self.project_manager.data.audio_tracks) + 1:06d}.wav"
        try:
            record_audio(destination, duration_seconds=10.0)
            track = self.project_manager.import_audio(destination)
            destination.unlink(missing_ok=True)
            self.project_manager.autosave()
            self.refresh_tracks()
            self.status.setText(f"Registrato: {track.name}")
        except Exception as error:
            QMessageBox.critical(self, "Errore registrazione", str(error))

    def remove_track(self) -> None:
        track = self._selected_track()
        if track is None:
            return
        self.project_manager.remove_audio_track(track.id)
        self.project_manager.autosave()
        self.refresh_tracks()

    def load_track(self, row: int) -> None:
        track = self._selected_track()
        if track is None:
            self.status.setText("Nessuna traccia selezionata")
            return
        self.offset.setValue(track.offset_seconds)
        self.trim_start.setValue(track.trim_start)
        self.trim_end.setValue(track.trim_end)
        self.volume.setValue(track.volume)
        self.fade_in.setValue(track.fade_in)
        self.fade_out.setValue(track.fade_out)
        if self.project_manager.root:
            path = self.project_manager.root / track.file
            try:
                duration = ffprobe_duration(path)
                self.status.setText(f"{track.name} — {duration:.2f} s")
            except RuntimeError as error:
                self.status.setText(str(error))

    def apply_track_settings(self) -> None:
        track = self._selected_track()
        if track is None:
            return
        track.offset_seconds = self.offset.value()
        track.trim_start = self.trim_start.value()
        track.trim_end = self.trim_end.value()
        track.volume = self.volume.value()
        track.fade_in = self.fade_in.value()
        track.fade_out = self.fade_out.value()
        self.project_manager.dirty = True
        self.project_manager.autosave()
        self.status.setText("Impostazioni traccia applicate")

    def preview_track(self) -> None:
        track = self._selected_track()
        if track is None or self.project_manager.root is None:
            return
        source = self.project_manager.root / track.file
        if not source.exists():
            return
        try:
            duration = ffprobe_duration(source)
            duration = max(0.01, duration - track.trim_start - track.trim_end)
            preview = self.project_manager.root / "temp" / f"preview_{track.id}.m4a"
            trim_audio(source, preview, track.trim_start, duration)
            self.player.setSource(QUrl.fromLocalFile(str(preview)))
            self.audio_output.setVolume(max(0.0, min(1.0, track.volume)))
            self.player.play()
        except RuntimeError as error:
            QMessageBox.warning(self, "Anteprima audio", str(error))

    def stop_preview(self) -> None:
        self.player.stop()
