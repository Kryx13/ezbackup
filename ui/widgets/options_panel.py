"""Panneau des options (étape 2) — Configuration de la sauvegarde."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.archiver import ArchiveFormat
from utils.helpers import default_archive_name

logger = logging.getLogger("ezbackup.ui.options_panel")


class OptionsPanel(QWidget):
    """Panneau de configuration des options de sauvegarde.

    Signals:
        backup_requested: Émis avec les options sélectionnées lorsque
            l'utilisateur clique sur « Démarrer la sauvegarde ».
    """

    backup_requested = Signal(dict)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._destinations: list[Path] = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construit l'interface du panneau."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        # Titre
        title = QLabel("Options de sauvegarde")
        title.setObjectName("title")
        layout.addWidget(title)

        # Nom de l'archive
        name_group = QGroupBox("Nom de l'archive")
        name_layout = QVBoxLayout(name_group)
        self._txt_name = QLineEdit()
        self._txt_name.setPlaceholderText(default_archive_name())
        name_layout.addWidget(self._txt_name)
        layout.addWidget(name_group)

        # Format d'archive
        format_group = QGroupBox("Format")
        format_layout = QHBoxLayout(format_group)
        format_layout.addWidget(QLabel("Type d'archive :"))
        self._cmb_format = QComboBox()
        self._cmb_format.addItem("ZIP (.zip)", ArchiveFormat.ZIP.value)
        self._cmb_format.addItem("TAR.GZ (.tar.gz)", ArchiveFormat.TAR_GZ.value)
        format_layout.addWidget(self._cmb_format)
        format_layout.addStretch()
        layout.addWidget(format_group)

        # Chiffrement
        encrypt_group = QGroupBox("Chiffrement")
        encrypt_layout = QVBoxLayout(encrypt_group)
        self._chk_encrypt = QCheckBox("Activer le chiffrement AES-256-GCM")
        self._chk_encrypt.toggled.connect(self._on_encrypt_toggled)
        encrypt_layout.addWidget(self._chk_encrypt)

        password_layout = QHBoxLayout()
        password_layout.addWidget(QLabel("Mot de passe :"))
        self._txt_password = QLineEdit()
        self._txt_password.setEchoMode(QLineEdit.EchoMode.Password)
        self._txt_password.setEnabled(False)
        self._txt_password.setPlaceholderText("Entrez un mot de passe")
        password_layout.addWidget(self._txt_password)
        encrypt_layout.addLayout(password_layout)

        confirm_layout = QHBoxLayout()
        confirm_layout.addWidget(QLabel("Confirmer :"))
        self._txt_password_confirm = QLineEdit()
        self._txt_password_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self._txt_password_confirm.setEnabled(False)
        self._txt_password_confirm.setPlaceholderText("Confirmez le mot de passe")
        confirm_layout.addWidget(self._txt_password_confirm)
        encrypt_layout.addLayout(confirm_layout)

        layout.addWidget(encrypt_group)

        # Mode incrémental
        self._chk_incremental = QCheckBox("Mode incrémental (sauvegarder uniquement les modifications)")
        self._chk_incremental.setChecked(True)
        layout.addWidget(self._chk_incremental)

        # Destinations
        dest_group = QGroupBox("Destinations")
        dest_layout = QVBoxLayout(dest_group)

        self._dest_list = QListWidget()
        dest_layout.addWidget(self._dest_list)

        dest_buttons = QHBoxLayout()
        self._btn_add_dest = QPushButton("Ajouter une destination")
        self._btn_add_dest.setObjectName("secondary")
        self._btn_add_dest.clicked.connect(self._on_add_destination)
        dest_buttons.addWidget(self._btn_add_dest)

        self._btn_remove_dest = QPushButton("Retirer")
        self._btn_remove_dest.setObjectName("secondary")
        self._btn_remove_dest.clicked.connect(self._on_remove_destination)
        dest_buttons.addWidget(self._btn_remove_dest)
        dest_buttons.addStretch()
        dest_layout.addLayout(dest_buttons)
        layout.addWidget(dest_group)

        # Erreur
        self._lbl_error = QLabel("")
        self._lbl_error.setObjectName("error")
        self._lbl_error.setVisible(False)
        layout.addWidget(self._lbl_error)

        # Bouton démarrer
        self._btn_start = QPushButton("Démarrer la sauvegarde")
        self._btn_start.clicked.connect(self._on_start_clicked)
        layout.addWidget(self._btn_start, alignment=Qt.AlignmentFlag.AlignRight)

        layout.addStretch()

    def _on_encrypt_toggled(self, checked: bool) -> None:
        """Active ou désactive les champs mot de passe."""
        self._txt_password.setEnabled(checked)
        self._txt_password_confirm.setEnabled(checked)
        if not checked:
            self._txt_password.clear()
            self._txt_password_confirm.clear()

    def _on_add_destination(self) -> None:
        """Ouvre un dialogue pour ajouter une destination."""
        folder = QFileDialog.getExistingDirectory(
            self, "Sélectionner une destination"
        )
        if folder:
            path = Path(folder)
            if path not in self._destinations:
                self._destinations.append(path)
                self._dest_list.addItem(str(path))

    def _on_remove_destination(self) -> None:
        """Retire la destination sélectionnée."""
        current = self._dest_list.currentRow()
        if current >= 0:
            self._dest_list.takeItem(current)
            del self._destinations[current]

    def _validate(self) -> str | None:
        """Valide les options saisies.

        Returns:
            Message d'erreur ou ``None`` si valide.
        """
        if not self._destinations:
            return "Veuillez sélectionner au moins une destination"

        if self._chk_encrypt.isChecked():
            pwd = self._txt_password.text()
            confirm = self._txt_password_confirm.text()
            if not pwd:
                return "Veuillez entrer un mot de passe"
            if pwd != confirm:
                return "Les mots de passe ne correspondent pas"
            if len(pwd) < 8:
                return "Le mot de passe doit contenir au moins 8 caractères"

        return None

    def _on_start_clicked(self) -> None:
        """Valide les options et émet le signal backup_requested."""
        error = self._validate()
        if error is not None:
            self._lbl_error.setText(error)
            self._lbl_error.setVisible(True)
            return

        self._lbl_error.setVisible(False)

        name = self._txt_name.text().strip() or None
        fmt_value = self._cmb_format.currentData()
        archive_format = ArchiveFormat(fmt_value)

        options = {
            "name": name,
            "format": archive_format,
            "encrypt": self._chk_encrypt.isChecked(),
            "password": self._txt_password.text() if self._chk_encrypt.isChecked() else None,
            "incremental": self._chk_incremental.isChecked(),
            "destinations": list(self._destinations),
        }

        self.backup_requested.emit(options)

    def get_destinations(self) -> list[Path]:
        """Retourne la liste des destinations.

        Returns:
            Liste des chemins de destination.
        """
        return list(self._destinations)
