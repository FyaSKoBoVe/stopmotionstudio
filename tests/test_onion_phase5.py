import sys

import pytest

pytest.importorskip("PySide6")

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from stopmotionstudio.core.preferences import PreferenceManager
from stopmotionstudio.ui.live_view import LiveViewWidget
from stopmotionstudio.ui.main_window import MainWindow
from stopmotionstudio.ui.theme import apply_modern_theme


@pytest.fixture(scope="module")
def app():
    application = QApplication.instance() or QApplication([sys.argv[0]])
    yield application


def test_onion_overlays_can_be_set_and_cleared(app):
    view = LiveViewWidget()
    pixmap = QPixmap(32, 32)
    pixmap.fill(QColor("white"))

    view.set_onion_overlays([(pixmap, QColor("red"), 0.45)])
    assert len(view._onion_overlays) == 1

    view.set_comparison_mode(True)
    assert view._comparison_mode

    view.clear_onion_overlays()
    assert view._onion_overlays == []
    view.close()


def test_difference_mode_can_be_enabled(app):
    view = LiveViewWidget()
    view.set_difference_mode(True, sensitivity=75)
    assert view._difference_mode
    assert not view._comparison_mode
    assert view._difference_sensitivity == 75

    view.set_comparison_mode(True)
    assert view._comparison_mode
    assert not view._difference_mode
    view.close()


def test_difference_pixmap_highlights_changed_pixels(app):
    view = LiveViewWidget()
    current = QPixmap(8, 8)
    current.fill(QColor("blue"))
    reference = QPixmap(8, 8)
    reference.fill(QColor("red"))

    difference = view._difference_pixmap(current, reference, current.size(), sensitivity=100)
    pixel = difference.toImage().pixelColor(4, 4)

    assert pixel.blue() > pixel.green()
    view.close()


def _patterned_frame(x_offset: int) -> QPixmap:
    pixmap = QPixmap(96, 64)
    pixmap.fill(QColor("black"))
    painter = QPainter(pixmap)
    painter.fillRect(x_offset, 8, 24, 20, QColor("white"))
    painter.fillRect(x_offset + 30, 34, 14, 18, QColor("red"))
    painter.drawLine(x_offset, 58, x_offset + 44, 2)
    painter.end()
    return pixmap


def _mean_pixel_difference(first: QPixmap, second: QPixmap) -> float:
    first_image = first.toImage().convertToFormat(QImage.Format_RGB888)
    second_image = second.toImage().convertToFormat(QImage.Format_RGB888)
    first_pixels = np.frombuffer(first_image.constBits(), dtype=np.uint8).reshape(
        first_image.height(), first_image.width(), 3
    )
    second_pixels = np.frombuffer(second_image.constBits(), dtype=np.uint8).reshape(
        second_image.height(), second_image.width(), 3
    )
    return float(np.abs(first_pixels.astype(np.int16) - second_pixels.astype(np.int16)).mean())


def test_blend_weight_controls_frame_mix(app):
    view = LiveViewWidget()
    current = QPixmap(8, 8)
    current.fill(QColor("blue"))
    reference = QPixmap(8, 8)
    reference.fill(QColor("red"))

    previous_only = view._blend_pixmaps(current, reference, 0).toImage().pixelColor(4, 4)
    current_only = view._blend_pixmaps(current, reference, 100).toImage().pixelColor(4, 4)

    assert previous_only.red() == 255 and previous_only.blue() == 0
    assert current_only.blue() == 255 and current_only.red() == 0
    view.close()


def test_blend_averages_up_to_three_previous_frames(app):
    view = LiveViewWidget()
    current = QPixmap(8, 8)
    current.fill(QColor("blue"))
    previous_frames = []
    for color in ("red", "green", "white"):
        pixmap = QPixmap(8, 8)
        pixmap.fill(QColor(color))
        previous_frames.append(pixmap)

    view._base_pixmap = current
    view.set_onion_overlays([], previous_references=previous_frames)
    view.set_blend_mode(True, current_weight=0)
    blended = view._blend_pixmap_cache.toImage().pixelColor(4, 4)

    assert 165 <= blended.red() <= 175
    assert 122 <= blended.green() <= 132
    assert 80 <= blended.blue() <= 90
    view.close()


