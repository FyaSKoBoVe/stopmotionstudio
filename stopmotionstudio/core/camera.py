"""Camera discovery and webcam live capture services."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import struct
import shutil
import subprocess
import sys

import cv2


@dataclass(frozen=True)
class CameraDevice:
    kind: str
    index: int | None
    name: str
    adapter: str
    resolutions: tuple[tuple[int, int], ...] = ()

    @property
    def max_resolution(self) -> tuple[int, int] | None:
        return max(self.resolutions, key=lambda size: size[0] * size[1], default=None)


_COMMON_WEBCAM_RESOLUTIONS = (
    (3840, 2160),
    (2560, 1440),
    (1920, 1080),
    (1600, 1200),
    (1280, 960),
    (1280, 720),
    (1024, 768),
    (800, 600),
    (640, 480),
)


def probe_webcam_resolutions(capture: cv2.VideoCapture) -> tuple[tuple[int, int], ...]:
    """Return modes confirmed by frames read from an open webcam."""
    resolutions: set[tuple[int, int]] = set()
    for width, height in _COMMON_WEBCAM_RESOLUTIONS:
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        ok, frame = capture.read()
        if ok and frame is not None:
            actual = (int(frame.shape[1]), int(frame.shape[0]))
            if actual == (width, height):
                resolutions.add(actual)

    if not resolutions:
        ok, frame = capture.read()
        if ok and frame is not None:
            resolutions.add((int(frame.shape[1]), int(frame.shape[0])))
    return tuple(sorted(resolutions, key=lambda size: size[0] * size[1]))


def mirror_frame(frame, enabled: bool):
    return cv2.flip(frame, 1) if enabled else frame


def _is_v4l2_capture_device(path: Path) -> bool:
    import fcntl

    try:
        descriptor = os.open(path, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return False
    try:
        capability = bytearray(104)
        fcntl.ioctl(descriptor, 0x80685600, capability, True)
    except OSError:
        return False
    finally:
        os.close(descriptor)

    capabilities = struct.unpack_from("I", capability, 84)[0]
    device_capabilities = struct.unpack_from("I", capability, 88)[0]
    if capabilities & 0x80000000:
        capabilities = device_capabilities
    return bool(capabilities & (0x00000001 | 0x00001000))


def _linux_webcam_indices(max_devices: int) -> list[int]:
    indices = []
    for path in Path("/dev").glob("video[0-9]*"):
        suffix = path.name.removeprefix("video")
        if not suffix.isdigit():
            continue
        index = int(suffix)
        if index < max_devices and _is_v4l2_capture_device(path):
            indices.append(index)
    return sorted(indices)


def enumerate_webcams(max_devices: int = 8) -> list[CameraDevice]:
    devices: list[CameraDevice] = []
    indices = _linux_webcam_indices(max_devices) if sys.platform.startswith("linux") else range(max_devices)
    for index in indices:
        capture = cv2.VideoCapture(index)
        if capture.isOpened():
            resolutions = probe_webcam_resolutions(capture)
            devices.append(CameraDevice("webcam", index, f"Webcam {index}", "OpenCV", resolutions))
            capture.release()
    return devices


def enumerate_gphoto_cameras() -> tuple[list[CameraDevice], str]:
    executable = shutil.which("gphoto2")
    if executable is None:
        return [], "gPhoto2 non disponibile"

    try:
        result = subprocess.run(
            [executable, "--auto-detect"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return [], f"Errore rilevamento gPhoto2: {error}"

    if result.returncode != 0:
        message = result.stderr.strip() or "gPhoto2 non ha rilevato dispositivi"
        return [], message

    devices: list[CameraDevice] = []
    for line in result.stdout.splitlines()[2:]:
        if "usb:" not in line:
            continue
        name, address = line.rsplit("usb:", 1)
        devices.append(CameraDevice("dslr", int(address.split(",")[0]) if address.split(",")[0].isdigit() else None,
                                    name.strip(), "gPhoto2"))
    return devices, "gPhoto2 disponibile"


class WebcamCapture:
    """Small OpenCV wrapper with explicit connection and error handling."""

    def __init__(self, index: int) -> None:
        self.index = index
        self.capture: cv2.VideoCapture | None = None

    def connect(self, width: int | None = None, height: int | None = None) -> bool:
        self.capture = cv2.VideoCapture(self.index)
        if not self.capture.isOpened():
            self.capture.release()
            self.capture = None
            return False
        if width:
            self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        if height:
            self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        return True

    def read(self):
        if self.capture is None:
            return None
        ok, frame = self.capture.read()
        return frame if ok else None

    def set_property(self, property_id: int, value: float) -> bool:
        if self.capture is None:
            return False
        return bool(self.capture.set(property_id, value))

    def disconnect(self) -> None:
        if self.capture is not None:
            self.capture.release()
            self.capture = None


class GPhotoCamera:
    """gPhoto2 CLI adapter for Linux/macOS DSLR tethering."""

    def __init__(self) -> None:
        self.executable = shutil.which("gphoto2")

    @property
    def available(self) -> bool:
        return self.executable is not None

    def get_config(self, name: str) -> tuple[list[str], str | None]:
        if not self.available:
            return [], None
        try:
            result = subprocess.run(
                [self.executable, "--get-config", name],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return [], None
        if result.returncode != 0:
            return [], None

        choices: list[str] = []
        current = None
        for line in result.stdout.splitlines():
            line = line.strip()
            if line.startswith("Choice:"):
                choice = line.split(None, 2)[-1].strip()
                if choice:
                    choices.append(choice)
            elif line.startswith("Current:"):
                current = line.split(":", 1)[1].strip()
        return choices, current

    def set_config(self, name: str, value: str) -> tuple[bool, str]:
        if not self.available:
            return False, "gPhoto2 non disponibile"
        try:
            result = subprocess.run(
                [self.executable, "--set-config", f"{name}={value}"],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, str(error)
        if result.returncode != 0:
            return False, result.stderr.strip() or "Impostazione fotocamera non supportata"
        return True, "Impostazione applicata"

    def capture_to(self, destination) -> tuple[bool, str]:
        if not self.available:
            return False, "gPhoto2 non disponibile"
        try:
            result = subprocess.run(
                [self.executable, "--capture-image-and-download", "--filename", str(destination)],
                capture_output=True,
                text=True,
                timeout=60,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, str(error)
        if result.returncode != 0:
            return False, result.stderr.strip() or "Errore durante lo scatto gPhoto2"
        if not destination.exists():
            return False, "gPhoto2 non ha restituito il file acquisito"
        return True, "Immagine acquisita tramite gPhoto2"
