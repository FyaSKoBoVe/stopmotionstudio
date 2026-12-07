"""Camera controls panel for the Phase 1 interface."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import Qt


class CameraPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        title = QLabel("FOTOCAMERA")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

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
        layout.addWidget(dslr_box)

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
