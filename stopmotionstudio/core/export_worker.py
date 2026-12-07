"""Qt worker for cancellable FFmpeg exports."""

from __future__ import annotations

from pathlib import Path
import subprocess

from PySide6.QtCore import QThread, Signal


class ExportWorker(QThread):
    progress_changed = Signal(int)
    status_changed = Signal(str)
    finished_successfully = Signal(str)
    failed = Signal(str)

    def __init__(self, command: list[str], destination: Path, parent=None, total_seconds: float = 0.0):
        super().__init__(parent)
        self.command = command
        self.destination = destination
        self.total_seconds = total_seconds
        self.process: subprocess.Popen | None = None

    def run(self) -> None:
        try:
            self.process = subprocess.Popen(
                self.command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            current_progress = 0
            if self.process.stdout:
                for line in self.process.stdout:
                    if line.startswith("out_time_ms="):
                        try:
                            out_ms = int(line.split("=", 1)[1])
                            elapsed_seconds = out_ms / 1_000_000
                            if self.total_seconds > 0:
                                current_progress = max(current_progress, min(99, round(elapsed_seconds / self.total_seconds * 100)))
                                remaining = max(0.0, elapsed_seconds * (100 - current_progress) / max(1, current_progress))
                                self.status_changed.emit(f"Esportazione in corso — {remaining:.0f} s rimanenti")
                            self.progress_changed.emit(current_progress)
                        except ValueError:
                            pass
                    if line.startswith("progress=end"):
                        current_progress = 100

            stderr = ""
            if self.process.stderr:
                stderr = self.process.stderr.read()
            return_code = self.process.wait()
            if return_code == 0:
                self.progress_changed.emit(100)
                self.finished_successfully.emit(str(self.destination))
            else:
                message = stderr.strip() or f"FFmpeg terminato con codice {return_code}"
                self.failed.emit(message)
        except Exception as error:
            self.failed.emit(str(error))

    def cancel(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