def test_previous_frame_limit_is_three(app, tmp_path):
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))

    assert window.camera_panel.previous_count.maximum() == 3

    window.close()


def test_alignment_grid_can_be_enabled(app):
    view = LiveViewWidget()
    view.set_onion_alignment_grid(True)
    assert view._onion_grid_enabled
    view.close()


def test_rgb_conversion_supports_padded_image_rows(app):
    pixmap = QPixmap(97, 65)
    pixmap.fill(QColor("white"))

    pixels = LiveViewWidget._rgb_pixels(pixmap, 97, 65)

    assert pixels.shape == (65, 97, 3)


def test_registration_reduces_translation_difference(app):
    view = LiveViewWidget()
    reference = _patterned_frame(18)
    current = _patterned_frame(24)

    aligned = view.register_pixmap(reference, current)

    assert aligned is not None
    assert _mean_pixel_difference(current, aligned) < _mean_pixel_difference(current, reference)
    view.close()


def test_motion_vectors_are_calculated_for_adjacent_frames(app):
    view = LiveViewWidget()

    vectors = view._calculate_motion_vectors(
        _patterned_frame(24),
        _patterned_frame(18),
    )

    assert vectors
    view.close()


def test_new_onion_layers_render_together(app):
    view = LiveViewWidget()
    view.resize(360, 240)
    current = _patterned_frame(24)
    previous = _patterned_frame(18)
    view._base_pixmap = current
    view.set_onion_overlays(
        [(previous, QColor("red"), 0.5)],
        previous_reference=previous,
        motion_vectors=True,
        require_previous_reference=True,
    )
    view.set_onion_alignment_grid(True)
    view.set_blend_mode(True, 50)

    rendered = QPixmap(view.size())
    view.render(rendered)
    assert not rendered.isNull()

    view.set_difference_mode(True)
    view.render(rendered)
    view.set_comparison_mode(True)
    view.render(rendered)
    view.close()


def test_onion_controls_are_connected_and_exclusive(app, tmp_path):
    window = MainWindow(preferences=PreferenceManager(tmp_path / "preferences.json"))

    assert window.camera_panel.onion_enabled.isChecked()
    assert window.camera_panel.onion_blend.isChecked()
    assert window.live_view._blend_mode

    window.camera_panel.onion_compare.setChecked(True)
    assert window.live_view._comparison_mode
    window.camera_panel.onion_blend.setChecked(True)
    assert window.live_view._blend_mode
    assert not window.camera_panel.onion_compare.isChecked()
    window.camera_panel.onion_difference.setChecked(True)
    assert window.live_view._difference_mode
    assert not window.camera_panel.onion_blend.isChecked()
    window.camera_panel.onion_alignment_grid.setChecked(True)
    assert window.live_view._onion_grid_enabled

    window.close()


def test_motion_path_is_overlaid_on_both_side_by_side_images(app):
    view = LiveViewWidget()
    view.resize(480, 300)
    current = QPixmap(640, 360)
    current.fill(QColor("#101010"))
    reference = QPixmap(640, 360)
    reference.fill(QColor("#202020"))
    view._base_pixmap = current
    view.set_onion_overlays([], previous_reference=reference)
    view.set_motion_tracks(
        [
            {
                "id": "motion_001",
                "points": [{"x": 0.1, "y": 0.5}, {"x": 0.9, "y": 0.5}],
                "curve": False,
            }
        ],
        enabled=True,
    )
    view.set_comparison_mode(True)

    targets = view._motion_display_rects()
    assert len(targets) == 2
    left_position = QPoint(targets[0].center().x(), targets[0].center().y())
    right_position = QPoint(targets[1].center().x(), targets[1].center().y())
    assert view._motion_position(left_position)[0] == pytest.approx([0.5, 0.5], abs=0.01)
    assert view._motion_position(right_position)[0] == pytest.approx([0.5, 0.5], abs=0.01)

    rendered = QPixmap(view.size())
    rendered.fill(Qt.transparent)
    view.render(rendered)
    color = view._motion_track_color(0)
    image = rendered.toImage()
    for target in targets:
        x_start = round(target.left() + 0.2 * target.width())
        x_end = round(target.left() + 0.8 * target.width())
        y_center = round(target.top() + 0.5 * target.height())
        assert any(
            (pixel := image.pixelColor(x, y)).red() > 150
            and pixel.green() < 100
            and pixel.blue() < 100
            for x in range(x_start, x_end)
            for y in range(y_center - 2, y_center + 3)
        )
    view.close()


