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
        self._name_label = QLabel("Animazione senza titolo")
        self._frame_label = QLabel("0")
        self._duration_label = QLabel("0.00 s")
        info_layout.addRow("Nome", self._name_label)
        info_layout.addRow("Fotogrammi", self._frame_label)
        info_layout.addRow("Durata", self._duration_label)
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

    def update_project(self, name: str, frame_count: int, duration: float, fps: int) -> None:
        self._name_label.setText(name)
        self._frame_label.setText(str(frame_count))
        self._duration_label.setText(f"{duration:.2f} s")
        self.fps.blockSignals(True)
        self.fps.setCurrentText(str(fps))
        self.fps.blockSignals(False)
