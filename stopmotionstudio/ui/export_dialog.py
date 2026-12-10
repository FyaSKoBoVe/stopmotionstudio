"""Video and GIF export dialog."""

from pathlib import Path
import os
import subprocess

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..core.export import (
    ExportSettings,
    available_codecs,
    build_export_command,
    prepare_export_frames,
    prepare_scene_transitions,
    resolution_for,
)
from ..core.export_worker import ExportWorker


class ExportDialog(QDialog):
    def __init__(self, project_manager, parent=None, preferences=None):
        super().__init__(parent)
        self.project_manager = project_manager
        self.preferences = preferences
        self.worker: ExportWorker | None = None
        self.setWindowTitle("Esporta animazione")
        self.resize(620, 440)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.format = QComboBox()
        self.format.addItems(["MP4", "MOV", "AVI", "GIF"])
        form.addRow("Formato", self.format)
        self.format_notice = QLabel()
        self.format_notice.setWordWrap(True)
        form.addRow(self.format_notice)

        self.codec = QComboBox()
        codecs = available_codecs()
        self.codec.addItems(list(codecs.keys()) or ["H.264"])
        form.addRow("Codec", self.codec)

        self.resolution = QComboBox()
        self.resolution.addItems(["720p", "1080p", "2K", "4K", "Personalizzata"])
        form.addRow("Risoluzione", self.resolution)

        self.custom_width = QSpinBox(); self.custom_width.setRange(2, 7680); self.custom_width.setValue(1920)
        self.custom_height = QSpinBox(); self.custom_height.setRange(2, 4320); self.custom_height.setValue(1080)
        form.addRow("Larghezza", self.custom_width)
        form.addRow("Altezza", self.custom_height)

        self.fps = QComboBox()
        self.fps.addItems(["6", "8", "10", "12", "15", "18", "24", "25", "30"])
        self.fps.setCurrentText(str(project_manager.data.fps))
        form.addRow("FPS", self.fps)
        scene_transitions = [
            scene for scene in project_manager.data.scenes
            if scene.transition_type != "none"
        ]
        self.scene_notice = QLabel(
            f"Transizioni di scena attive: {len(scene_transitions)}"
            if scene_transitions
            else "Nessuna transizione di scena configurata."
        )
        self.scene_notice.setWordWrap(True)
        form.addRow("Scene", self.scene_notice)

        self.quality = QSpinBox(); self.quality.setRange(1, 51); self.quality.setValue(18)
        self.bitrate = QSpinBox(); self.bitrate.setRange(0, 100000); self.bitrate.setSuffix(" kbps")
        form.addRow("Qualità CRF", self.quality)
        form.addRow("Bitrate", self.bitrate)

        self.aspect_ratio = QComboBox()
        self.aspect_ratio.addItems(["Nativo", "16:9", "4:3", "1:1"])
        form.addRow("Rapporto d'aspetto", self.aspect_ratio)

        self.destination = QLineEditWithBrowse(self)
        default_name = f"{project_manager.data.name}.mp4"
        remembered = self.preferences.data.get("last_directory", "") if self.preferences else ""
        if remembered and Path(remembered).is_dir():
            default_folder = Path(remembered)
        else:
            default_folder = project_manager.root / "exports" if project_manager.root else Path.home()
        self.destination.setPath(str(default_folder / default_name))
        form.addRow("Destinazione", self.destination)
        self.format.currentTextChanged.connect(self._format_changed)
        self._format_changed(self.format.currentText())

        layout.addLayout(form)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.status = QLabel("Pronto")
        layout.addWidget(self.progress)
        layout.addWidget(self.status)

        buttons = QHBoxLayout()
        self.start_button = QPushButton("Avvia esportazione")
        self.start_button.clicked.connect(self.start_export)
        self.cancel_button = QPushButton("Annulla")
        self.cancel_button.clicked.connect(self.cancel_export)
        self.cancel_button.setEnabled(False)
        self.open_button = QPushButton("Apri cartella")
        self.open_button.clicked.connect(self.open_destination_folder)
        close_button = QPushButton("Chiudi")
        close_button.clicked.connect(self.close)
        for button in (self.start_button, self.cancel_button, self.open_button, close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)

    def start_export(self) -> None:
        if self.project_manager.root is None:
            QMessageBox.warning(self, "Nessun progetto", "Apri o crea un progetto prima dell'esportazione.")
            return
        if not self.project_manager.data.frames:
            QMessageBox.warning(self, "Nessun fotogramma", "La sequenza non contiene fotogrammi.")
            return

        destination = Path(self.destination.path()).expanduser()
        if not destination.name:
            QMessageBox.warning(self, "Destinazione mancante", "Scegli un nome file per l'esportazione.")
            return
        destination.parent.mkdir(parents=True, exist_ok=True)
        if self.preferences is not None:
            self.preferences.data["last_directory"] = str(destination.parent.resolve())
            self.preferences.save()
        destination = destination.with_suffix(f".{self.format.currentText().lower()}")

        settings = ExportSettings(
            format=self.format.currentText(),
            codec=self.codec.currentText(),
            resolution=self.resolution.currentText(),
            custom_width=self.custom_width.value(),
            custom_height=self.custom_height.value(),
            fps=int(self.fps.currentText()),
            quality=self.quality.value(),
            bitrate_kbps=self.bitrate.value(),
            aspect_ratio=self.aspect_ratio.currentText(),
            include_audio=True,
        )
        width, height = resolution_for(settings)

        temp_dir = self.project_manager.root / "temp" / "export_frames"
        try:
            prepared = prepare_export_frames(
                self.project_manager.root,
                self.project_manager.data.frames,
                temp_dir,
                width,
                height,
            )
            durations = [frame.duration / settings.fps for frame in self.project_manager.data.frames]
            prepared, durations = prepare_scene_transitions(
                prepared,
                self.project_manager.data.frames,
                self.project_manager.data.scenes,
                self.project_manager.root / "temp" / "transition_frames",
                settings.fps,
            )
            command = build_export_command(
                prepared,
                durations,
                destination,
                settings,
                project_root=self.project_manager.root,
                audio_tracks=self.project_manager.data.audio_tracks,
            )
        except (OSError, ValueError, RuntimeError) as error:
            QMessageBox.critical(self, "Errore esportazione", str(error))
            return

        self.progress.setValue(0)
        self.status.setText("Esportazione in corso…")
        self.start_button.setEnabled(False)
        self.cancel_button.setEnabled(True)

        total_seconds = sum(durations)
        self.worker = ExportWorker(command, destination, self, total_seconds)
        self.worker.progress_changed.connect(self.progress.setValue)
        self.worker.status_changed.connect(self.status.setText)
        self.worker.finished_successfully.connect(self.export_finished)
        self.worker.failed.connect(self.export_failed)
        self.worker.start()

    def _format_changed(self, format_name: str) -> None:
        extension = f".{format_name.lower()}"
        destination = Path(self.destination.path()).expanduser()
        if destination.name:
            self.destination.setPath(str(destination.with_suffix(extension)))
        if format_name == "GIF":
            self.format_notice.setText(
                "GIF non supporta l'audio: le tracce audio del progetto saranno escluse."
            )
        else:
            self.format_notice.clear()

    def export_finished(self, output: str) -> None:
        self.progress.setValue(100)
        self.status.setText(f"Esportazione completata: {output}")
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)

    def export_failed(self, message: str) -> None:
        self.status.setText("Esportazione annullata o fallita")
        self.start_button.setEnabled(True)
        self.cancel_button.setEnabled(False)
        QMessageBox.critical(self, "Errore esportazione", message)

    def cancel_export(self) -> None:
        if self.worker is not None:
            self.worker.cancel()
            self.status.setText("Annullamento in corso…")

    def open_destination_folder(self) -> None:
        folder = Path(self.destination.path()).expanduser().parent
        folder.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(folder)
        elif hasattr(os, "uname") and os.uname().sysname == "Darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])


from PySide6.QtWidgets import QLineEdit


class QLineEditWithBrowse(QLineEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        button = QPushButton("Sfoglia…", self)
        button.setFixedWidth(80)
        button.clicked.connect(self.browse)
        button.move(max(0, self.width() - 80), 0)
        self.textChanged.connect(self._resize_button)

    def _resize_button(self) -> None:
        pass

    def browse(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Destinazione esportazione", self.text(), "Tutti i file (*)")
        if path:
            self.setText(path)
            dialog = self.parent()
            while dialog is not None and not hasattr(dialog, "preferences"):
                dialog = dialog.parent()
            if dialog is not None:
                preferences = getattr(dialog, "preferences", None)
                if preferences is not None:
                    preferences.data["last_directory"] = str(Path(path).expanduser().parent.resolve())
                    preferences.save()

    def setPath(self, path: str) -> None:
        self.setText(path)

    def path(self) -> str:
        return self.text()
