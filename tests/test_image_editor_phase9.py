from PIL import Image

from stopmotionstudio.core.image_editor import (
    ImageEditSettings,
    apply_image_edits,
    crop_image,
)


def test_apply_image_edits_is_non_destructive(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "corrections" / "edited.jpg"
    Image.new("RGB", (100, 80), (100, 100, 100)).save(source)

    settings = ImageEditSettings(brightness=1.5, contrast=1.2, saturation=0.5)
    result = apply_image_edits(source, destination, settings)

    assert result == destination
    assert destination.exists()
    assert Image.open(source).getpixel((0, 0)) == (100, 100, 100)
    assert Image.open(destination).getpixel((0, 0))[0] > 100


def test_crop_image(tmp_path):
    source = tmp_path / "source.png"
    destination = tmp_path / "cropped.jpg"
    Image.new("RGB", (100, 80), "blue").save(source)

    result = crop_image(source, destination, 10, 20, 60, 70)

    assert result == destination
    assert Image.open(destination).size == (50, 50)
