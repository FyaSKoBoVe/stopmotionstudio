"""Application resources."""

from importlib.resources import files

from PySide6.QtGui import QIcon


def application_icon() -> QIcon:
    return QIcon(str(files(__name__).joinpath("app_icon.png")))
