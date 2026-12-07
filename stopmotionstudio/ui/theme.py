"""Modern application theme."""

from PySide6.QtGui import QColor, QPalette


def apply_modern_theme(app) -> None:
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor("#171a1f"))
    palette.setColor(QPalette.WindowText, QColor("#edf2f7"))
    palette.setColor(QPalette.Base, QColor("#101216"))
    palette.setColor(QPalette.AlternateBase, QColor("#1e2228"))
    palette.setColor(QPalette.ToolTipBase, QColor("#252a31"))
    palette.setColor(QPalette.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.Text, QColor("#edf2f7"))
    palette.setColor(QPalette.Button, QColor("#252a31"))
    palette.setColor(QPalette.ButtonText, QColor("#edf2f7"))
    palette.setColor(QPalette.BrightText, QColor("#ff8a65"))
    palette.setColor(QPalette.Highlight, QColor("#5b8def"))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.PlaceholderText, QColor("#8a929d"))
    app.setPalette(palette)

    app.setStyleSheet("""
        QToolBar { background: #1d2127; border: none; padding: 5px; spacing: 4px; }
        QToolButton { background: #252b33; border: 1px solid #303741; border-radius: 5px; padding: 7px 10px; }
        QToolButton:hover { background: #303746; }
        QMenuBar { background: #171a1f; border-bottom: 1px solid #2a2f36; }
        QMenuBar::item { padding: 7px 10px; }
        QMenuBar::item:selected { background: #303746; }
        QMenu { background: #20242a; border: 1px solid #343b45; }
        QMenu::item { padding: 6px 28px 6px 20px; }
        QMenu::item:selected { background: #3d69a8; }
        QGroupBox { font-weight: 600; border: 1px solid #343b45; border-radius: 6px; margin-top: 10px; padding: 10px 8px 8px; }
        QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 5px; }
        QPushButton { background: #2a3038; border: 1px solid #3a424d; border-radius: 5px; padding: 7px 11px; }
        QPushButton:hover { background: #353d48; }
        QPushButton#acquireButton { background: #3d69a8; border-color: #5b8def; font-weight: 700; }
        QPushButton#acquireButton:hover { background: #4a79bd; }
        QComboBox, QSpinBox, QDoubleSpinBox { background: #20242a; border: 1px solid #3a424d; border-radius: 4px; padding: 5px; min-height: 20px; }
        QSlider::groove:horizontal { height: 4px; background: #343b45; border-radius: 2px; }
        QSlider::handle:horizontal { width: 14px; margin: -5px 0; background: #6e9fee; border-radius: 7px; }
        QScrollArea { border: none; }
        QStatusBar { background: #171a1f; border-top: 1px solid #2a2f36; }
        QLabel#panelTitle { color: #aeb8c6; font-size: 11px; font-weight: 700; }
    """)
