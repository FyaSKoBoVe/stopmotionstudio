"""Animation playback timing calculations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PlaybackSettings:
    fps: int = 12
    speed: float = 1.0
    loop: bool = False


def frame_interval_ms(fps: int, speed: float = 1.0) -> int:
    fps = max(1, fps)
    speed = max(0.25, speed)
    return max(1, round(1000.0 / (fps * speed)))


def frame_duration_seconds(frame_duration: float, fps: int, speed: float = 1.0) -> float:
    fps = max(1, fps)
    speed = max(0.25, speed)
    return max(0.01, frame_duration) / fps / speed


def animation_duration_seconds(frame_count: int, fps: int, speed: float = 1.0) -> float:
    fps = max(1, fps)
    speed = max(0.25, speed)
    return frame_count / fps / speed
