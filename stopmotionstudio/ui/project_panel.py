"""Project settings panel for the Phase 1 interface."""

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)


class ProjectPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(10)

        title = QLabel("PROGETTO")
        title.setObjectName("panelTitle")
        layout.addWidget(title)

        info_box = QGroupBox("Informazioni")
        info_layout = QFormLayout(info_box)
        info_layout.addRow("Nome", QLabel("Animazione senza titolo"))
        info_layout.addRow("Fotogrammi", QLabel("0"))
        info_layout.addRow("Durata", QLabel("0.00 s"))
        layout.addWidget(info_box)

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
        layout.addWidget(settings_box)

        layout.addStretch()
