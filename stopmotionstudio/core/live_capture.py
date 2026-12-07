"""Threaded webcam live capture."""

from PySide6.QtCore import QThread, Signal

from .camera import WebcamCapture


class LiveCaptureThread(QThread):
    frame_ready = Signal(object)
    connection_failed = Signal(str)

    def __init__(self, device_index: int, width: int = 1280, height: int = 720, parent=None) -> None:
        super().__init__(parent)
        self.capture = WebcamCapture(device_index)
        self.width = width
        self.height = height
        self._running = False

    def run(self) -> None:
        if not self.capture.connect(self.width, self.height):
            self.connection_failed.emit("Impossibile aprire la webcam selezionata")
            return
        self._running = True
        while self._running:
            frame = self.capture.read()
            if frame is None:
                self.connection_failed.emit("Connessione alla webcam persa")
                break
            self.frame_ready.emit(frame)
            self.msleep(33)
        self.capture.disconnect()

    def stop(self) -> None:
        self._running = False
        self.capture.disconnect()
