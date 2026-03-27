"""Fonctions utilitaires pour EZbackup."""

from __future__ import annotations

import locale
from datetime import datetime


def format_size(size_bytes: int) -> str:
    """Formate une taille en bytes vers une chaîne lisible.

    Args:
        size_bytes: Taille en octets.

    Returns:
        Chaîne formatée (ex : ``1.23 GB``, ``456 KB``).
    """
    if size_bytes < 0:
        return "0 B"

    units = ("B", "KB", "MB", "GB", "TB")
    size = float(size_bytes)
    for unit in units[:-1]:
        if abs(size) < 1024.0:
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} {unit}"
        size /= 1024.0
    return f"{size:.2f} {units[-1]}"


def format_date(dt: datetime | None = None) -> str:
    """Formate une date pour l'affichage.

    Args:
        dt: Date à formater. Utilise ``datetime.now()`` si ``None``.

    Returns:
        Chaîne formatée ``YYYY-MM-DD HH:MM:SS``.
    """
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def get_month_name(dt: datetime | None = None) -> str:
    """Retourne le nom du mois en français pour le nommage des archives.

    Args:
        dt: Date dont on veut le mois. Utilise ``datetime.now()`` si ``None``.

    Returns:
        Nom du mois (ex : ``Janvier``, ``Février``).
    """
    if dt is None:
        dt = datetime.now()
    months = [
        "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
        "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
    ]
    return months[dt.month - 1]


def default_archive_name(dt: datetime | None = None) -> str:
    """Génère le nom d'archive par défaut ``Sauvegarde_[Mois]_[Année]``.

    Args:
        dt: Date de référence. Utilise ``datetime.now()`` si ``None``.

    Returns:
        Nom d'archive (ex : ``Sauvegarde_Janvier_2025``).
    """
    if dt is None:
        dt = datetime.now()
    return f"Sauvegarde_{get_month_name(dt)}_{dt.year}"


def format_speed(bytes_per_second: float) -> str:
    """Formate une vitesse de transfert.

    Args:
        bytes_per_second: Vitesse en octets par seconde.

    Returns:
        Chaîne formatée (ex : ``12.34 MB/s``).
    """
    return f"{format_size(int(bytes_per_second))}/s"
