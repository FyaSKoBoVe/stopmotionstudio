"""Camera controls panel for the Phase 1 interface."""

from PySide6.QtWidgets import (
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
        self.source.addItems(["Nessuna sorgente", "Webcam demo"])
        source_layout.addRow("Dispositivo", self.source)
        layout.addWidget(source_box)

        controls_box = QGroupBox("Controlli")
        controls_layout = QFormLayout(controls_box)

        self.brightness = QSlider(Qt.Horizontal)
        self.brightness.setRange(-100, 100)
        controls_layout.addRow("Luminosità", self.brightness)

        self.contrast = QSlider(Qt.Horizontal)
        self.contrast.setRange(-100, 100)
        controls_layout.addRow("Contrasto", self.contrast)

        self.resolution = QComboBox()
        self.resolution.addItems(["1920 × 1080", "1280 × 720", "640 × 480"])
        controls_layout.addRow("Risoluzione", self.resolution)

        self.delay = QDoubleSpinBox()
        self.delay.setRange(0, 30)
        self.delay.setSuffix(" s")
        controls_layout.addRow("Ritardo", self.delay)
        layout.addWidget(controls_box)

        capture = QPushButton("●  SCATTA")
        capture.setObjectName("acquireButton")
        capture.setEnabled(False)
        layout.addWidget(capture)

        layout.addStretch()
