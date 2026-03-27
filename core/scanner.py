"""Scan récursif, hashing SHA-256 et logique incrémentielle."""

from __future__ import annotations

import hashlib
import logging
import platform
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from database.manager import DatabaseManager
from utils.exceptions import ScanError

logger = logging.getLogger("ezbackup.scanner")

CHUNK_SIZE = 64 * 1024  # 64 KB


class FileStatus(Enum):
    """Statut d'un fichier par rapport à la dernière sauvegarde."""

    NEW = "new"
    MODIFIED = "modified"
    DELETED = "deleted"
    UNCHANGED = "unchanged"


@dataclass
class FileInfo:
    """Informations sur un fichier scanné."""

    path: Path
    rel_path: str
    sha256: str
    size: int
    mtime: float
    status: FileStatus


@dataclass
class ScanResult:
    """Résultat d'un scan de fichiers."""

    files: list[FileInfo] = field(default_factory=list)
    total_size: int = 0
    new_count: int = 0
    modified_count: int = 0
    deleted_count: int = 0
    unchanged_count: int = 0
    error_count: int = 0
    errors: list[str] = field(default_factory=list)


def get_standard_folders() -> list[Path]:
    """Détecte les dossiers utilisateur standards de manière cross-platform.

    Returns:
        Liste des chemins vers Desktop, Documents, Downloads, Pictures,
        Music et Videos.
    """
    home = Path.home()
    folder_names = ["Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos"]

    if platform.system() == "Linux":
        # Sur Linux, tenter de lire les répertoires XDG
        xdg_config = home / ".config" / "user-dirs.dirs"
        xdg_map: dict[str, str] = {}
        if xdg_config.exists():
            try:
                text = xdg_config.read_text(encoding="utf-8")
                for line in text.splitlines():
                    line = line.strip()
                    if line.startswith("XDG_") and "=" in line:
                        key, val = line.split("=", 1)
                        val = val.strip('"').replace("$HOME", str(home))
                        xdg_map[key] = val
            except OSError:
                pass

        xdg_keys = {
            "Desktop": "XDG_DESKTOP_DIR",
            "Documents": "XDG_DOCUMENTS_DIR",
            "Downloads": "XDG_DOWNLOAD_DIR",
            "Pictures": "XDG_PICTURES_DIR",
            "Music": "XDG_MUSIC_DIR",
            "Videos": "XDG_VIDEOS_DIR",
        }
        folders = []
        for name in folder_names:
            xdg_key = xdg_keys.get(name, "")
            if xdg_key in xdg_map:
                folders.append(Path(xdg_map[xdg_key]))
            else:
                folders.append(home / name)
        return [f for f in folders if f.exists()]

    # Windows et macOS : dossiers directement sous home
    return [home / name for name in folder_names if (home / name).exists()]


def hash_file(filepath: Path) -> str:
    """Calcule le hash SHA-256 d'un fichier par blocs.

    Args:
        filepath: Chemin du fichier à hasher.

    Returns:
        Hash SHA-256 en hexadécimal.

    Raises:
        ScanError: Si le fichier ne peut pas être lu.
    """
    sha256 = hashlib.sha256()
    try:
        with open(filepath, "rb") as f:
            while True:
                chunk = f.read(CHUNK_SIZE)
                if not chunk:
                    break
                sha256.update(chunk)
    except OSError as e:
        logger.exception("Impossible de hasher le fichier : %s", filepath)
        raise ScanError(f"Erreur de lecture de {filepath} : {e}") from e
    return sha256.hexdigest()


def scan_directory(
    source: Path,
    base_path: Path | None = None,
) -> list[FileInfo]:
    """Scanne récursivement un répertoire et collecte les informations fichiers.

    Args:
        source: Répertoire racine à scanner.
        base_path: Chemin de base pour calculer les chemins relatifs.
            Si ``None``, utilise ``source``.

    Returns:
        Liste de ``FileInfo`` pour chaque fichier trouvé.
    """
    if base_path is None:
        base_path = source

    results: list[FileInfo] = []
    try:
        for entry in sorted(source.rglob("*")):
            if not entry.is_file():
                continue
            try:
                stat = entry.stat()
                file_hash = hash_file(entry)
                rel = str(entry.relative_to(base_path))
                results.append(FileInfo(
                    path=entry,
                    rel_path=rel,
                    sha256=file_hash,
                    size=stat.st_size,
                    mtime=stat.st_mtime,
                    status=FileStatus.NEW,
                ))
            except (OSError, ScanError) as e:
                logger.warning("Fichier ignoré (%s) : %s", entry, e)
    except OSError as e:
        logger.exception("Erreur lors du scan de %s", source)
        raise ScanError(f"Impossible de scanner {source} : {e}") from e
    return results


def incremental_scan(
    sources: list[Path],
    db: DatabaseManager,
) -> ScanResult:
    """Effectue un scan incrémentiel en comparant avec la dernière sauvegarde.

    Args:
        sources: Liste des répertoires à scanner.
        db: Instance du gestionnaire de base de données.

    Returns:
        ``ScanResult`` contenant les fichiers à sauvegarder et les statistiques.
    """
    result = ScanResult()

    # Récupérer l'index de la dernière sauvegarde
    last_backup = db.get_last_backup()
    previous_index: dict[str, str] = {}
    if last_backup is not None:
        for record in db.get_file_index(last_backup.id):
            previous_index[record.rel_path] = record.sha256

    seen_paths: set[str] = set()

    for source in sources:
        if not source.exists():
            msg = f"Répertoire source introuvable : {source}"
            logger.warning(msg)
            result.errors.append(msg)
            result.error_count += 1
            continue

        try:
            files = scan_directory(source)
        except ScanError as e:
            result.errors.append(str(e))
            result.error_count += 1
            continue

        for finfo in files:
            seen_paths.add(finfo.rel_path)
            old_hash = previous_index.get(finfo.rel_path)

            if old_hash is None:
                finfo.status = FileStatus.NEW
                result.new_count += 1
            elif old_hash != finfo.sha256:
                finfo.status = FileStatus.MODIFIED
                result.modified_count += 1
            else:
                finfo.status = FileStatus.UNCHANGED
                result.unchanged_count += 1

            result.files.append(finfo)
            result.total_size += finfo.size

    # Détecter les fichiers supprimés
    for rel_path, sha256 in previous_index.items():
        if rel_path not in seen_paths:
            result.files.append(FileInfo(
                path=Path(rel_path),
                rel_path=rel_path,
                sha256=sha256,
                size=0,
                mtime=0.0,
                status=FileStatus.DELETED,
            ))
            result.deleted_count += 1

    logger.info(
        "Scan terminé : %d nouveaux, %d modifiés, %d supprimés, %d inchangés",
        result.new_count,
        result.modified_count,
        result.deleted_count,
        result.unchanged_count,
    )
    return result
