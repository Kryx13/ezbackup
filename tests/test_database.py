"""Tests unitaires pour database/manager.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from database.manager import BackupRecord, DatabaseManager, FileRecord


class TestDatabaseManager:
    """Tests pour le gestionnaire de base de données."""

    def test_init_creates_schema(self, tmp_path: Path) -> None:
        """Vérifie que l'initialisation crée le schéma."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)
        assert db_path.exists()
        db.close()

    def test_save_and_get_backup(self, tmp_path: Path) -> None:
        """Vérifie l'enregistrement et la récupération d'une sauvegarde."""
        db = DatabaseManager(tmp_path / "test.sqlite")

        file_records = [
            ("documents/file1.txt", "abc123", 1024, 1700000000.0),
            ("documents/file2.txt", "def456", 2048, 1700000001.0),
        ]

        backup_id = db.save_backup_record(
            name="Test Backup",
            archive_path="/tmp/test.zip",
            is_encrypted=False,
            file_records=file_records,
        )

        assert backup_id > 0

        last = db.get_last_backup()
        assert last is not None
        assert last.name == "Test Backup"
        assert last.archive_path == "/tmp/test.zip"
        assert last.is_encrypted is False
        db.close()

    def test_get_last_backup_empty(self, tmp_path: Path) -> None:
        """Vérifie le retour None quand aucune sauvegarde n'existe."""
        db = DatabaseManager(tmp_path / "test.sqlite")
        result = db.get_last_backup()
        assert result is None
        db.close()

    def test_get_file_index(self, tmp_path: Path) -> None:
        """Vérifie la récupération de l'index des fichiers."""
        db = DatabaseManager(tmp_path / "test.sqlite")

        file_records = [
            ("path/a.txt", "hash_a", 100, 1000.0),
            ("path/b.txt", "hash_b", 200, 2000.0),
            ("path/c.txt", "hash_c", 300, 3000.0),
        ]

        backup_id = db.save_backup_record(
            name="Index Test",
            archive_path="/tmp/index.zip",
            is_encrypted=False,
            file_records=file_records,
        )

        index = db.get_file_index(backup_id)
        assert len(index) == 3
        paths = {r.rel_path for r in index}
        assert paths == {"path/a.txt", "path/b.txt", "path/c.txt"}

        for record in index:
            assert isinstance(record, FileRecord)
            assert record.backup_id == backup_id
        db.close()

    def test_list_backups(self, tmp_path: Path) -> None:
        """Vérifie le listing de toutes les sauvegardes."""
        db = DatabaseManager(tmp_path / "test.sqlite")

        db.save_backup_record("Backup 1", "/tmp/b1.zip", False, [])
        db.save_backup_record("Backup 2", "/tmp/b2.zip", True, [])
        db.save_backup_record("Backup 3", "/tmp/b3.zip", False, [])

        backups = db.list_backups()
        assert len(backups) == 3

        # Triée par ID décroissant
        assert backups[0].name == "Backup 3"
        assert backups[1].name == "Backup 2"
        assert backups[2].name == "Backup 1"

        assert backups[1].is_encrypted is True
        db.close()

    def test_list_backups_empty(self, tmp_path: Path) -> None:
        """Vérifie le listing vide."""
        db = DatabaseManager(tmp_path / "test.sqlite")
        backups = db.list_backups()
        assert backups == []
        db.close()

    def test_multiple_backups_correct_index(self, tmp_path: Path) -> None:
        """Vérifie que l'index fichiers est correct pour chaque sauvegarde."""
        db = DatabaseManager(tmp_path / "test.sqlite")

        id1 = db.save_backup_record(
            "B1", "/tmp/b1.zip", False,
            [("a.txt", "h1", 10, 1.0)],
        )
        id2 = db.save_backup_record(
            "B2", "/tmp/b2.zip", False,
            [("b.txt", "h2", 20, 2.0), ("c.txt", "h3", 30, 3.0)],
        )

        index1 = db.get_file_index(id1)
        index2 = db.get_file_index(id2)

        assert len(index1) == 1
        assert index1[0].rel_path == "a.txt"

        assert len(index2) == 2
        paths = {r.rel_path for r in index2}
        assert paths == {"b.txt", "c.txt"}
        db.close()

    def test_encrypted_flag(self, tmp_path: Path) -> None:
        """Vérifie le stockage correct du flag de chiffrement."""
        db = DatabaseManager(tmp_path / "test.sqlite")

        db.save_backup_record("Plain", "/tmp/p.zip", False, [])
        db.save_backup_record("Encrypted", "/tmp/e.zip", True, [])

        backups = db.list_backups()
        encrypted = [b for b in backups if b.name == "Encrypted"][0]
        plain = [b for b in backups if b.name == "Plain"][0]

        assert encrypted.is_encrypted is True
        assert plain.is_encrypted is False
        db.close()
