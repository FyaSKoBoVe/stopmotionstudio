"""Dialog for choosing a transition at the end of a scene."""

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
)


TRANSITION_OPTIONS = (
    ("Nessuna", "none"),
    ("Dissolvenza incrociata", "crossfade"),
    ("Dissolvenza al nero", "fade_black"),
    ("Tendina da sinistra", "wipe"),
)


class SceneTransitionDialog(QDialog):
    def __init__(self, scene, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Transizione dopo {scene.name}")
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Scegli la transizione verso la scena successiva a «{scene.name}»."))
        layout.addWidget(QLabel("La transizione viene aggiunta durante l'esportazione video."))

        form = QFormLayout()
        self.transition = QComboBox()
        for label, transition_id in TRANSITION_OPTIONS:
            self.transition.addItem(label, transition_id)
        current_index = self.transition.findData(scene.transition_type)
        self.transition.setCurrentIndex(max(0, current_index))
        form.addRow("Effetto", self.transition)

        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.05, 5.0)
        self.duration.setDecimals(2)
        self.duration.setSingleStep(0.1)
        self.duration.setSuffix(" s")
        self.duration.setValue(max(0.05, min(5.0, scene.transition_duration)))
        form.addRow("Durata", self.duration)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def values(self) -> tuple[str, float]:
        return str(self.transition.currentData()), self.duration.value()
