from stopmotionstudio.core.playback import (
    animation_duration_seconds,
    frame_duration_seconds,
    frame_interval_ms,
)


def test_playback_interval_and_duration():
    assert frame_interval_ms(12, 1.0) == 83
    assert round(animation_duration_seconds(24, 12, 1.0), 2) == 2.0
    assert round(animation_duration_seconds(24, 12, 2.0), 2) == 1.0


def test_custom_frame_duration_is_scaled_by_speed():
    assert round(frame_duration_seconds(2.0, 10, 1.0), 2) == 0.2
    assert round(frame_duration_seconds(2.0, 10, 2.0), 2) == 0.1
