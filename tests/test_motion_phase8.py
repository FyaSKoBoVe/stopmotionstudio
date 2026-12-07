from PIL import Image

from stopmotionstudio.core.motion_track import analyze_motion, track_template_between_frames


def test_motion_analysis_distance_and_regularity():
    analysis = analyze_motion([[0.0, 0.0], [0.1, 0.0], [0.2, 0.0]], 100, 100)
    assert analysis.distance_pixels == 20.0
    assert analysis.regularity == 1.0


def test_template_tracking_moves_with_object(tmp_path):
    first = tmp_path / "first.png"
    second = tmp_path / "second.png"

    first_image = Image.new("L", (100, 100), 30)
    second_image = Image.new("L", (100, 100), 30)
    first_image.paste(220, (20, 20, 35, 35))
    second_image.paste(220, (45, 20, 60, 35))
    first_image.save(first)
    second_image.save(second)

    result = track_template_between_frames(first, second, (0.275, 0.275), search_radius=30)

    assert result is not None
    assert result[0] > 0.45
