import numpy as np
from pathlib import Path

from stopmotionstudio.core.camera import (
    CameraDevice,
    GPhotoCamera,
    enumerate_gphoto_cameras,
    _linux_webcam_indices,
    mirror_frame,
    probe_webcam_resolutions,
)


def test_gphoto_adapter_reports_unavailable_or_available(monkeypatch):
    monkeypatch.setattr("stopmotionstudio.core.camera.shutil.which", lambda name: None)
    devices, status = enumerate_gphoto_cameras()
    assert devices == []
    assert "non disponibile" in status


def test_gphoto_adapter_capture_requires_executable(monkeypatch):
    monkeypatch.setattr("stopmotionstudio.core.camera.shutil.which", lambda name: None)
    adapter = GPhotoCamera()
    success, message = adapter.capture_to("unused.jpg")
    assert not success
    assert "non disponibile" in message


def test_webcam_resolution_probe_uses_confirmed_frame_sizes():
    class FakeCapture:
        current_size = (640, 480)

        def set(self, property_id, value):
            if property_id == 3:
                self.requested_width = int(value)
            elif property_id == 4:
                self.current_size = (self.requested_width, int(value))

        def read(self):
            width, height = self.current_size
            if (width, height) not in {(640, 480), (1280, 720)}:
                width, height = (640, 480)
            return True, np.zeros((height, width, 3), dtype=np.uint8)

    capture = FakeCapture()
    resolutions = probe_webcam_resolutions(capture)
    device = CameraDevice("webcam", 0, "Webcam 0", "OpenCV", resolutions)

    assert resolutions == ((640, 480), (1280, 720))
    assert device.max_resolution == (1280, 720)


def test_mirror_frame_flips_only_when_enabled():
    frame = np.array([[[1, 2, 3], [4, 5, 6]]], dtype=np.uint8)

    assert np.array_equal(mirror_frame(frame, False), frame)
    assert np.array_equal(mirror_frame(frame, True), frame[:, ::-1])


def test_linux_webcam_scan_uses_only_present_capture_nodes(monkeypatch):
    nodes = [Path("/dev/video0"), Path("/dev/video2"), Path("/dev/video7")]
    monkeypatch.setattr(Path, "glob", lambda self, pattern: iter(nodes))
    monkeypatch.setattr(
        "stopmotionstudio.core.camera._is_v4l2_capture_device",
        lambda path: path.name != "video2",
    )

    assert _linux_webcam_indices(8) == [0, 7]
    assert _linux_webcam_indices(7) == [0]
