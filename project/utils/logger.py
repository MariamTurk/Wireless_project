"""Logging helpers used by the SDR sensing application."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import LOG_DIR


def setup_logger(name: str = "pluto_spectrum", log_file: Path | None = None) -> logging.Logger:
    """Create a configured logger with console and rotating file handlers."""

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)

    log_path = log_file or (LOG_DIR / f"{name}.log")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    file_handler = RotatingFileHandler(log_path, maxBytes=2_000_000, backupCount=5, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger


class QtLogHandler(logging.Handler):
    """Logging handler that forwards formatted records to a Qt signal."""

    def __init__(self, signal: object) -> None:
        """Initialize the handler with a Qt signal-like object exposing ``emit``."""

        super().__init__()
        self.signal = signal
        self.setFormatter(logging.Formatter("%(asctime)s | %(levelname)-8s | %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        """Emit a formatted log record through the configured Qt signal."""

        message = self.format(record)
        emit = getattr(self.signal, "emit", None)
        if emit is not None:
            emit(message)
