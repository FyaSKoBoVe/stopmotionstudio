"""Dialog for choosing a transition at the end of a scene."""

from pathlib import Path

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QCheckBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


TRANSITION_OPTIONS = (
    ("Nessuna", "none"),
    ("Dissolvenza incrociata", "crossfade"),
    ("Dissolvenza al nero", "fade_black"),
    ("Tendina da sinistra", "wipe"),
)


class SceneTransitionDialog(QDialog):
    def __init__(
        self,
        scene,
        parent=None,
        outgoing_path: Path | None = None,
        incoming_path: Path | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Transizione dopo {scene.name}")
        self.setMinimumWidth(500)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"Scegli la transizione verso la scena successiva a «{scene.name}»."))
        layout.addWidget(QLabel("Puoi riprodurre un'anteprima dell'effetto prima di confermare."))
        layout.addWidget(QLabel("Le tracce audio mantengono le posizioni impostate nella timeline."))

        self.outgoing = QPixmap(str(outgoing_path)) if outgoing_path else QPixmap()
        self.incoming = QPixmap(str(incoming_path)) if incoming_path else QPixmap()
        self.preview = QLabel("Immagini di anteprima non disponibili")
        self.preview.setFixedSize(480, 270)
        self.preview.setAlignment(Qt.AlignCenter)
        self.preview.setStyleSheet("background: #0b0d10; border: 1px solid #343b45;")
        layout.addWidget(self.preview, alignment=Qt.AlignHCenter)
        self.preview_button = QPushButton("Riproduci anteprima")
        self.preview_button.clicked.connect(self._start_preview)
        layout.addWidget(self.preview_button)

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
        self.extend_duration = QCheckBox("Aggiungi la durata della transizione al video")
        self.extend_duration.setChecked(scene.transition_extends_duration)
        self.extend_duration.setToolTip(
            "Se selezionato, la transizione aggiunge tempo al video. "
            "Se deselezionato, la transizione si sovrappone alle scene."
        )
        form.addRow("Durata video", self.extend_duration)
        layout.addLayout(form)
        self.transition.currentIndexChanged.connect(self._update_preview_button)
        self.preview_timer = QTimer(self)
        self.preview_timer.setInterval(40)
        self.preview_timer.timeout.connect(self._advance_preview)
        self._preview_progress = 0.0
        if not self.outgoing.isNull() and not self.incoming.isNull():
            self._render_preview(0.0)
        self._update_preview_button()

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _update_preview_button(self) -> None:
        has_images = not self.outgoing.isNull() and not self.incoming.isNull()
        can_preview = has_images and self.transition.currentData() != "none"
        self.preview_button.setEnabled(can_preview and not self.preview_timer.isActive())

    def _start_preview(self) -> None:
        if self.transition.currentData() == "none":
            return
        self._preview_progress = 0.0
        self._render_preview(self._preview_progress)
        self.preview_button.setText("Anteprima in corso…")
        self.preview_button.setEnabled(False)
        self.preview_timer.start()

    def _advance_preview(self) -> None:
        step = self.preview_timer.interval() / 1000 / self.duration.value()
        self._preview_progress = min(1.0, self._preview_progress + step)
        self._render_preview(self._preview_progress)
        if self._preview_progress >= 1.0:
            self.preview_timer.stop()
            self.preview_button.setText("Riproduci anteprima")
            self._update_preview_button()

    def _render_preview(self, progress: float) -> None:
        size = self.preview.size()

        def fit(image: QPixmap) -> QPixmap:
            scaled = image.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            canvas = QPixmap(size)
            canvas.fill(Qt.black)
            painter = QPainter(canvas)
            painter.drawPixmap(
                (size.width() - scaled.width()) // 2,
                (size.height() - scaled.height()) // 2,
                scaled,
            )
            painter.end()
            return canvas

        outgoing = fit(self.outgoing)
        incoming = fit(self.incoming)
        canvas = QPixmap(size)
        canvas.fill(Qt.black)
        painter = QPainter(canvas)
        painter.drawPixmap(0, 0, outgoing)
        effect = self.transition.currentData()
        if effect == "crossfade":
            painter.setOpacity(progress)
            painter.drawPixmap(0, 0, incoming)
        elif effect == "fade_black":
            if progress < 0.5:
                painter.setOpacity(progress * 2)
                painter.fillRect(canvas.rect(), QColor(Qt.black))
            else:
                painter.fillRect(canvas.rect(), QColor(Qt.black))
                painter.setOpacity((progress - 0.5) * 2)
                painter.drawPixmap(0, 0, incoming)
        elif effect == "wipe":
            reveal_width = round(size.width() * progress)
            painter.drawPixmap(
                QRect(0, 0, reveal_width, size.height()),
                incoming,
                QRect(0, 0, reveal_width, size.height()),
            )
        painter.end()
        self.preview.setPixmap(canvas)

    def values(self) -> tuple[str, float, bool]:
        return (
            str(self.transition.currentData()),
            self.duration.value(),
            self.extend_duration.isChecked(),
        )
