"""Panneau de scan (étape 1) — Sélection des sources et lancement du scan."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.scanner import ScanResult, get_standard_folders
from utils.helpers import format_size

logger = logging.getLogger("ezbackup.ui.scan_panel")


class ScanPanel(QWidget):
    """Panneau de sélection des sources et de lancement du scan.

    Signals:
        scan_requested: Émis avec la liste des chemins sélectionnés
            lorsque l'utilisateur clique sur « Scanner ».
    """

    scan_requested = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._sources: list[Path] = []
        self._setup_ui()
        self._load_standard_folders()

    def _setup_ui(self) -> None:
        """Construit l'interface du panneau."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        # Titre
        title = QLabel("Sélection des sources")
        title.setObjectName("title")
        layout.addWidget(title)

        subtitle = QLabel("Choisissez les dossiers à sauvegarder")
        subtitle.setObjectName("subtitle")
        layout.addWidget(subtitle)

        # Liste des sources
        sources_group = QGroupBox("Dossiers sources")
        sources_layout = QVBoxLayout(sources_group)

        self._sources_list = QListWidget()
        sources_layout.addWidget(self._sources_list)

        buttons_layout = QHBoxLayout()
        self._btn_add_folder = QPushButton("Ajouter un dossier")
        self._btn_add_folder.setObjectName("secondary")
        self._btn_add_folder.clicked.connect(self._on_add_folder)
        buttons_layout.addWidget(self._btn_add_folder)

        self._btn_remove = QPushButton("Retirer")
        self._btn_remove.setObjectName("secondary")
        self._btn_remove.clicked.connect(self._on_remove_folder)
        buttons_layout.addWidget(self._btn_remove)

        self._btn_auto_detect = QPushButton("Détection auto")
        self._btn_auto_detect.setObjectName("secondary")
        self._btn_auto_detect.clicked.connect(self._load_standard_folders)
        buttons_layout.addWidget(self._btn_auto_detect)

        buttons_layout.addStretch()
        sources_layout.addLayout(buttons_layout)
        layout.addWidget(sources_group)

        # Résumé du scan
        self._summary_group = QGroupBox("Résumé du scan")
        summary_layout = QVBoxLayout(self._summary_group)
        self._lbl_summary = QLabel("Aucun scan effectué")
        self._lbl_summary.setObjectName("secondary")
        self._lbl_summary.setWordWrap(True)
        summary_layout.addWidget(self._lbl_summary)
        self._summary_group.setVisible(False)
        layout.addWidget(self._summary_group)

        # Bouton Scanner
        self._btn_scan = QPushButton("Scanner")
        self._btn_scan.clicked.connect(self._on_scan_clicked)
        layout.addWidget(self._btn_scan, alignment=Qt.AlignmentFlag.AlignRight)

        layout.addStretch()

    def _load_standard_folders(self) -> None:
        """Charge les dossiers utilisateur standards détectés."""
        self._sources_list.clear()
        self._sources = get_standard_folders()
        for folder in self._sources:
            item = QListWidgetItem(str(folder))
            self._sources_list.addItem(item)

    def _on_add_folder(self) -> None:
        """Ouvre un dialogue pour ajouter un dossier."""
        folder = QFileDialog.getExistingDirectory(
            self, "Sélectionner un dossier"
        )
        if folder:
            path = Path(folder)
            if path not in self._sources:
                self._sources.append(path)
                self._sources_list.addItem(str(path))

    def _on_remove_folder(self) -> None:
        """Retire le dossier sélectionné de la liste."""
        current = self._sources_list.currentRow()
        if current >= 0:
            self._sources_list.takeItem(current)
            del self._sources[current]

    def _on_scan_clicked(self) -> None:
        """Émet le signal scan_requested avec les sources sélectionnées."""
        if not self._sources:
            return
        self._btn_scan.setEnabled(False)
        self._btn_scan.setText("Scan en cours...")
        self.scan_requested.emit(self._sources)

    def update_scan_result(self, result: ScanResult) -> None:
        """Met à jour l'affichage avec le résultat du scan.

        Args:
            result: Résultat du scan à afficher.
        """
        self._btn_scan.setEnabled(True)
        self._btn_scan.setText("Scanner")

        summary = (
            f"Fichiers trouvés : {len(result.files)}\n"
            f"Taille totale : {format_size(result.total_size)}\n"
            f"Nouveaux : {result.new_count}  |  "
            f"Modifiés : {result.modified_count}  |  "
            f"Supprimés : {result.deleted_count}  |  "
            f"Inchangés : {result.unchanged_count}"
        )
        if result.error_count > 0:
            summary += f"\nErreurs : {result.error_count}"

        self._lbl_summary.setText(summary)
        self._lbl_summary.setObjectName("" if result.error_count == 0 else "warning")
        self._summary_group.setVisible(True)

    def get_sources(self) -> list[Path]:
        """Retourne la liste des sources sélectionnées.

        Returns:
            Liste des chemins sources.
        """
        return list(self._sources)
