"""Vérification pré-sauvegarde : espace disque et poids total."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from utils.exceptions import InsufficientSpaceError
from utils.helpers import format_size

logger = logging.getLogger("ezbackup.preflight")


@dataclass
class PreflightReport:
    """Rapport de vérification pré-sauvegarde.

    Attributes:
        total_size: Poids total des fichiers à sauvegarder (octets).
        destinations: Dictionnaire destination → espace libre (octets).
        passed: ``True`` si toutes les destinations ont assez d'espace.
    """

    total_size: int
    destinations: dict[str, int]
    passed: bool


def check_destinations(
    total_size: int,
    destinations: list[Path],
    safety_margin: float = 1.1,
) -> PreflightReport:
    """Vérifie l'espace disque disponible sur chaque destination.

    Args:
        total_size: Poids total estimé des fichiers à sauvegarder (octets).
        destinations: Liste des chemins de destination.
        safety_margin: Multiplicateur de marge de sécurité (défaut : 1.1 = +10%).

    Returns:
        ``PreflightReport`` avec le résultat de la vérification.

    Raises:
        InsufficientSpaceError: Si au moins une destination n'a pas
            assez d'espace libre.
    """
    required = int(total_size * safety_margin)
    dest_space: dict[str, int] = {}
    failures: list[str] = []

    for dest in destinations:
        try:
            usage = shutil.disk_usage(str(dest))
            free = usage.free
            dest_space[str(dest)] = free
            if free < required:
                failures.append(
                    f"{dest} : {format_size(free)} disponibles, "
                    f"{format_size(required)} requis"
                )
        except OSError as e:
            logger.exception("Impossible de vérifier l'espace sur %s", dest)
            failures.append(f"{dest} : inaccessible ({e})")
            dest_space[str(dest)] = 0

    passed = len(failures) == 0
    report = PreflightReport(
        total_size=total_size,
        destinations=dest_space,
        passed=passed,
    )

    if not passed:
        msg = "Espace insuffisant :\n" + "\n".join(f"  - {f}" for f in failures)
        logger.error(msg)
        raise InsufficientSpaceError(msg)

    logger.info(
        "Vérification espace OK : %s requis",
        format_size(required),
    )
    return report
