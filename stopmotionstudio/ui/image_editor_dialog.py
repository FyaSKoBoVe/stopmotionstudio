"""Non-destructive image editing dialog."""

from copy import deepcopy

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from ..core.image_editor import ImageEditSettings, apply_image_edits, crop_image


class ImageEditorDialog(QDialog):
    def __init__(self, project_manager, selected_indices=None, parent=None):
        super().__init__(parent)
        self.project_manager = project_manager
        self.selected_indices = selected_indices or []
        self.copied_settings: dict | None = None
        self.setWindowTitle("Editing immagini")
        self.resize(820, 620)

        layout = QVBoxLayout(self)
        controls_layout = QHBoxLayout()
        controls = QFormLayout()

        self.brightness = self._slider(0.5, 2.0, 1.0)
        self.contrast = self._slider(0.5, 2.0, 1.0)
        self.saturation = self._slider(0.0, 2.0, 1.0)
        self.exposure = self._slider(0.5, 2.0, 1.0)
        self.sharpness = self._slider(0.0, 3.0, 1.0)
        self.temperature = self._slider(-1.0, 1.0, 0.0)
        self.red_balance = self._slider(-0.5, 0.5, 0.0)
        self.green_balance = self._slider(-0.5, 0.5, 0.0)
        self.blue_balance = self._slider(-0.5, 0.5, 0.0)

        for label, widget in (
            ("Luminosità", self.brightness),
            ("Contrasto", self.contrast),
            ("Saturazione", self.saturation),
            ("Esposizione", self.exposure),
            ("Nitidezza", self.sharpness),
            ("Temperatura", self.temperature),
            ("Rosso", self.red_balance),
            ("Verde", self.green_balance),
            ("Blu", self.blue_balance),
        ):
            controls.addRow(label, widget)

        transform = QFormLayout()
        self.rotation = self._slider(-180.0, 180.0, 0.0)
        transform.addRow("Rotazione", self.rotation)

        self.crop_left = QSpinBox(); self.crop_left.setRange(0, 100000)
        self.crop_top = QSpinBox(); self.crop_top.setRange(0, 100000)
        self.crop_right = QSpinBox(); self.crop_right.setRange(0, 100000)
        self.crop_bottom = QSpinBox(); self.crop_bottom.setRange(0, 100000)
        transform.addRow("Ritaglio sinistra", self.crop_left)
        transform.addRow("Ritaglio alto", self.crop_top)
        transform.addRow("Ritaglio destra", self.crop_right)
        transform.addRow("Ritaglio basso", self.crop_bottom)

        self.resize_width = QSpinBox(); self.resize_width.setRange(0, 7680)
        self.resize_height = QSpinBox(); self.resize_height.setRange(0, 4320)
        transform.addRow("Larghezza", self.resize_width)
        transform.addRow("Altezza", self.resize_height)

        controls_layout.addLayout(controls)
        controls_layout.addLayout(transform)
        layout.addLayout(controls_layout)

        preview_layout = QHBoxLayout()
        self.before_preview = QLabel("Prima")
        self.after_preview = QLabel("Dopo")
        for preview in (self.before_preview, self.after_preview):
            preview.setMinimumSize(330, 230)
            preview.setAlignment(Qt.AlignCenter)
            preview.setStyleSheet("background: #0b0d10; border: 1px solid #343b45;")
        preview_layout.addWidget(self.before_preview)
        preview_layout.addWidget(self.after_preview)
        layout.addLayout(preview_layout)

        scope_layout = QHBoxLayout()
        scope_layout.addWidget(QLabel("Ambito:"))
        self.scope = QComboBox()
        self.scope.addItems(["Fotogramma corrente", "Fotogrammi selezionati", "Intera sequenza"])
        scope_layout.addWidget(self.scope)
        layout.addLayout(scope_layout)

        buttons = QHBoxLayout()
        preview_button = QPushButton("Anteprima")
        preview_button.clicked.connect(self.preview)
        copy_button = QPushButton("Copia impostazioni")
        copy_button.clicked.connect(self.copy_settings)
        paste_button = QPushButton("Incolla impostazioni")
        paste_button.clicked.connect(self.paste_settings)
        apply_button = QPushButton("Applica")
        apply_button.clicked.connect(self.apply)
        undo_button = QPushButton("Annulla modifiche")
        undo_button.clicked.connect(self.undo)
        close_button = QPushButton("Chiudi")
        close_button.clicked.connect(self.close)
        for button in (preview_button, copy_button, paste_button, apply_button, undo_button, close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        self._load_current_preview()

    def _slider(self, minimum: float, maximum: float, value: float) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(minimum, maximum)
        widget.setDecimals(2)
        widget.setSingleStep(0.05)
        widget.setValue(value)
        return widget

    def _current_indices(self) -> list[int]:
        frames = self.project_manager.data.frames
        if self.scope.currentText() == "Fotogrammi selezionati":
            indices = [index for index in self.selected_indices if 0 <= index < len(frames)]
        elif self.scope.currentText() == "Intera sequenza":
            indices = list(range(len(frames)))
        else:
            current = self.selected_indices[0] if self.selected_indices else (0 if frames else -1)
            indices = [current] if 0 <= current < len(frames) else []
        return indices

    def settings(self) -> ImageEditSettings:
        return ImageEditSettings(
            brightness=self.brightness.value(),
            contrast=self.contrast.value(),
            saturation=self.saturation.value(),
            exposure=self.exposure.value(),
            sharpness=self.sharpness.value(),
            temperature=self.temperature.value(),
            red_balance=self.red_balance.value(),
            green_balance=self.green_balance.value(),
            blue_balance=self.blue_balance.value(),
            rotation=self.rotation.value(),
            resize_width=self.resize_width.value(),
            resize_height=self.resize_height.value(),
        )

    def _load_current_preview(self) -> None:
        indices = self._current_indices()
        if not indices or self.project_manager.root is None:
            return
        frame = self.project_manager.data.frames[indices[0]]
        source = self.project_manager.root / frame.original
        if source.exists():
            self.before_preview.setPixmap(QPixmap(str(source)).scaled(330, 230, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def preview(self) -> None:
        indices = self._current_indices()
        if not indices or self.project_manager.root is None:
            return
        frame = self.project_manager.data.frames[indices[0]]
        source = self.project_manager.root / frame.original
        if not source.exists():
            return

        preview_path = self.project_manager.root / "temp" / f"image_edit_preview_{frame.id}.jpg"
        has_crop = any((self.crop_left.value(), self.crop_top.value(), self.crop_right.value(), self.crop_bottom.value()))
        if has_crop:
            crop_image(
                source,
                preview_path,
                self.crop_left.value(),
                self.crop_top.value(),
                self.crop_right.value(),
                self.crop_bottom.value(),
            )
            apply_image_edits(preview_path, preview_path, self.settings())
        else:
            apply_image_edits(source, preview_path, self.settings())
        self.before_preview.setPixmap(QPixmap(str(source)).scaled(330, 230, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.after_preview.setPixmap(QPixmap(str(preview_path)).scaled(330, 230, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def copy_settings(self) -> None:
        self.copied_settings = deepcopy(self.settings().__dict__)

    def paste_settings(self) -> None:
        if self.copied_settings is None:
            return
        widgets = {
            "brightness": self.brightness,
            "contrast": self.contrast,
            "saturation": self.saturation,
            "exposure": self.exposure,
            "sharpness": self.sharpness,
            "temperature": self.temperature,
            "red_balance": self.red_balance,
            "green_balance": self.green_balance,
            "blue_balance": self.blue_balance,
            "rotation": self.rotation,
            "resize_width": self.resize_width,
            "resize_height": self.resize_height,
        }
        for name, widget in widgets.items():
            value = self.copied_settings.get(name)
            if value is not None:
                widget.setValue(value)

    def apply(self) -> None:
        indices = self._current_indices()
        if not indices or self.project_manager.root is None:
            return
        settings = self.settings()
        settings_dict = settings.__dict__.copy()
        has_crop = any((self.crop_left.value(), self.crop_top.value(), self.crop_right.value(), self.crop_bottom.value()))

        corrected_count = 0
        for index in indices:
            frame = self.project_manager.data.frames[index]
            source = self.project_manager.root / frame.original
            if not source.exists():
                continue
            destination = self.project_manager.root / "corrections" / f"{frame.id}_edit.jpg"
            if has_crop:
                cropped = self.project_manager.root / "temp" / f"{frame.id}_crop.jpg"
                crop_image(source, cropped, self.crop_left.value(), self.crop_top.value(), self.crop_right.value(), self.crop_bottom.value())
                apply_image_edits(cropped, destination, settings)
                cropped.unlink(missing_ok=True)
            else:
                apply_image_edits(source, destination, settings)
            frame.correction = destination.relative_to(self.project_manager.root).as_posix()
            self.project_manager.set_edit_settings(frame.id, settings_dict)
            corrected_count += 1

        self.project_manager.dirty = True
        self.project_manager.autosave()

    def undo(self) -> None:
        indices = self._current_indices()
        removed = 0
        for index in indices:
            if index >= len(self.project_manager.data.frames):
                continue
            frame = self.project_manager.data.frames[index]
            if frame.correction:
                correction = self.project_manager.root / frame.correction
                correction.unlink(missing_ok=True)
                frame.correction = None
                frame.edit_settings = {}
                removed += 1
        if removed:
            self.project_manager.dirty = True
            self.project_manager.autosave()
