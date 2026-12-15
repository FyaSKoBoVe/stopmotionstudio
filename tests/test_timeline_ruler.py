import sys

from PySide6.QtWidgets import QApplication

from stopmotionstudio.ui.timeline import TimelineRuler


def test_ruler_exposes_each_frames_start_time_and_duration():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    ruler = TimelineRuler()
    ruler.frame_boundaries = [0.0, 0.1, 0.35, 0.6]
    ruler.set_time(0.6, 0.35, 10)
    ruler.set_content_geometry(600, 0)

    assert ruler.frame_label(0) == "1 · 0.00s"
    assert ruler.frame_label(2) == "3 · 0.35s"
    assert ruler.frame_tooltip(1) == (
        "Fotogramma 2 · inizio 0.100 s · durata 0.250 s"
    )
    assert ruler.frame_index_at(200) == 1
    assert ruler.frame_index_at(600) is None

    ruler.close()


def test_ruler_frame_hit_testing_accounts_for_scroll_offset():
    app = QApplication.instance() or QApplication([sys.argv[0]])
    ruler = TimelineRuler()
    ruler.frame_boundaries = [0.0, 1.0, 2.0]
    ruler.set_time(2.0, 0.0, 1)
    ruler.set_content_geometry(200, 50)

    assert ruler.frame_index_at(25) == 0
    assert ruler.frame_index_at(75) == 1

    ruler.close()
