"""Project settings panel for the Phase 1 interface."""

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QDoubleSpinBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .item_delegates import InsetSelectionDelegate


class ProjectPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(230)
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(8, 8, 8, 8)
        outer_layout.setSpacing(6)

        title = QLabel("PROGETTO")
        title.setObjectName("panelTitle")
        outer_layout.addWidget(title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll.setFrameShape(QScrollArea.NoFrame)

        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(10)

        info_box = QGroupBox("Informazioni")
        info_layout = QFormLayout(info_box)
        self._name_label = QLabel("Animazione senza titolo")
        self._frame_label = QLabel("0")
        self._duration_label = QLabel("0.00 s")
        info_layout.addRow("Nome", self._name_label)
        info_layout.addRow("Fotogrammi", self._frame_label)
        info_layout.addRow("Durata", self._duration_label)
        layout.addWidget(info_box)

        scenes_box = QGroupBox("Scene")
        scenes_layout = QVBoxLayout(scenes_box)
        self.scene_list = QListWidget()
        self.scene_list.setItemDelegate(InsetSelectionDelegate(self.scene_list))
        self.scene_list.setMaximumHeight(150)
        self.scene_list.setDragEnabled(True)
        self.scene_list.setAcceptDrops(True)
        self.scene_list.setDragDropMode(QListWidget.InternalMove)
        self.scene_list.setDefaultDropAction(Qt.MoveAction)
        self.scene_list.setDropIndicatorShown(True)
        self.scene_list.setToolTip(
            "Seleziona una scena per evidenziare i fotogrammi; trascina le scene per riordinarle."
        )
        self.scene_list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.scene_validation_label = QLabel()
        self.scene_validation_label.setWordWrap(True)
        scenes_layout.addWidget(self.scene_validation_label)
        scenes_layout.addWidget(self.scene_list)
        self.create_scene_button = QPushButton("Crea scena dopo la selezionata…")
        scenes_layout.addWidget(self.create_scene_button)
        scene_file_actions = QHBoxLayout()
        self.import_scene_button = QPushButton("Importa scena…")
        self.export_scene_button = QPushButton("Salva scena…")
        scene_file_actions.addWidget(self.import_scene_button)
        scene_file_actions.addWidget(self.export_scene_button)
        scenes_layout.addLayout(scene_file_actions)
        self.play_scene_button = QPushButton("Riproduci scena selezionata")
        scenes_layout.addWidget(self.play_scene_button)
        self.deselect_scene_button = QPushButton("Deseleziona scena")
        scenes_layout.addWidget(self.deselect_scene_button)
        layout.addWidget(scenes_box)

        frame_box = QGroupBox("Fotogramma selezionato")
        frame_layout = QFormLayout(frame_box)
        self._selected_number = QLabel("—")
        self._selected_id = QLabel("—")
        self.frame_duration = QDoubleSpinBox()
        self.frame_duration.setRange(0.01, 3600)
        self.frame_duration.setDecimals(2)
        self.frame_duration.setValue(1.0)
        self.frame_duration.setSuffix(" unità")
        frame_layout.addRow("Numero", self._selected_number)
        frame_layout.addRow("ID", self._selected_id)
        frame_layout.addRow("Durata", self.frame_duration)
        layout.addWidget(frame_box)

        settings_box = QGroupBox("Impostazioni")
        settings_layout = QFormLayout(settings_box)

        self.fps = QComboBox()
        self.fps.addItems(["6", "8", "10", "12", "15", "18", "24", "25", "30"])
        self.fps.setCurrentText("12")
        settings_layout.addRow("FPS", self.fps)

        self.width = QSpinBox()
        self.width.setRange(1, 7680)
        self.width.setValue(1920)
        settings_layout.addRow("Larghezza", self.width)

        self.height = QSpinBox()
        self.height.setRange(1, 4320)
        self.height.setValue(1080)
        settings_layout.addRow("Altezza", self.height)

        self.loop = QCheckBox("Riproduci in loop")
        settings_layout.addRow("Anteprima", self.loop)

        self.speed = QComboBox()
        self.speed.addItem("0.25×", 0.25)
        self.speed.addItem("0.5×", 0.5)
        self.speed.addItem("1×", 1.0)
        self.speed.addItem("1.5×", 1.5)
        self.speed.addItem("2×", 2.0)
        self.speed.setCurrentIndex(2)
        settings_layout.addRow("Velocità", self.speed)
        layout.addWidget(settings_box)

        layout.addStretch()
        scroll.setWidget(inner)
        outer_layout.addWidget(scroll)

    def update_selected_frame(self, index: int, frame) -> None:
        if frame is None:
            self._selected_number.setText("—")
            self._selected_id.setText("—")
            self.frame_duration.blockSignals(True)
            self.frame_duration.setValue(1.0)
            self.frame_duration.blockSignals(False)
            return
        self._selected_number.setText(str(index + 1))
        self._selected_id.setText(frame.id)
        self.frame_duration.blockSignals(True)
        self.frame_duration.setValue(frame.duration)
        self.frame_duration.blockSignals(False)

    def update_project(self, name: str, frame_count: int, duration: float, fps: int) -> None:
        self._name_label.setText(name)
        self._frame_label.setText(str(frame_count))
        self._duration_label.setText(f"{duration:.2f} s")
        self.fps.blockSignals(True)
        self.fps.setCurrentText(str(fps))
        self.fps.blockSignals(False)

    def update_scenes(self, scenes: list, frames: list, fps: int) -> None:
        selected_scene_id = self.scene_list.currentItem().data(Qt.UserRole) if self.scene_list.currentItem() else None
        scene_frame_stats: dict[str, tuple[int, float]] = {}
        scene_frame_indices: dict[str, list[int]] = {}
        scene_ids = {scene.id for scene in scenes}
        scene_by_id = {scene.id: scene for scene in scenes}
        unassigned_count = 0
        missing_scene_count = 0
        for index, frame in enumerate(frames):
            if frame.scene_id is None:
                unassigned_count += 1
                continue
            if frame.scene_id not in scene_ids:
                missing_scene_count += 1
            count, duration = scene_frame_stats.get(frame.scene_id, (0, 0.0))
            scene_frame_stats[frame.scene_id] = (
                count + 1,
                duration + max(0.01, float(frame.duration)) / max(1, fps),
            )
            scene_frame_indices.setdefault(frame.scene_id, []).append(index)

        validation_messages = []
        if unassigned_count:
            validation_messages.append(f"Fotogrammi senza scena: {unassigned_count}.")
        if missing_scene_count:
            validation_messages.append(f"Fotogrammi assegnati a scene inesistenti: {missing_scene_count}.")
        self.scene_validation_label.setText(
            " ".join(validation_messages) if validation_messages else "Nessuna anomalia rilevata."
        )
        self.scene_validation_label.setStyleSheet(
            "color: #ffb454;" if validation_messages else "color: #8fbf9f;"
        )

        self.scene_list.blockSignals(True)
        self.scene_list.clear()
        selected_row = -1
        for scene in scenes:
            count, duration = scene_frame_stats.get(scene.id, (0, 0.0))
            indices = scene_frame_indices.get(scene.id, [])
            warnings = []
            if not indices:
                warnings.append("Scena senza fotogrammi")
            elif indices != list(range(indices[0], indices[-1] + 1)):
                warnings.append("Intervallo non contiguo")
            next_index = indices[-1] + 1 if indices else len(frames)
            next_scene = None
            if next_index < len(frames):
                next_scene = scene_by_id.get(frames[next_index].scene_id)
                if next_scene is not None and next_scene.id == scene.id:
                    next_scene = None
            if (
                scene.transition_type != "none"
                and next_scene is None
            ):
                warnings.append("Transizione senza scena successiva")
            connection = ""
            if next_scene is not None:
                transition_names = {
                    "crossfade": "Dissolvenza incrociata",
                    "fade_black": "Dissolvenza al nero",
                    "wipe": "Tendina da sinistra",
                }
                if scene.transition_type == "none":
                    connection = f"\n→ {next_scene.name} · Taglio diretto"
                else:
                    transition_name = transition_names.get(
                        scene.transition_type,
                        scene.transition_type,
                    )
                    connection = f"\n→ {next_scene.name} · Transizione: {transition_name}"
            item = QListWidgetItem(
                f"{scene.name}  ·  {count} fotogrammi  ·  {duration:.2f} s"
                f"{connection}"
                + ("  [!]" if warnings else "")
            )
            item.setSizeHint(QSize(0, 52 if connection else 28))
            item.setData(Qt.UserRole, scene.id)
            item.setToolTip(
                "\n".join(["Tasto destro per modificare la scena.", *warnings])
            )
            color = QColor(scene.color)
            if color.isValid():
                item.setBackground(color)
                item.setForeground(QColor("#111820") if color.lightness() > 150 else QColor("#ffffff"))
            self.scene_list.addItem(item)
            if scene.id == selected_scene_id:
                selected_row = self.scene_list.count() - 1
        if selected_row >= 0:
            self.scene_list.setCurrentRow(selected_row)
        self.scene_list.blockSignals(False)
