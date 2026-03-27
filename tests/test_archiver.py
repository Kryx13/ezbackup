"""Tests unitaires pour core/archiver.py."""

from __future__ import annotations

import tarfile
import zipfile
from pathlib import Path

import pytest

from core.archiver import ArchiveFormat, create_archive
from core.scanner import FileInfo, FileStatus


def _make_file_infos(tmp_path: Path, count: int = 3) -> list[FileInfo]:
    """Crée des fichiers de test et retourne leurs FileInfo.

    Args:
        tmp_path: Répertoire temporaire.
        count: Nombre de fichiers à créer.

    Returns:
        Liste de FileInfo.
    """
    source = tmp_path / "source"
    source.mkdir(exist_ok=True)

    infos: list[FileInfo] = []
    for i in range(count):
        filepath = source / f"file_{i}.txt"
        filepath.write_text(f"contenu du fichier {i}", encoding="utf-8")
        stat = filepath.stat()
        infos.append(FileInfo(
            path=filepath,
            rel_path=f"file_{i}.txt",
            sha256=f"fakehash{i}",
            size=stat.st_size,
            mtime=stat.st_mtime,
            status=FileStatus.NEW,
        ))
    return infos


class TestCreateArchiveZip:
    """Tests pour la création d'archives ZIP."""

    def test_create_zip_archive(self, tmp_path: Path) -> None:
        """Vérifie la création d'une archive ZIP."""
        files = _make_file_infos(tmp_path)
        dest = tmp_path / "output"
        dest.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.ZIP,
            name="test_archive",
        )

        assert len(result) == 1
        archive_path = result[0]
        assert archive_path.exists()
        assert archive_path.suffix == ".zip"

        with zipfile.ZipFile(archive_path, "r") as zf:
            names = zf.namelist()
            assert len(names) == 3
            for i in range(3):
                assert f"file_{i}.txt" in names

    def test_zip_archive_default_name(self, tmp_path: Path) -> None:
        """Vérifie le nommage par défaut de l'archive."""
        files = _make_file_infos(tmp_path, count=1)
        dest = tmp_path / "output"
        dest.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.ZIP,
        )

        assert len(result) == 1
        assert "Sauvegarde_" in result[0].name

    def test_deleted_files_excluded(self, tmp_path: Path) -> None:
        """Vérifie que les fichiers supprimés ne sont pas archivés."""
        files = _make_file_infos(tmp_path, count=2)
        files.append(FileInfo(
            path=Path("deleted.txt"),
            rel_path="deleted.txt",
            sha256="delhash",
            size=0,
            mtime=0.0,
            status=FileStatus.DELETED,
        ))
        dest = tmp_path / "output"
        dest.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.ZIP,
            name="test_no_deleted",
        )

        with zipfile.ZipFile(result[0], "r") as zf:
            assert len(zf.namelist()) == 2


class TestCreateArchiveTarGz:
    """Tests pour la création d'archives TAR.GZ."""

    def test_create_tar_gz_archive(self, tmp_path: Path) -> None:
        """Vérifie la création d'une archive .tar.gz."""
        files = _make_file_infos(tmp_path)
        dest = tmp_path / "output"
        dest.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.TAR_GZ,
            name="test_archive",
        )

        assert len(result) == 1
        archive_path = result[0]
        assert archive_path.exists()
        assert archive_path.name.endswith(".tar.gz")

        with tarfile.open(archive_path, "r:gz") as tf:
            names = tf.getnames()
            assert len(names) == 3


class TestMultiDestination:
    """Tests pour la distribution multi-destination."""

    def test_multi_destination(self, tmp_path: Path) -> None:
        """Vérifie la copie vers plusieurs destinations."""
        files = _make_file_infos(tmp_path, count=1)
        dest1 = tmp_path / "dest1"
        dest2 = tmp_path / "dest2"
        dest1.mkdir()
        dest2.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest1, dest2],
            archive_format=ArchiveFormat.ZIP,
            name="multi_test",
        )

        assert len(result) == 2
        for path in result:
            assert path.exists()


class TestEncryptedArchive:
    """Tests pour les archives chiffrées."""

    def test_encrypt_requires_password(self) -> None:
        """Vérifie qu'un mot de passe est requis pour le chiffrement."""
        with pytest.raises(ValueError, match="mot de passe"):
            create_archive(
                files=[],
                destinations=[],
                encrypt=True,
                password=None,
            )

    def test_create_encrypted_archive(self, tmp_path: Path) -> None:
        """Vérifie la création d'une archive chiffrée."""
        files = _make_file_infos(tmp_path, count=1)
        dest = tmp_path / "output"
        dest.mkdir()

        result = create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.ZIP,
            name="encrypted_test",
            encrypt=True,
            password="TestPassword123!",
        )

        assert len(result) == 1
        assert result[0].name.endswith(".enc")


class TestProgressCallback:
    """Tests pour le callback de progression."""

    def test_progress_callback_called(self, tmp_path: Path) -> None:
        """Vérifie que le callback de progression est appelé."""
        files = _make_file_infos(tmp_path, count=3)
        dest = tmp_path / "output"
        dest.mkdir()

        progress_calls: list[tuple[int, int]] = []

        def on_progress(current: int, total: int) -> None:
            progress_calls.append((current, total))

        create_archive(
            files=files,
            destinations=[dest],
            archive_format=ArchiveFormat.ZIP,
            name="progress_test",
            on_progress=on_progress,
        )

        assert len(progress_calls) == 3
        assert progress_calls[-1][0] == 3
