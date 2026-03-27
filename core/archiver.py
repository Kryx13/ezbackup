"""Compression et archivage multi-destination pour EZbackup."""

from __future__ import annotations

import logging
import shutil
import tarfile
import tempfile
import threading
import zipfile
from collections.abc import Callable
from enum import Enum
from pathlib import Path

from core.encryptor import encrypt_file
from core.scanner import FileInfo, FileStatus
from utils.helpers import default_archive_name

logger = logging.getLogger("ezbackup.archiver")

CHUNK_SIZE = 64 * 1024  # 64 KB


class ArchiveFormat(Enum):
    """Format d'archive supporté."""

    ZIP = "zip"
    TAR_GZ = "tar.gz"


def _create_zip(
    files: list[FileInfo],
    output: Path,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Crée une archive ZIP.

    Args:
        files: Liste des fichiers à archiver.
        output: Chemin de l'archive de sortie.
        on_progress: Callback optionnel (fichiers_traités, total).
    """
    total = len(files)
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for i, finfo in enumerate(files):
            if finfo.status == FileStatus.DELETED:
                continue
            try:
                zf.write(finfo.path, finfo.rel_path)
            except OSError as e:
                logger.warning("Impossible d'archiver %s : %s", finfo.path, e)
            if on_progress is not None:
                on_progress(i + 1, total)


def _create_tar_gz(
    files: list[FileInfo],
    output: Path,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    """Crée une archive .tar.gz.

    Args:
        files: Liste des fichiers à archiver.
        output: Chemin de l'archive de sortie.
        on_progress: Callback optionnel (fichiers_traités, total).
    """
    total = len(files)
    with tarfile.open(output, "w:gz") as tf:
        for i, finfo in enumerate(files):
            if finfo.status == FileStatus.DELETED:
                continue
            try:
                tf.add(str(finfo.path), arcname=finfo.rel_path)
            except OSError as e:
                logger.warning("Impossible d'archiver %s : %s", finfo.path, e)
            if on_progress is not None:
                on_progress(i + 1, total)


def _copy_to_destination(source: Path, dest_dir: Path) -> None:
    """Copie une archive vers une destination.

    Args:
        source: Chemin de l'archive source.
        dest_dir: Répertoire de destination.
    """
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / source.name
    try:
        shutil.copy2(str(source), str(dest))
        logger.info("Archive copiée vers %s", dest)
    except OSError as e:
        logger.exception("Échec de la copie vers %s", dest)
        raise


def create_archive(
    files: list[FileInfo],
    destinations: list[Path],
    archive_format: ArchiveFormat = ArchiveFormat.ZIP,
    name: str | None = None,
    encrypt: bool = False,
    password: str | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> list[Path]:
    """Crée une archive et la distribue sur plusieurs destinations.

    Args:
        files: Liste des fichiers à archiver.
        destinations: Liste des répertoires de destination.
        archive_format: Format d'archive (ZIP ou TAR_GZ).
        name: Nom de l'archive (sans extension). Défaut : ``Sauvegarde_[Mois]_[Année]``.
        encrypt: Si ``True``, chiffre l'archive après compression.
        password: Mot de passe pour le chiffrement (requis si ``encrypt=True``).
        on_progress: Callback optionnel (fichiers_traités, total).

    Returns:
        Liste des chemins des archives créées sur chaque destination.

    Raises:
        ValueError: Si ``encrypt=True`` sans mot de passe.
    """
    if encrypt and not password:
        raise ValueError("Un mot de passe est requis pour le chiffrement")

    if name is None:
        name = default_archive_name()

    extension = ".zip" if archive_format == ArchiveFormat.ZIP else ".tar.gz"
    archive_name = name + extension

    # Filtrer les fichiers supprimés
    active_files = [f for f in files if f.status != FileStatus.DELETED]

    # Créer l'archive dans un répertoire temporaire
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        archive_path = tmp_path / archive_name

        logger.info("Création de l'archive %s (%d fichiers)", archive_name, len(active_files))

        if archive_format == ArchiveFormat.ZIP:
            _create_zip(active_files, archive_path, on_progress)
        else:
            _create_tar_gz(active_files, archive_path, on_progress)

        # Chiffrement optionnel
        if encrypt and password:
            encrypted_path = archive_path.with_suffix(archive_path.suffix + ".enc")
            encrypt_file(archive_path, encrypted_path, password)
            archive_path.unlink()
            archive_path = encrypted_path
            logger.info("Archive chiffrée : %s", archive_path.name)

        # Distribution multi-destination via threads
        output_paths: list[Path] = []
        errors: list[str] = []

        if len(destinations) == 1:
            _copy_to_destination(archive_path, destinations[0])
            output_paths.append(destinations[0] / archive_path.name)
        else:
            threads: list[threading.Thread] = []
            lock = threading.Lock()

            def _copy_worker(dest: Path) -> None:
                try:
                    _copy_to_destination(archive_path, dest)
                    with lock:
                        output_paths.append(dest / archive_path.name)
                except OSError as e:
                    with lock:
                        errors.append(f"{dest} : {e}")

            for dest in destinations:
                t = threading.Thread(target=_copy_worker, args=(dest,))
                threads.append(t)
                t.start()

            for t in threads:
                t.join()

            if errors:
                for err in errors:
                    logger.error("Erreur de copie : %s", err)

    logger.info("Archive distribuée sur %d destination(s)", len(output_paths))
    return output_paths
