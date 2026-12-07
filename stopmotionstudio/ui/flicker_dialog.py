"""Flicker analysis and non-destructive correction dialog."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.flicker import analyze_flicker, correct_flicker_frame


class FlickerChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.values: list[float] = []
        self.suspicious: set[int] = set()
        self.setMinimumHeight(180)

    def set_values(self, values: list[float], suspicious: list[int]) -> None:
        self.values = values
        self.suspicious = set(suspicious)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#101216"))
        if not self.values:
            painter.setPen(QColor("#8a929d"))
            painter.drawText(self.rect(), Qt.AlignCenter, "Nessun dato analizzato")
            painter.end()
            return

        low = max(0.0, min(self.values) - 5)
        high = min(255.0, max(self.values) + 5)
        if high <= low:
            high = low + 1
        left, right = 35, self.width() - 15
        top, bottom = 15, self.height() - 25

        painter.setPen(QColor("#343b45"))
        for step in range(5):
            y = top + (bottom - top) * step // 4
            painter.drawLine(left, y, right, y)

        points = []
        for index, value in enumerate(self.values):
            x = left if len(self.values) == 1 else left + (right - left) * index // (len(self.values) - 1)
            y = bottom - int((value - low) * (bottom - top) / (high - low))
            points.append((x, y))

        painter.setPen(QColor("#5b8def"))
        for first, second in zip(points, points[1:]):
            painter.drawLine(first[0], first[1], second[0], second[1])

        for index, (x, y) in enumerate(points):
            is_suspicious = index in self.suspicious
            painter.setBrush(QColor("#ff6b6b") if is_suspicious else QColor("#5b8def"))
            painter.setPen(QColor("#ff6b6b") if is_suspicious else QColor("#8db5ff"))
            painter.drawEllipse(x - 4, y - 4, 8, 8)

        painter.setPen(QColor("#aeb8c6"))
        painter.drawText(left, self.height() - 5, "Fotogramma")
        painter.end()


class FlickerDialog(QDialog):
    def __init__(self, project_manager, selected_indices=None, parent=None):
        super().__init__(parent)
        self.project_manager = project_manager
        self.selected_indices = selected_indices or []
        self.analysis = None
        self.setWindowTitle("Flicker Detection")
        self.resize(760, 540)

        layout = QVBoxLayout(self)
        controls = QFormLayout()

        self.threshold = QDoubleSpinBox()
        self.threshold.setRange(0.5, 100.0)
        self.threshold.setDecimals(1)
        self.threshold.setValue(8.0)
        self.threshold.setSuffix(" / 255")
        controls.addRow("Soglia variazione", self.threshold)

        self.analyze_selection = QCheckBox("Analizza solo i fotogrammi selezionati")
        controls.addRow("Ambito", self.analyze_selection)

        self.normalize = QCheckBox("Normalizza luminosità")
        self.normalize.setChecked(True)
        controls.addRow("Correzione", self.normalize)

        self.adjust_contrast = QCheckBox("Correggi contrasto")
        controls.addRow("", self.adjust_contrast)

        self.contrast_factor = QDoubleSpinBox()
        self.contrast_factor.setRange(0.5, 2.0)
        self.contrast_factor.setDecimals(2)
        self.contrast_factor.setValue(1.05)
        controls.addRow("Fattore contrasto", self.contrast_factor)

        layout.addLayout(controls)

        self.chart = FlickerChart()
        layout.addWidget(self.chart)

        preview_layout = QHBoxLayout()
        self.before_preview = QLabel("Prima")
        self.after_preview = QLabel("Dopo")
        for label in (self.before_preview, self.after_preview):
            label.setMinimumSize(280, 140)
            label.setAlignment(Qt.AlignCenter)
            label.setStyleSheet("background: #0b0d10; border: 1px solid #343b45;")
        preview_layout.addWidget(self.before_preview)
        preview_layout.addWidget(self.after_preview)
        layout.addLayout(preview_layout)

        self.report = QPlainTextEdit()
        self.report.setReadOnly(True)
        self.report.setMaximumHeight(100)
        layout.addWidget(self.report)

        buttons = QHBoxLayout()
        analyze_button = QPushButton("Analizza")
        analyze_button.clicked.connect(self.analyze)
        preview_button = QPushButton("Anteprima correzione")
        preview_button.clicked.connect(self.preview_correction)
        apply_suspicious = QPushButton("Applica ai sospetti")
        apply_suspicious.clicked.connect(lambda: self.apply_correction(suspicious_only=True))
        apply_selection = QPushButton("Applica alla selezione")
        apply_selection.clicked.connect(lambda: self.apply_correction(suspicious_only=False))
        undo_button = QPushButton("Annulla correzioni")
        undo_button.clicked.connect(self.undo_correction)
        close_button = QPushButton("Chiudi")
        close_button.clicked.connect(self.close)
        for button in (analyze_button, preview_button, apply_suspicious, apply_selection, undo_button, close_button):
            buttons.addWidget(button)
        layout.addLayout(buttons)

    def _selected_analysis_frames(self):
        frames = self.project_manager.data.frames
        if self.analyze_selection.isChecked() and self.selected_indices:
            indices = [index for index in self.selected_indices if 0 <= index < len(frames)]
        else:
            indices = list(range(len(frames)))
        return indices, [frames[index] for index in indices]

    def analyze(self) -> None:
        if self.project_manager.root is None:
            self.report.setPlainText("Apri o crea un progetto prima dell'analisi.")
            return

        indices, frames = self._selected_analysis_frames()
        paths = [self.project_manager.root / frame.original for frame in frames]
        existing = [(index, path) for index, path in zip(indices, paths) if path.exists()]
        if not existing:
            self.report.setPlainText("Nessun fotogramma originale disponibile.")
            return

        start_index = existing[0][0]
        self.analysis = analyze_flicker(
            [path for _, path in existing],
            threshold=self.threshold.value(),
            start_index=start_index,
        )
        self.chart.set_values(
            [result.mean_luminance for result in self.analysis.frames],
            [result.frame_index - start_index for result in self.analysis.suspicious_indices],
        )

        lines = [
            f"Fotogrammi analizzati: {len(self.analysis.frames)}",
            f"Fotogrammi sospetti: {len(set(self.analysis.suspicious_indices))}",
        ]
        for result in self.analysis.frames:
            change = "—" if result.change_from_previous is None else f"{result.change_from_previous:.2f}"
            lines.append(
                f"{result.frame_index + 1:03d}: luminanza {result.mean_luminance:.2f}, variazione {change}"
            )
        self.report.setPlainText("\n".join(lines))

    def preview_correction(self) -> None:
        indices, frames = self._selected_analysis_frames()
        if not frames:
            return
        index = indices[0]
        frame = frames[0]
        original = self.project_manager.root / frame.original
        if not original.exists():
            return

        self.before_preview.setPixmap(QPixmap(str(original)).scaled(280, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        target_mean = self._target_mean(indices)
        preview_path = self.project_manager.root / "temp" / f"flicker_preview_{frame.id}.jpg"
        contrast = self.contrast_factor.value() if self.adjust_contrast.isChecked() else 1.0
        if self.normalize.isChecked():
            correct_flicker_frame(original, preview_path, target_mean, contrast)
        else:
            from PIL import Image, ImageEnhance
            with Image.open(original) as source:
                preview = ImageEnhance.Contrast(source.convert("RGB")).enhance(contrast)
                preview.save(preview_path, quality=95)
        self.after_preview.setPixmap(QPixmap(str(preview_path)).scaled(280, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _target_mean(self, indices: list[int]) -> float:
        means = []
        for index in indices:
            frame = self.project_manager.data.frames[index]
            path = self.project_manager.root / frame.original
            if path.exists():
                analysis = analyze_flicker([path], threshold=0.0, start_index=index)
                means.append(analysis.frames[0].mean_luminance)
        return sum(means) / len(means) if means else 128.0

    def apply_correction(self, suspicious_only: bool) -> None:
        if self.project_manager.root is None:
            return

        indices, frames = self._selected_analysis_frames()
        if suspicious_only and self.analysis is not None:
            suspicious = set(self.analysis.suspicious_indices)
            targets = [(index, frame) for index, frame in zip(indices, frames) if index in suspicious]
        else:
            targets = list(zip(indices, frames))

        if not targets:
            self.report.appendPlainText("Nessun fotogramma da correggere.")
            return

        target_mean = self._target_mean([index for index, _ in targets])
        contrast = self.contrast_factor.value() if self.adjust_contrast.isChecked() else 1.0
        corrected_count = 0
        for index, frame in targets:
            source = self.project_manager.root / frame.original
            if not source.exists():
                continue
            destination = self.project_manager.root / "corrections" / f"{frame.id}.jpg"
            if self.normalize.isChecked():
                correct_flicker_frame(source, destination, target_mean, contrast)
            else:
                from PIL import Image, ImageEnhance
                with Image.open(source) as image:
                    ImageEnhance.Contrast(image.convert("RGB")).enhance(contrast).save(destination, quality=95)
            frame.correction = destination.relative_to(self.project_manager.root).as_posix()
            corrected_count += 1

        self.project_manager.dirty = True
        self.project_manager.autosave()
        self.report.appendPlainText(f"Corretti non distruttivamente: {corrected_count} fotogrammi.")

    def undo_correction(self) -> None:
        indices, frames = self._selected_analysis_frames()
        removed = 0
        for frame in frames:
            if not frame.correction:
                continue
            path = self.project_manager.root / frame.correction
            if path.exists():
                path.unlink()
            frame.correction = None
            removed += 1
        if removed:
            self.project_manager.dirty = True
            self.project_manager.autosave()
        self.report.appendPlainText(f"Correzioni annullate: {removed} fotogrammi.")