@pytest.mark.parametrize(
    ("theme", "disabled_button_color"),
    [("dark", "#252a31"), ("light", "#e2e6eb")],
)
def test_onion_controls_disable_options_unused_by_current_configuration(
    app,
    tmp_path,
    theme,
    disabled_button_color,
):
    previous_stylesheet = app.styleSheet()
    previous_palette = app.palette()
    apply_modern_theme(app, theme)
    window = MainWindow(preferences=PreferenceManager(tmp_path / "onion-controls.json"))
    panel = window.camera_panel
    window.show()
    QApplication.processEvents()

    assert panel.blend_current_weight.isEnabled()
    assert not panel.difference_sensitivity.isEnabled()
    assert not panel.previous_opacity.isEnabled()
    assert not panel.next_count.isEnabled()
    assert not panel._onion_form.labelForField(panel.difference_sensitivity).isEnabled()

    panel.onion_compare.setChecked(True)
    assert not panel.blend_current_weight.isEnabled()
    assert not panel.previous_color_button.isEnabled()
    assert not panel.next_color_button.isEnabled()
    assert panel.previous_count.isEnabled()
    assert not panel._onion_form.labelForField(panel.blend_current_weight).isEnabled()
    assert not panel._onion_form.labelForField(panel.previous_color_button).isEnabled()
    disabled_button_render = QPixmap(panel.previous_color_button.size())
    disabled_button_render.fill(Qt.transparent)
    panel.previous_color_button.render(disabled_button_render)
    assert (
        disabled_button_render.toImage().pixelColor(4, 4)
        == QColor(disabled_button_color)
    )
    previous_weight = panel.blend_current_weight.value()
    QTest.mouseClick(
        panel.blend_current_weight,
        Qt.LeftButton,
        pos=QPoint(panel.blend_current_weight.width() - 1, panel.blend_current_weight.height() // 2),
    )
    assert panel.blend_current_weight.value() == previous_weight

    panel.onion_difference.setChecked(True)
    assert panel.difference_sensitivity.isEnabled()
    assert panel._onion_form.labelForField(panel.difference_sensitivity).isEnabled()
    assert not panel.blend_current_weight.isEnabled()

    panel.onion_enabled.setChecked(False)
    assert not panel.onion_difference.isEnabled()
    assert not panel.difference_sensitivity.isEnabled()
    assert not panel.onion_alignment_grid.isEnabled()
    assert not panel._onion_form.labelForField(panel.onion_alignment_grid).isEnabled()

    panel.onion_enabled.setChecked(True)
    panel.onion_difference.setChecked(False)
    assert panel.previous_opacity.isEnabled()
    assert panel.next_count.isEnabled()

    panel.previous_count.setValue(0)
    assert not panel.previous_opacity.isEnabled()
    assert not panel.previous_color_button.isEnabled()
    assert not panel.onion_motion_vectors.isEnabled()
    assert panel.onion_auto_align.isEnabled()

    panel.next_count.setValue(0)
    assert not panel.next_opacity.isEnabled()
    assert not panel.next_color_button.isEnabled()
    assert not panel.onion_auto_align.isEnabled()

    window.close()
    app.setStyleSheet(previous_stylesheet)
    app.setPalette(previous_palette)


def test_tinted_onion_layer_uses_requested_opacity(app):
    view = LiveViewWidget()
    pixmap = QPixmap(8, 8)
    pixmap.fill(QColor("white"))

    tinted = view._tinted_pixmap(pixmap, QColor("red"), 0.4).toImage()

    assert tinted.pixelColor(0, 0).alpha() == 102
    view.close()
