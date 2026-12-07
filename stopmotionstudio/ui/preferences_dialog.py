"""Application preferences and keyboard shortcut dialog."""

from copy import deepcopy

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)


SHORTCUT_LABELS = {
    "capture": "Scatta",
    "save": "Salva",
    "undo": "Annulla",
    "redo": "Ripristina",
    "previous_frame": "Fotogramma precedente",
    "next_frame": "Fotogramma successivo",
    "delete_frame": "Elimina",
    "play_preview": "Riproduci anteprima",
}


class PreferencesDialog(QDialog):
    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.preferences = preferences
        self.original = deepcopy(preferences.data)
        self.setWindowTitle("Preferenze")
        self.resize(560, 520)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Aspetto"))
        appearance = QFormLayout()
        self.theme = QComboBox()
        self.theme.addItems(["dark", "light"])
        self.theme.setCurrentText(preferences.data["theme"])
        appearance.addRow("Tema", self.theme)
        layout.addLayout(appearance)

        layout.addWidget(QLabel("Impostazioni predefinite progetto"))
        defaults = QFormLayout()
        self.fps = QSpinBox(); self.fps.setRange(1, 60); self.fps.setValue(preferences.data["defaults"]["fps"])
        self.width = QSpinBox(); self.width.setRange(1, 7680); self.width.setValue(preferences.data["defaults"]["width"])
        self.height = QSpinBox(); self.height.setRange(1, 4320); self.height.setValue(preferences.data["defaults"]["height"])
        defaults.addRow("FPS", self.fps)
        defaults.addRow("Larghezza", self.width)
        defaults.addRow("Altezza", self.height)
        layout.addLayout(defaults)

        layout.addWidget(QLabel("Scorciatoie"))
        shortcuts = QFormLayout()
        self.shortcut_fields = {}
        for key, label in SHORTCUT_LABELS.items():
            field = QLineEdit(preferences.data["shortcuts"][key])
            self.shortcut_fields[key] = field
            shortcuts.addRow(label, field)
        layout.addLayout(shortcuts)

        buttons = QHBoxLayout()
        reset_button = QPushButton("Ripristina predefiniti")
        reset_button.clicked.connect(self.reset_defaults)
        save_button = QPushButton("Salva")
        save_button.clicked.connect(self.accept_preferences)
        cancel_button = QPushButton("Annulla")
        cancel_button.clicked.connect(self.reject)
        for button in (reset_button, save_button, cancel_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)

    def reset_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "Ripristina preferenze",
            "Ripristinare tutte le preferenze ai valori predefiniti?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return
        defaults = self.preferences.reset()
        self.theme.setCurrentText(defaults["theme"])
        self.fps.setValue(defaults["defaults"]["fps"])
        self.width.setValue(defaults["defaults"]["width"])
        self.height.setValue(defaults["defaults"]["height"])
        for key, field in self.shortcut_fields.items():
            field.setText(defaults["shortcuts"][key])

    def accept_preferences(self) -> None:
        self.preferences.data["theme"] = self.theme.currentText()
        self.preferences.data["defaults"] = {
            "fps": self.fps.value(),
            "width": self.width.value(),
            "height": self.height.value(),
        }
        for key, field in self.shortcut_fields.items():
            text = field.text().strip()
            if text:
                self.preferences.data["shortcuts"][key] = text
        self.preferences.save()
        self.accept()
