# StopMotion Studio

Applicazione desktop Python per animazione Stop Motion.

## Requisiti

- Python 3.11 o superiore
- FFmpeg e FFprobe nel `PATH`
- PySide6, Pillow, OpenCV, NumPy
- SoundDevice e SoundFile per la registrazione audio
- gPhoto2 opzionale su Linux/macOS per fotocamere compatibili

## Avvio sviluppo

```bash
source .venv/bin/activate
python main.py
```

## Test

```bash
source .venv/bin/activate
QT_QPA_PLATFORM=offscreen python -m pytest -q
```

## Distribuzione

Installare PyInstaller:

```bash
python -m pip install pyinstaller
pyinstaller stopmotionstudio.spec
```

La cartella generata è `dist/StopMotionStudio/`.

FFmpeg non è incluso nel pacchetto PyInstaller: installarlo separatamente e renderlo disponibile nel `PATH`.

gPhoto2 è necessario solo per DSLR/mirrorless su Linux/macOS. Le funzionalità proprietarie Windows richiedono SDK ufficiali o strumenti ufficiali del produttore e devono essere dichiarati separatamente.

## Log

I log vengono salvati in `~/.stopmotionstudio/stopmotionstudio.log`.
