from pathlib import Path

from PIL import Image

from stopmotionstudio.core.flicker import analyze_flicker, correct_flicker_frame


def test_flicker_detects_artificial_luminance_spike(tmp_path):
    paths = []
    for index, value in enumerate((128, 130, 180, 132)):
        path = tmp_path / f"frame_{index}.png"
        Image.new("RGB", (20, 20), (value, value, value)).save(path)
        paths.append(path)

    analysis = analyze_flicker(paths, threshold=20.0)

    assert len(analysis.frames) == 4
    assert 2 in analysis.suspicious_indices


def test_flicker_correction_is_written_separately(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "correction" / "corrected.jpg"
    Image.new("RGB", (20, 20), (60, 60, 60)).save(source)

    result = correct_flicker_frame(source, destination, target_mean=128.0, contrast_factor=1.05)

    assert result == destination
    assert destination.exists()
    with Image.open(source) as source_image:
        assert source_image.getpixel((0, 0)) == (60, 60, 60)
    with Image.open(destination) as corrected:
        assert corrected.getpixel((0, 0))[0] > 60
