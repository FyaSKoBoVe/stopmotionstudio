"""Main application window for StopMotion Studio."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMenu,
    QSplitter,
    QToolBar,
    QWidget,
)

from .camera_panel import CameraPanel
from .live_view import LiveViewWidget
from .project_panel import ProjectPanel
from .timeline import TimelineWidget


class MainWindow(QMainWindow):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("StopMotion Studio")
        self.resize(1280, 800)
        self.setMinimumSize(900, 600)

        self._build_menu()
        self._build_toolbar()
        self._build_central_layout()
        self._build_status_bar()

    def _build_menu(self) -> None:
        menubar = self.menuBar()

        menus = {
            "File": ["Nuovo progetto", "Apri progetto…", "Salva", "Salva con nome…", None, "Esci"],
            "Modifica": ["Annulla", "Ripristina", None, "Taglia", "Copia", "Incolla", None, "Preferenze"],
            "Progetto": ["Proprietà del progetto", "Gestisci cartelle", None, "Chiudi progetto"],
            "Fotocamera": ["Rileva dispositivi", "Connetti", "Disconnetti", None, "Registra", "Live View"],
            "Animazione": ["Scatta", "Scatto a intervalli", "Annulla ultimo scatto", None, "Impostazioni acquisizione"],
            "Timeline": ["Fotogramma precedente", "Fotogramma successivo", None, "Elimina selezione", "Duplica selezione", "Zoom timeline"],
            "Audio": ["Importa audio", "Registra audio", "Gestisci tracce"],
            "Esporta": ["Esporta video…", "Esporta GIF…", "Esporta sequenza immagini…"],
            "Visualizza": ["Tema chiaro", "Tema scuro", None, "Schermo intero", "Ripristina layout"],
            "Aiuto": ["Guida", "Informazioni su StopMotion Studio"],
        }

        for menu_name, entries in menus.items():
            menu = menubar.addMenu(menu_name)
            for entry in entries:
                if entry is None:
                    menu.addSeparator()
                else:
                    action = menu.addAction(entry)
                    action.triggered.connect(lambda checked=False, text=entry: self._announce(text))

        # Initial shortcuts declared in this phase; actions remain placeholders.
        self.findChild(QWidget)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Strumenti principali", self)
        toolbar.setMovable(False)
        toolbar.setObjectName("mainToolbar")
        self.addToolBar(Qt.TopToolBarArea, toolbar)

        actions = [
            ("Nuovo", "Nuovo progetto"),
            ("Apri", "Apri progetto"),
            ("Salva", "Salva progetto"),
            ("Connetti", "Connetti fotocamera"),
            ("Scatta", "Scatta fotogramma"),
            ("Play", "Riproduci anteprima"),
        ]
        for label, message in actions:
            action = toolbar.addAction(label)
            action.triggered.connect(lambda checked=False, text=message: self._announce(text))

    def _build_central_layout(self) -> None:
        main_splitter = QSplitter(Qt.Horizontal)

        self.project_panel = ProjectPanel()
        self.project_panel.setMinimumWidth(190)
        self.project_panel.setMaximumWidth(280)

        center_splitter = QSplitter(Qt.Vertical)
        live_view = LiveViewWidget()
        timeline = TimelineWidget()
        timeline.setMinimumHeight(150)
        timeline.setMaximumHeight(210)
        center_splitter.addWidget(live_view)
        center_splitter.addWidget(timeline)
        center_splitter.setSizes([520, 180])

        self.camera_panel = CameraPanel()
        self.camera_panel.setMinimumWidth(210)
        self.camera_panel.setMaximumWidth(300)

        main_splitter.addWidget(self.project_panel)
        main_splitter.addWidget(center_splitter)
        main_splitter.addWidget(self.camera_panel)
        main_splitter.setSizes([230, 760, 260])
        main_splitter.setChildrenCollapsible(False)

        self.setCentralWidget(main_splitter)

    def _build_status_bar(self) -> None:
        status = self.statusBar()
        status.showMessage("Pronto")
        status.addPermanentWidget(QLabel("0 fotogrammi  •  12 FPS  •  0.00 s"))

    def _announce(self, text: str) -> None:
        self.statusBar().showMessage(f"{text} — disponibile nelle prossime fasi", 4000)
