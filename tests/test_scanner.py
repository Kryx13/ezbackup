"""Tests unitaires pour core/scanner.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.scanner import (
    FileStatus,
    ScanResult,
    hash_file,
    incremental_scan,
    scan_directory,
)
from database.manager import DatabaseManager


class TestHashFile:
    """Tests pour la fonction hash_file."""

    def test_hash_known_content(self, tmp_path: Path) -> None:
        """Vérifie le hash d'un fichier au contenu connu."""
        filepath = tmp_path / "test.txt"
        filepath.write_text("hello world", encoding="utf-8")
        result = hash_file(filepath)
        # SHA-256 de "hello world"
        assert result == "b94d27b9934d3e08a52e52d7da7dabfac484efe37a5380ee9088f7ace2efcde9"

    def test_hash_empty_file(self, tmp_path: Path) -> None:
        """Vérifie le hash d'un fichier vide."""
        filepath = tmp_path / "empty.txt"
        filepath.write_bytes(b"")
        result = hash_file(filepath)
        # SHA-256 de chaîne vide
        assert result == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

    def test_hash_binary_file(self, tmp_path: Path) -> None:
        """Vérifie le hash d'un fichier binaire."""
        filepath = tmp_path / "binary.bin"
        filepath.write_bytes(bytes(range(256)))
        result = hash_file(filepath)
        assert len(result) == 64  # SHA-256 hex digest

    def test_hash_nonexistent_file(self, tmp_path: Path) -> None:
        """Vérifie qu'une erreur est levée pour un fichier inexistant."""
        from utils.exceptions import ScanError

        filepath = tmp_path / "nonexistent.txt"
        with pytest.raises(ScanError):
            hash_file(filepath)

    def test_hash_large_file(self, tmp_path: Path) -> None:
        """Vérifie le hash d'un fichier dépassant la taille d'un chunk."""
        filepath = tmp_path / "large.bin"
        # 200 KB > 64 KB chunk size
        filepath.write_bytes(b"x" * (200 * 1024))
        result = hash_file(filepath)
        assert len(result) == 64


class TestScanDirectory:
    """Tests pour la fonction scan_directory."""

    def test_scan_empty_directory(self, tmp_path: Path) -> None:
        """Vérifie le scan d'un répertoire vide."""
        result = scan_directory(tmp_path)
        assert result == []

    def test_scan_with_files(self, tmp_path: Path) -> None:
        """Vérifie le scan d'un répertoire avec des fichiers."""
        (tmp_path / "file1.txt").write_text("content1", encoding="utf-8")
        (tmp_path / "file2.txt").write_text("content2", encoding="utf-8")
        result = scan_directory(tmp_path)
        assert len(result) == 2
        names = {f.rel_path for f in result}
        assert "file1.txt" in names
        assert "file2.txt" in names

    def test_scan_nested_directories(self, tmp_path: Path) -> None:
        """Vérifie le scan récursif des sous-répertoires."""
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "nested.txt").write_text("nested", encoding="utf-8")
        (tmp_path / "root.txt").write_text("root", encoding="utf-8")
        result = scan_directory(tmp_path)
        assert len(result) == 2

    def test_scan_file_info_fields(self, tmp_path: Path) -> None:
        """Vérifie que les champs de FileInfo sont correctement remplis."""
        filepath = tmp_path / "data.txt"
        filepath.write_text("test data", encoding="utf-8")
        result = scan_directory(tmp_path)
        assert len(result) == 1
        finfo = result[0]
        assert finfo.path == filepath
        assert finfo.rel_path == "data.txt"
        assert finfo.size > 0
        assert finfo.mtime > 0
        assert len(finfo.sha256) == 64
        assert finfo.status == FileStatus.NEW


class TestIncrementalScan:
    """Tests pour la logique incrémentielle."""

    def test_first_scan_all_new(self, tmp_path: Path) -> None:
        """Vérifie que le premier scan marque tout comme nouveau."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)

        source = tmp_path / "source"
        source.mkdir()
        (source / "file.txt").write_text("content", encoding="utf-8")

        result = incremental_scan([source], db)
        assert result.new_count == 1
        assert result.modified_count == 0
        assert result.deleted_count == 0
        db.close()

    def test_unchanged_files(self, tmp_path: Path) -> None:
        """Vérifie que les fichiers inchangés sont détectés."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)

        source = tmp_path / "source"
        source.mkdir()
        (source / "file.txt").write_text("content", encoding="utf-8")

        # Premier scan
        result1 = incremental_scan([source], db)
        # Enregistrer en base
        file_records = [
            (f.rel_path, f.sha256, f.size, f.mtime)
            for f in result1.files
        ]
        db.save_backup_record("test", "/tmp/test.zip", False, file_records)

        # Deuxième scan sans modification
        result2 = incremental_scan([source], db)
        assert result2.unchanged_count == 1
        assert result2.new_count == 0
        assert result2.modified_count == 0
        db.close()

    def test_modified_file_detected(self, tmp_path: Path) -> None:
        """Vérifie qu'un fichier modifié est détecté."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)

        source = tmp_path / "source"
        source.mkdir()
        filepath = source / "file.txt"
        filepath.write_text("original", encoding="utf-8")

        result1 = incremental_scan([source], db)
        file_records = [
            (f.rel_path, f.sha256, f.size, f.mtime)
            for f in result1.files
        ]
        db.save_backup_record("test", "/tmp/test.zip", False, file_records)

        # Modifier le fichier
        filepath.write_text("modified", encoding="utf-8")

        result2 = incremental_scan([source], db)
        assert result2.modified_count == 1
        db.close()

    def test_deleted_file_detected(self, tmp_path: Path) -> None:
        """Vérifie qu'un fichier supprimé est détecté."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)

        source = tmp_path / "source"
        source.mkdir()
        filepath = source / "file.txt"
        filepath.write_text("content", encoding="utf-8")

        result1 = incremental_scan([source], db)
        file_records = [
            (f.rel_path, f.sha256, f.size, f.mtime)
            for f in result1.files
        ]
        db.save_backup_record("test", "/tmp/test.zip", False, file_records)

        # Supprimer le fichier
        filepath.unlink()

        result2 = incremental_scan([source], db)
        assert result2.deleted_count == 1
        db.close()

    def test_nonexistent_source(self, tmp_path: Path) -> None:
        """Vérifie le comportement avec une source inexistante."""
        db_path = tmp_path / "test.sqlite"
        db = DatabaseManager(db_path)

        result = incremental_scan([tmp_path / "nonexistent"], db)
        assert result.error_count == 1
        db.close()
