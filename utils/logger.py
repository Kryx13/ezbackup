"""Configuration centralisée du logging pour EZbackup."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logger() -> logging.Logger:
    """Configure et retourne le logger racine EZbackup.

    Le logger utilise deux handlers :
    - StreamHandler pour la sortie console.
    - RotatingFileHandler pour le fichier ezbackup.log (5 MB max, 3 backups).

    Le niveau de log est configurable via la variable d'environnement
    ``EZBACKUP_LOG_LEVEL`` (défaut : INFO).

    Returns:
        Le logger racine ``ezbackup`` configuré.
    """
    logger = logging.getLogger("ezbackup")

    if logger.handlers:
        return logger

    level_name = os.environ.get("EZBACKUP_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    file_handler = RotatingFileHandler(
        "ezbackup.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    return logger
