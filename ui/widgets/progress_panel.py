"""Panneau d'exécution (étape 3) — Progression et journal de logs."""

from __future__ import annotations

import logging
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from utils.helpers import format_size, format_speed

logger = logging.getLogger("ezbackup.ui.progress_panel")


class ProgressPanel(QWidget):
    """Panneau d'affichage de la progression et du journal de logs."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._start_time: datetime | None = None
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Construit l'interface du panneau."""
        layout = QVBoxLayout(self)
        layout.setSpacing(16)

        # Titre
        title = QLabel("Sauvegarde en cours")
        title.setObjectName("title")
        layout.addWidget(title)

        # Progression
        progress_group = QGroupBox("Progression")
        progress_layout = QVBoxLayout(progress_group)

        self._progress_bar = QProgressBar()
        self._progress_bar.setMinimum(0)
        self._progress_bar.setMaximum(100)
        self._progress_bar.setValue(0)
        progress_layout.addWidget(self._progress_bar)

        stats_layout = QHBoxLayout()
        self._lbl_status = QLabel("En attente...")
        self._lbl_status.setObjectName("secondary")
        stats_layout.addWidget(self._lbl_status)

        stats_layout.addStretch()

        self._lbl_speed = QLabel("")
        self._lbl_speed.setObjectName("secondary")
        stats_layout.addWidget(self._lbl_speed)

        self._lbl_files = QLabel("")
        self._lbl_files.setObjectName("secondary")
        stats_layout.addWidget(self._lbl_files)

        progress_layout.addLayout(stats_layout)
        layout.addWidget(progress_group)

        # Journal des logs
        log_group = QGroupBox("Journal")
        log_layout = QVBoxLayout(log_group)

        self._log_view = QTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMinimumHeight(200)
        log_layout.addWidget(self._log_view)

        layout.addWidget(log_group)

        # Résultat final
        self._result_group = QGroupBox("Résultat")
        result_layout = QVBoxLayout(self._result_group)
        self._lbl_result = QLabel("")
        self._lbl_result.setWordWrap(True)
        result_layout.addWidget(self._lbl_result)
        self._result_group.setVisible(False)
        layout.addWidget(self._result_group)

        # Bouton nouvelle sauvegarde
        self._btn_new = QPushButton("Nouvelle sauvegarde")
        self._btn_new.setVisible(False)
        layout.addWidget(self._btn_new, alignment=Qt.AlignmentFlag.AlignRight)

        layout.addStretch()

    def reset(self) -> None:
        """Réinitialise le panneau pour une nouvelle sauvegarde."""
        self._progress_bar.setValue(0)
        self._lbl_status.setText("En attente...")
        self._lbl_speed.setText("")
        self._lbl_files.setText("")
        self._log_view.clear()
        self._result_group.setVisible(False)
        self._btn_new.setVisible(False)
        self._start_time = None

    def start(self) -> None:
        """Démarre le suivi de la progression."""
        self._start_time = datetime.now()
        self._lbl_status.setText("Sauvegarde en cours...")

    def update_progress(self, current: int, total: int) -> None:
        """Met à jour la barre de progression.

        Args:
            current: Nombre de fichiers traités.
            total: Nombre total de fichiers.
        """
        if total > 0:
            percent = int((current / total) * 100)
            self._progress_bar.setValue(percent)
            self._lbl_files.setText(f"{current} / {total} fichiers")

    def update_speed(self, bytes_per_second: float) -> None:
        """Met à jour l'affichage de la vitesse de transfert.

        Args:
            bytes_per_second: Vitesse en octets par seconde.
        """
        self._lbl_speed.setText(format_speed(bytes_per_second))

    def append_log(self, message: str) -> None:
        """Ajoute un message au journal de logs.

        Args:
            message: Message à afficher.
        """
        self._log_view.append(message)
        # Auto-scroll vers le bas
        scrollbar = self._log_view.verticalScrollBar()
        if scrollbar is not None:
            scrollbar.setValue(scrollbar.maximum())

    def finish_success(self, archive_paths: list[str]) -> None:
        """Affiche le résultat en cas de succès.

        Args:
            archive_paths: Liste des chemins des archives créées.
        """
        self._progress_bar.setValue(100)
        self._lbl_status.setText("Terminé")

        duration = ""
        if self._start_time is not None:
            elapsed = (datetime.now() - self._start_time).total_seconds()
            minutes = int(elapsed // 60)
            seconds = int(elapsed % 60)
            duration = f"\nDurée : {minutes}m {seconds}s"

        paths_text = "\n".join(f"  - {p}" for p in archive_paths)
        self._lbl_result.setText(
            f"Sauvegarde terminée avec succès !{duration}\n\n"
            f"Archives créées :\n{paths_text}"
        )
        self._lbl_result.setObjectName("success")
        self._result_group.setVisible(True)
        self._btn_new.setVisible(True)

    def finish_error(self, error_message: str) -> None:
        """Affiche le résultat en cas d'erreur.

        Args:
            error_message: Message d'erreur à afficher.
        """
        self._lbl_status.setText("Erreur")
        self._lbl_result.setText(f"La sauvegarde a échoué :\n{error_message}")
        self._lbl_result.setObjectName("error")
        self._result_group.setVisible(True)
        self._btn_new.setVisible(True)

    @property
    def btn_new_backup(self) -> QPushButton:
        """Bouton « Nouvelle sauvegarde » pour le branchement de signaux.

        Returns:
            Le QPushButton de nouvelle sauvegarde.
        """
        return self._btn_new
