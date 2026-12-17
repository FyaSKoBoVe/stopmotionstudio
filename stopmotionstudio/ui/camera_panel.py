"""Camera controls panel for the Phase 1 interface."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QColorDialog,
    QSlider,
    QSpinBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt


class CameraPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(260)

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(8, 8, 8, 8)
        outer_layout.setSpacing(6)

        title = QLabel("FOTOCAMERA")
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

        source_box = QGroupBox("Sorgente")
        source_layout = QFormLayout(source_box)
        self.source = QComboBox()
        self.source.addItem("Nessuna sorgente", None)
        source_layout.addRow("Dispositivo", self.source)

        source_buttons = QVBoxLayout()
        self.refresh_button = QPushButton("Rileva dispositivi")
        self.connect_button = QPushButton("Connetti")
        self.disconnect_button = QPushButton("Disconnetti")
        self.disconnect_button.setEnabled(False)
        source_buttons.addWidget(self.refresh_button)
        source_buttons.addWidget(self.connect_button)
        source_buttons.addWidget(self.disconnect_button)
        source_layout.addRow(source_buttons)
        self.source_status = QLabel("Disconnesso")
        self.source_status.setStyleSheet("color: #ff8a65; font-weight: 600;")
        source_layout.addRow("Stato", self.source_status)
        layout.addWidget(source_box)

        controls_box = QGroupBox("Controlli webcam")
        controls_layout = QFormLayout(controls_box)

        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(-100, 100)
        controls_layout.addRow("Luminosità", self.brightness)

        self.contrast = QSlider(Qt.Horizontal)
        self.contrast.setRange(-100, 100)
        controls_layout.addRow("Contrasto", self.contrast)

        self.resolution = QComboBox()
        self.resolution.addItem("1280 × 720", (1280, 720))
        self.resolution.addItem("1920 × 1080", (1920, 1080))
        self.resolution.addItem("640 × 480", (640, 480))
        controls_layout.addRow("Risoluzione", self.resolution)

        self.mirror = QCheckBox("Specchia immagine")
        controls_layout.addRow("Orientamento", self.mirror)

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setSuffix(" s")
        controls_layout.addRow("Ritardo", self.delay)

        self.interval = QDoubleSpinBox()
        self.interval.setRange(0.1, 3600)
        self.interval.setDecimals(1)
        self.interval.setValue(1.0)
        self.interval.setSuffix(" s")
        controls_layout.addRow("Intervallo", self.interval)

        self.interval_mode = QCheckBox("Scatto programmato")
        controls_layout.addRow("Modalità", self.interval_mode)
        layout.addWidget(controls_box)

        dslr_box = QGroupBox("DSLR / Mirrorless")
        dslr_layout = QVBoxLayout(dslr_box)
        self.dslr_status = QLabel("Controllo gPhoto2 non verificato")
        self.dslr_status.setWordWrap(True)
        dslr_layout.addWidget(self.dslr_status)
        dslr_controls = QFormLayout()
        self.iso = QComboBox(); dslr_controls.addRow("ISO", self.iso)
        self.shutter = QComboBox(); dslr_controls.addRow("Tempo", self.shutter)
        self.aperture = QComboBox(); dslr_controls.addRow("Apertura", self.aperture)
        self.white_balance = QComboBox(); dslr_controls.addRow("Bilanc. bianco", self.white_balance)
        dslr_layout.addLayout(dslr_controls)
        layout.addWidget(dslr_box)

        motion_box = QGroupBox("Motion Path")
        motion_layout = QFormLayout(motion_box)
        self.motion_enabled = QCheckBox("Mostra tracciato")
        motion_layout.addRow("Modalità", self.motion_enabled)
        self.motion_track_selector = QComboBox()
        motion_layout.addRow("Tracciato", self.motion_track_selector)
        self.motion_visibility_list = QListWidget()
        self.motion_visibility_list.setMaximumHeight(100)
        motion_layout.addRow("Curve visibili", self.motion_visibility_list)
        visibility_buttons = QHBoxLayout()
        self.motion_show_all_button = QPushButton("Tutte")
        self.motion_hide_all_button = QPushButton("Nessuna")
        visibility_buttons.addWidget(self.motion_show_all_button)
        visibility_buttons.addWidget(self.motion_hide_all_button)
        motion_layout.addRow(visibility_buttons)
        self.motion_add_track_button = QPushButton("Nuovo tracciato")
        self.motion_delete_track_button = QPushButton("Elimina tracciato")
        motion_layout.addRow(self.motion_add_track_button)
        motion_layout.addRow(self.motion_delete_track_button)
        self.motion_curve_enabled = QCheckBox("Curve Bézier")
        self.motion_curve_enabled.setChecked(True)
        motion_layout.addRow("Forma", self.motion_curve_enabled)
        self.motion_hint = QLabel(
            "Clicca per disegnare; tasto destro per terminare. "
            "Clicca un tracciato esistente per modificarlo."
        )
        self.motion_hint.setWordWrap(True)
        motion_layout.addRow(self.motion_hint)
        layout.addWidget(motion_box)

        onion_box = QGroupBox("Onion Skin")
        onion_box.setObjectName("onionSkinPanel")
        onion_layout = QFormLayout(onion_box)
        self._onion_form = onion_layout
        self.onion_enabled = QCheckBox("Attivo")
        self.onion_enabled.setChecked(True)
        onion_layout.addRow("Modalità", self.onion_enabled)
        self.onion_compare = QCheckBox("Confronto affiancato")
        onion_layout.addRow("Confronto", self.onion_compare)
        self.onion_difference = QCheckBox("Differenza immagini")
        onion_layout.addRow("Differenza", self.onion_difference)
        self.onion_blend = QCheckBox("Fusione comparativa")
        self.onion_blend.setChecked(True)
        self.onion_blend.setToolTip("Sovrappone il fotogramma precedente e quello corrente con peso regolabile.")
        onion_layout.addRow("Fusione", self.onion_blend)
        self.blend_current_weight = QSlider(Qt.Horizontal)
        self.blend_current_weight.setRange(0, 100)
        self.blend_current_weight.setValue(50)
        onion_layout.addRow("Peso fotogramma corrente", self.blend_current_weight)
        self.onion_alignment_grid = QCheckBox("Griglia dei terzi")
        self.onion_alignment_grid.setToolTip("Mostra le linee dei terzi sopra l'anteprima.")
        onion_layout.addRow("Composizione", self.onion_alignment_grid)
        self.onion_motion_vectors = QCheckBox("Vettori di movimento")
        self.onion_motion_vectors.setToolTip("Mostra la direzione dello spostamento tra il fotogramma precedente e quello corrente.")
        onion_layout.addRow("Movimento", self.onion_motion_vectors)
        self.onion_auto_align = QCheckBox("Allineamento automatico")
        self.onion_auto_align.setToolTip("Allinea visivamente i fotogrammi vicini al corrente senza modificare i file.")
        onion_layout.addRow("Stabilizzazione", self.onion_auto_align)
        self.previous_count = QSpinBox()
        self.previous_count.setRange(0, 3)
        self.previous_count.setValue(2)
        onion_layout.addRow("Precedenti", self.previous_count)
        self.next_count = QSpinBox()
        self.next_count.setRange(0, 10)
        self.next_count.setValue(1)
        onion_layout.addRow("Successivi", self.next_count)
        self.previous_opacity = QSlider(Qt.Horizontal)
        self.previous_opacity.setRange(10, 100)
        self.previous_opacity.setValue(75)
        onion_layout.addRow("Opacità precedenti", self.previous_opacity)
        self.next_opacity = QSlider(Qt.Horizontal)
        self.next_opacity.setRange(10, 100)
        self.next_opacity.setValue(65)
        onion_layout.addRow("Opacità successivi", self.next_opacity)
        self.difference_sensitivity = QSlider(Qt.Horizontal)
        self.difference_sensitivity.setRange(1, 100)
        self.difference_sensitivity.setValue(60)
        onion_layout.addRow("Sensibilità differenza", self.difference_sensitivity)
        self.previous_color_button = QPushButton("Rosso precedente")
        self.second_previous_color_button = QPushButton("Arancione precedente")
        self.next_color_button = QPushButton("Verde successivo")
        onion_layout.addRow("Colore 1", self.previous_color_button)
        onion_layout.addRow("Colore 2", self.second_previous_color_button)
        onion_layout.addRow("Colore successivo", self.next_color_button)
        for control in (
            self.onion_enabled,
            self.onion_compare,
            self.onion_difference,
            self.onion_blend,
        ):
            control.toggled.connect(self.update_onion_control_states)
        self.previous_count.valueChanged.connect(self.update_onion_control_states)
        self.next_count.valueChanged.connect(self.update_onion_control_states)
        self.update_onion_control_states()
        layout.addWidget(onion_box)

        self.capture_button = QPushButton("●  SCATTA")
        self.capture_button.setObjectName("acquireButton")
        self.capture_button.setEnabled(False)
        layout.addWidget(self.capture_button)

        self.undo_button = QPushButton("Annulla ultimo scatto")
        self.undo_button.setEnabled(False)
        layout.addWidget(self.undo_button)

        self.frame_counter = QLabel("Fotogrammi acquisiti: 0")
        layout.addWidget(self.frame_counter)

        layout.addStretch()

        scroll.setWidget(inner)
        outer_layout.addWidget(scroll)

    def update_onion_control_states(self, *_args) -> None:
        enabled = self.onion_enabled.isChecked()
        comparison = self.onion_compare.isChecked()
        difference = self.onion_difference.isChecked()
        blend = self.onion_blend.isChecked()
        standard_overlay = not (comparison or difference or blend)
        previous_count = self.previous_count.value()
        next_count = self.next_count.value()

        self._set_onion_control_enabled(self.onion_compare, enabled)
        self._set_onion_control_enabled(self.onion_difference, enabled)
        self._set_onion_control_enabled(self.onion_blend, enabled)
        self._set_onion_control_enabled(self.previous_count, enabled)
        self._set_onion_control_enabled(
            self.next_count,
            enabled and standard_overlay,
        )
        self._set_onion_control_enabled(
            self.blend_current_weight,
            enabled and blend,
        )
        self._set_onion_control_enabled(
            self.difference_sensitivity,
            enabled and difference,
        )
        self._set_onion_control_enabled(self.onion_alignment_grid, enabled)
        self._set_onion_control_enabled(
            self.onion_motion_vectors,
            enabled and previous_count > 0,
        )
        self._set_onion_control_enabled(
            self.onion_auto_align,
            enabled
            and (
                previous_count > 0
                or (standard_overlay and next_count > 0)
            ),
        )

        previous_overlay_enabled = enabled and standard_overlay and previous_count > 0
        self._set_onion_control_enabled(
            self.previous_opacity,
            previous_overlay_enabled,
        )
        self._set_onion_control_enabled(
            self.previous_color_button,
            previous_overlay_enabled,
        )
        self._set_onion_control_enabled(
            self.second_previous_color_button,
            previous_overlay_enabled and previous_count > 1
        )
        next_overlay_enabled = enabled and standard_overlay and next_count > 0
        self._set_onion_control_enabled(self.next_opacity, next_overlay_enabled)
        self._set_onion_control_enabled(self.next_color_button, next_overlay_enabled)

    def _set_onion_control_enabled(self, control: QWidget, enabled: bool) -> None:
        control.setEnabled(enabled)
        label = self._onion_form.labelForField(control)
        if label is not None:
            label.setEnabled(enabled)

    def set_resolutions(self, resolutions: tuple[tuple[int, int], ...]) -> None:
        available = resolutions or ((1280, 720), (1920, 1080), (640, 480))
        ordered = sorted(available, key=lambda size: size[0] * size[1])
        self.resolution.clear()
        for width, height in ordered:
            self.resolution.addItem(f"{width} × {height}", (width, height))
        self.resolution.setCurrentIndex(len(ordered) - 1 if resolutions else 0)
