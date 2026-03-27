"""Tests unitaires pour core/encryptor.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.encryptor import decrypt_file, encrypt_file
from utils.exceptions import EncryptionError


class TestEncryptDecrypt:
    """Tests pour le chiffrement et déchiffrement AES-256-GCM."""

    def test_encrypt_decrypt_roundtrip(self, tmp_path: Path) -> None:
        """Vérifie qu'un fichier chiffré puis déchiffré est identique."""
        source = tmp_path / "source.txt"
        encrypted = tmp_path / "source.txt.enc"
        decrypted = tmp_path / "decrypted.txt"
        password = "MonMotDePasse123!"

        source.write_text("Contenu secret à protéger", encoding="utf-8")

        encrypt_file(source, encrypted, password)
        assert encrypted.exists()
        assert encrypted.read_bytes() != source.read_bytes()

        decrypt_file(encrypted, decrypted, password)
        assert decrypted.read_text(encoding="utf-8") == "Contenu secret à protéger"

    def test_encrypt_binary_file(self, tmp_path: Path) -> None:
        """Vérifie le chiffrement d'un fichier binaire."""
        source = tmp_path / "binary.bin"
        encrypted = tmp_path / "binary.bin.enc"
        decrypted = tmp_path / "binary_dec.bin"
        password = "BinaryPassword42"

        data = bytes(range(256)) * 100
        source.write_bytes(data)

        encrypt_file(source, encrypted, password)
        decrypt_file(encrypted, decrypted, password)

        assert decrypted.read_bytes() == data

    def test_wrong_password_fails(self, tmp_path: Path) -> None:
        """Vérifie que le déchiffrement avec un mauvais mot de passe échoue."""
        source = tmp_path / "source.txt"
        encrypted = tmp_path / "source.txt.enc"
        decrypted = tmp_path / "decrypted.txt"

        source.write_text("données sensibles", encoding="utf-8")
        encrypt_file(source, encrypted, "correct_password")

        with pytest.raises(EncryptionError):
            decrypt_file(encrypted, decrypted, "wrong_password")

    def test_encrypt_nonexistent_source(self, tmp_path: Path) -> None:
        """Vérifie l'erreur pour un fichier source inexistant."""
        source = tmp_path / "nonexistent.txt"
        encrypted = tmp_path / "output.enc"

        with pytest.raises(FileNotFoundError):
            encrypt_file(source, encrypted, "password")

    def test_decrypt_nonexistent_source(self, tmp_path: Path) -> None:
        """Vérifie l'erreur pour un fichier chiffré inexistant."""
        source = tmp_path / "nonexistent.enc"
        decrypted = tmp_path / "output.txt"

        with pytest.raises(FileNotFoundError):
            decrypt_file(source, decrypted, "password")

    def test_decrypt_corrupted_file(self, tmp_path: Path) -> None:
        """Vérifie l'erreur pour un fichier chiffré corrompu."""
        source = tmp_path / "corrupted.enc"
        decrypted = tmp_path / "output.txt"

        source.write_bytes(b"not encrypted data at all, just garbage bytes here")

        with pytest.raises(EncryptionError):
            decrypt_file(source, decrypted, "password")

    def test_decrypt_too_short_file(self, tmp_path: Path) -> None:
        """Vérifie l'erreur pour un fichier trop court."""
        source = tmp_path / "short.enc"
        decrypted = tmp_path / "output.txt"

        source.write_bytes(b"short")

        with pytest.raises(EncryptionError):
            decrypt_file(source, decrypted, "password")

    def test_empty_file_roundtrip(self, tmp_path: Path) -> None:
        """Vérifie le chiffrement/déchiffrement d'un fichier vide."""
        source = tmp_path / "empty.txt"
        encrypted = tmp_path / "empty.enc"
        decrypted = tmp_path / "empty_dec.txt"
        password = "EmptyFilePassword"

        source.write_bytes(b"")

        encrypt_file(source, encrypted, password)
        decrypt_file(encrypted, decrypted, password)

        assert decrypted.read_bytes() == b""

    def test_different_passwords_different_output(self, tmp_path: Path) -> None:
        """Vérifie que des mots de passe différents produisent des sorties différentes."""
        source = tmp_path / "source.txt"
        enc1 = tmp_path / "enc1.enc"
        enc2 = tmp_path / "enc2.enc"

        source.write_text("same content", encoding="utf-8")

        encrypt_file(source, enc1, "password_one")
        encrypt_file(source, enc2, "password_two")

        # Le sel aléatoire garantit que les sorties sont différentes
        assert enc1.read_bytes() != enc2.read_bytes()
