"""Chiffrement et déchiffrement AES-256-GCM pour EZbackup."""

from __future__ import annotations

import logging
import os
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

from utils.exceptions import EncryptionError

logger = logging.getLogger("ezbackup.encryptor")

SALT_SIZE = 16
NONCE_SIZE = 12
KEY_SIZE = 32  # 256 bits
PBKDF2_ITERATIONS = 600_000
CHUNK_SIZE = 64 * 1024  # 64 KB


def _derive_key(password: str, salt: bytes) -> bytes:
    """Dérive une clé AES-256 à partir d'un mot de passe via PBKDF2HMAC.

    Args:
        password: Mot de passe utilisateur.
        salt: Sel aléatoire de 16 octets.

    Returns:
        Clé dérivée de 32 octets.
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=KEY_SIZE,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(password.encode("utf-8"))


def encrypt_file(source: Path, dest: Path, password: str) -> None:
    """Chiffre un fichier avec AES-256-GCM.

    Le fichier chiffré contient : ``[sel 16B][nonce 12B][données chiffrées]``.
    Le fichier source est lu et chiffré en un seul bloc (GCM ne supporte
    pas le streaming nativement pour le tag d'authentification).

    Args:
        source: Chemin du fichier source à chiffrer.
        dest: Chemin de destination du fichier chiffré.
        password: Mot de passe utilisateur (non stocké).

    Raises:
        FileNotFoundError: Si le fichier source n'existe pas.
        EncryptionError: Si le chiffrement échoue.
    """
    if not source.exists():
        raise FileNotFoundError(f"Fichier source introuvable : {source}")

    try:
        salt = os.urandom(SALT_SIZE)
        nonce = os.urandom(NONCE_SIZE)
        key = _derive_key(password, salt)
        aesgcm = AESGCM(key)

        plaintext = source.read_bytes()
        ciphertext = aesgcm.encrypt(nonce, plaintext, None)

        with open(dest, "wb") as f:
            f.write(salt)
            f.write(nonce)
            f.write(ciphertext)

        logger.info("Fichier chiffré : %s -> %s", source.name, dest.name)
    except FileNotFoundError:
        raise
    except Exception as e:
        logger.exception("Échec du chiffrement de %s", source.name)
        raise EncryptionError(f"Erreur de chiffrement : {e}") from e


def decrypt_file(source: Path, dest: Path, password: str) -> None:
    """Déchiffre un fichier chiffré avec AES-256-GCM.

    Lit le sel et le nonce préfixés dans le fichier, dérive la clé
    et déchiffre les données.

    Args:
        source: Chemin du fichier chiffré.
        dest: Chemin de destination du fichier déchiffré.
        password: Mot de passe utilisateur.

    Raises:
        FileNotFoundError: Si le fichier source n'existe pas.
        EncryptionError: Si le déchiffrement échoue (mauvais mot de passe
            ou données corrompues).
    """
    if not source.exists():
        raise FileNotFoundError(f"Fichier chiffré introuvable : {source}")

    try:
        raw = source.read_bytes()
        if len(raw) < SALT_SIZE + NONCE_SIZE:
            raise EncryptionError("Fichier chiffré trop court ou corrompu")

        salt = raw[:SALT_SIZE]
        nonce = raw[SALT_SIZE:SALT_SIZE + NONCE_SIZE]
        ciphertext = raw[SALT_SIZE + NONCE_SIZE:]

        key = _derive_key(password, salt)
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)

        dest.write_bytes(plaintext)
        logger.info("Fichier déchiffré : %s -> %s", source.name, dest.name)
    except FileNotFoundError:
        raise
    except EncryptionError:
        raise
    except Exception as e:
        logger.exception("Échec du déchiffrement de %s", source.name)
        raise EncryptionError(f"Erreur de déchiffrement : {e}") from e
