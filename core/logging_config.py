"""Central application logging configuration."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


def configure_logging(base_dir: Path | None = None) -> Path:
    base_dir = base_dir or Path.home() / ".stopmotionstudio"
    base_dir.mkdir(parents=True, exist_ok=True)
    log_path = base_dir / "stopmotionstudio.log"

    logger = logging.getLogger("stopmotionstudio")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not any(isinstance(handler, RotatingFileHandler) for handler in logger.handlers):
        handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return log_path
