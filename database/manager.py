"""Gestionnaire de base de données SQLite pour EZbackup."""

from __future__ import annotations

import logging
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from utils.exceptions import DatabaseError

logger = logging.getLogger("ezbackup.database")

SCHEMA_SQL = """\
CREATE TABLE IF NOT EXISTS backups (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT    NOT NULL,
    date        TEXT    NOT NULL,
    archive_path TEXT   NOT NULL,
    is_encrypted INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS file_index (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    backup_id  INTEGER NOT NULL,
    rel_path   TEXT    NOT NULL,
    sha256     TEXT    NOT NULL,
    size       INTEGER NOT NULL,
    mtime      REAL    NOT NULL,
    FOREIGN KEY (backup_id) REFERENCES backups(id)
);
"""


@dataclass
class BackupRecord:
    """Enregistrement d'une sauvegarde."""

    id: int
    name: str
    date: str
    archive_path: str
    is_encrypted: bool


@dataclass
class FileRecord:
    """Enregistrement d'un fichier indexé."""

    id: int
    backup_id: int
    rel_path: str
    sha256: str
    size: int
    mtime: float


class DatabaseManager:
    """Gestionnaire thread-safe de la base de données SQLite.

    Args:
        db_path: Chemin vers le fichier de base de données.
    """

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path
        self._lock = threading.Lock()
        self._connection = sqlite3.connect(
            str(db_path), check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        """Initialise le schéma de la base de données."""
        try:
            with self._lock, self._connection:
                self._connection.executescript(SCHEMA_SQL)
        except sqlite3.Error as e:
            logger.exception("Échec de l'initialisation du schéma")
            raise DatabaseError(f"Impossible d'initialiser la base de données : {e}") from e

    def save_backup_record(
        self,
        name: str,
        archive_path: str,
        is_encrypted: bool,
        file_records: list[tuple[str, str, int, float]],
    ) -> int:
        """Enregistre une sauvegarde et son index de fichiers.

        Args:
            name: Nom de la sauvegarde.
            archive_path: Chemin de l'archive générée.
            is_encrypted: Indique si l'archive est chiffrée.
            file_records: Liste de tuples (rel_path, sha256, size, mtime).

        Returns:
            L'identifiant de la sauvegarde créée.

        Raises:
            DatabaseError: En cas d'erreur SQL.
        """
        date_str = datetime.now().isoformat()
        try:
            with self._lock, self._connection:
                cursor = self._connection.execute(
                    "INSERT INTO backups (name, date, archive_path, is_encrypted) "
                    "VALUES (?, ?, ?, ?)",
                    (name, date_str, archive_path, int(is_encrypted)),
                )
                backup_id = cursor.lastrowid
                if backup_id is None:
                    raise DatabaseError("Impossible de récupérer l'ID de la sauvegarde")
                self._connection.executemany(
                    "INSERT INTO file_index (backup_id, rel_path, sha256, size, mtime) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [(backup_id, rp, h, s, m) for rp, h, s, m in file_records],
                )
        except sqlite3.Error as e:
            logger.exception("Échec de l'enregistrement de la sauvegarde")
            raise DatabaseError(f"Erreur lors de l'enregistrement : {e}") from e
        else:
            logger.info("Sauvegarde '%s' enregistrée (id=%d)", name, backup_id)
            return backup_id

    def get_last_backup(self) -> BackupRecord | None:
        """Retourne la dernière sauvegarde enregistrée.

        Returns:
            Le dernier ``BackupRecord`` ou ``None`` si aucune sauvegarde.

        Raises:
            DatabaseError: En cas d'erreur SQL.
        """
        try:
            with self._lock:
                row = self._connection.execute(
                    "SELECT * FROM backups ORDER BY id DESC LIMIT 1"
                ).fetchone()
        except sqlite3.Error as e:
            logger.exception("Échec de la lecture de la dernière sauvegarde")
            raise DatabaseError(str(e)) from e
        if row is None:
            return None
        return BackupRecord(
            id=row["id"],
            name=row["name"],
            date=row["date"],
            archive_path=row["archive_path"],
            is_encrypted=bool(row["is_encrypted"]),
        )

    def get_file_index(self, backup_id: int) -> list[FileRecord]:
        """Retourne l'index des fichiers d'une sauvegarde.

        Args:
            backup_id: Identifiant de la sauvegarde.

        Returns:
            Liste des ``FileRecord`` associés.

        Raises:
            DatabaseError: En cas d'erreur SQL.
        """
        try:
            with self._lock:
                rows = self._connection.execute(
                    "SELECT * FROM file_index WHERE backup_id = ?",
                    (backup_id,),
                ).fetchall()
        except sqlite3.Error as e:
            logger.exception("Échec de la lecture de l'index fichiers")
            raise DatabaseError(str(e)) from e
        return [
            FileRecord(
                id=r["id"],
                backup_id=r["backup_id"],
                rel_path=r["rel_path"],
                sha256=r["sha256"],
                size=r["size"],
                mtime=r["mtime"],
            )
            for r in rows
        ]

    def list_backups(self) -> list[BackupRecord]:
        """Liste toutes les sauvegardes enregistrées.

        Returns:
            Liste de ``BackupRecord`` triée par date décroissante.

        Raises:
            DatabaseError: En cas d'erreur SQL.
        """
        try:
            with self._lock:
                rows = self._connection.execute(
                    "SELECT * FROM backups ORDER BY id DESC"
                ).fetchall()
        except sqlite3.Error as e:
            logger.exception("Échec du listing des sauvegardes")
            raise DatabaseError(str(e)) from e
        return [
            BackupRecord(
                id=r["id"],
                name=r["name"],
                date=r["date"],
                archive_path=r["archive_path"],
                is_encrypted=bool(r["is_encrypted"]),
            )
            for r in rows
        ]

    def close(self) -> None:
        """Ferme la connexion à la base de données."""
        with self._lock:
            self._connection.close()
