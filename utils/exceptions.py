"""Exceptions métier pour EZbackup."""

from __future__ import annotations


class EZbackupError(Exception):
    """Exception de base pour toutes les erreurs EZbackup."""


class ScanError(EZbackupError):
    """Erreur survenue lors du scan des fichiers."""


class EncryptionError(EZbackupError):
    """Erreur survenue lors du chiffrement ou déchiffrement."""


class InsufficientSpaceError(EZbackupError):
    """Espace disque insuffisant sur la destination."""


class DatabaseError(EZbackupError):
    """Erreur survenue lors d'une opération sur la base de données."""
