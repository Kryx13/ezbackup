"""Fenêtre principale EZbackup avec workflow en 3 étapes."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.archiver import ArchiveFormat, create_archive
from core.preflight import check_destinations
from core.scanner import ScanResult, incremental_scan, scan_directory
from database.manager import DatabaseManager
from ui.widgets.options_panel import OptionsPanel
from ui.widgets.progress_panel import ProgressPanel
from ui.widgets.scan_panel import ScanPanel
from utils.exceptions import EZbackupError
from utils.helpers import format_size

logger = logging.getLogger("ezbackup.ui.main_window")

DB_PATH = Path("ezbackup_data.sqlite")


class ScanWorker(QObject):
    """Worker pour exécuter le scan dans un QThread.

    Signals:
        finished: Émis avec le ``ScanResult`` à la fin du scan.
        error: Émis avec le message d'erreur en cas d'échec.
    """

    finished = Signal(ScanResult)
    error = Signal(str)

    def __init__(self, sources: list[Path], db: DatabaseManager) -> None:
        super().__init__()
        self._sources = sources
        self._db = db

    @Slot()
    def run(self) -> None:
        """Exécute le scan incrémentiel."""
        try:
            result = incremental_scan(self._sources, self._db)
            self.finished.emit(result)
        except Exception as e:
            logger.exception("Erreur dans le worker de scan")
            self.error.emit(str(e))


class BackupWorker(QObject):
    """Worker pour exécuter la sauvegarde dans un QThread.

    Signals:
        progress_updated: Émis avec (fichiers_traités, total).
        log_message: Émis avec un message de log.
        finished: Émis avec la liste des chemins d'archives créées.
        error: Émis avec le message d'erreur en cas d'échec.
    """

    progress_updated = Signal(int, int)
    log_message = Signal(str)
    finished = Signal(list)
    error = Signal(str)

    def __init__(
        self,
        scan_result: ScanResult,
        options: dict[str, object],
        db: DatabaseManager,
    ) -> None:
        super().__init__()
        self._scan_result = scan_result
        self._options = options
        self._db = db

    @Slot()
    def run(self) -> None:
        """Exécute la sauvegarde complète."""
        try:
            destinations: list[Path] = self._options["destinations"]  # type: ignore[assignment]
            archive_format: ArchiveFormat = self._options["format"]  # type: ignore[assignment]
            name: str | None = self._options["name"]  # type: ignore[assignment]
            encrypt: bool = self._options["encrypt"]  # type: ignore[assignment]
            password: str | None = self._options["password"]  # type: ignore[assignment]

            from core.scanner import FileStatus

            files_to_backup = [
                f for f in self._scan_result.files
                if f.status != FileStatus.UNCHANGED
            ]

            if not files_to_backup:
                self.log_message.emit("Aucun fichier à sauvegarder (tout est à jour)")
                self.finished.emit([])
                return

            # Vérification espace disque
            self.log_message.emit("Vérification de l'espace disque...")
            total_size = sum(f.size for f in files_to_backup)
            try:
                check_destinations(total_size, destinations)
                self.log_message.emit(
                    f"Espace suffisant ({format_size(total_size)} requis)"
                )
            except EZbackupError as e:
                self.error.emit(str(e))
                return

            # Création de l'archive
            self.log_message.emit(
                f"Création de l'archive ({len(files_to_backup)} fichiers)..."
            )

            def on_progress(current: int, total: int) -> None:
                self.progress_updated.emit(current, total)

            archive_paths = create_archive(
                files=files_to_backup,
                destinations=destinations,
                archive_format=archive_format,
                name=name,
                encrypt=encrypt,
                password=password,
                on_progress=on_progress,
            )

            # Enregistrement en base
            self.log_message.emit("Enregistrement dans la base de données...")
            archive_name = name or "sauvegarde"
            file_records = [
                (f.rel_path, f.sha256, f.size, f.mtime)
                for f in self._scan_result.files
                if f.status != FileStatus.UNCHANGED
            ]
            self._db.save_backup_record(
                name=archive_name,
                archive_path=str(archive_paths[0]) if archive_paths else "",
                is_encrypted=encrypt,
                file_records=file_records,
            )

            self.log_message.emit("Sauvegarde terminée !")
            self.finished.emit([str(p) for p in archive_paths])

        except Exception as e:
            logger.exception("Erreur dans le worker de sauvegarde")
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    """Fenêtre principale de l'application EZbackup.

    Workflow en 3 étapes via QStackedWidget :
    1. Scan — Sélection des sources et lancement du scan.
    2. Options — Configuration de la sauvegarde.
    3. Exécution — Barre de progression et journal de logs.
    """

    def __init__(self) -> None:
        super().__init__()
        self._db = DatabaseManager(DB_PATH)
        self._scan_result: ScanResult | None = None
        self._scan_thread: QThread | None = None
        self._backup_thread: QThread | None = None
        self._setup_ui()
        self._apply_theme()

    def _setup_ui(self) -> None:
        """Construit l'interface principale."""
        self.setWindowTitle("EZbackup")
        self.setMinimumSize(800, 600)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Barre d'en-tête
        header = QWidget()
        header.setStyleSheet("background-color: #27273a; padding: 12px 20px;")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(20, 12, 20, 12)

        app_title = QLabel("EZbackup")
        app_title.setStyleSheet(
            "font-size: 18px; font-weight: bold; color: #7c3aed; "
            "background-color: transparent;"
        )
        header_layout.addWidget(app_title)

        self._lbl_step = QLabel("Étape 1/3 — Scan")
        self._lbl_step.setStyleSheet(
            "color: #94a3b8; background-color: transparent;"
        )
        header_layout.addStretch()
        header_layout.addWidget(self._lbl_step)

        main_layout.addWidget(header)

        # Conteneur principal avec marges
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(24, 24, 24, 24)

        # Stack des étapes
        self._stack = QStackedWidget()

        self._scan_panel = ScanPanel()
        self._scan_panel.scan_requested.connect(self._on_scan_requested)
        self._stack.addWidget(self._scan_panel)

        self._options_panel = OptionsPanel()
        self._options_panel.backup_requested.connect(self._on_backup_requested)
        self._stack.addWidget(self._options_panel)

        self._progress_panel = ProgressPanel()
        self._progress_panel.btn_new_backup.clicked.connect(self._on_new_backup)
        self._stack.addWidget(self._progress_panel)

        content_layout.addWidget(self._stack)

        # Navigation
        nav_layout = QHBoxLayout()
        self._btn_back = QPushButton("Retour")
        self._btn_back.setObjectName("secondary")
        self._btn_back.setVisible(False)
        self._btn_back.clicked.connect(self._on_back)
        nav_layout.addWidget(self._btn_back)

        nav_layout.addStretch()

        self._btn_next = QPushButton("Suivant")
        self._btn_next.setVisible(False)
        self._btn_next.clicked.connect(self._on_next)
        nav_layout.addWidget(self._btn_next)

        content_layout.addLayout(nav_layout)
        main_layout.addWidget(content)

    def _apply_theme(self) -> None:
        """Charge et applique le thème QSS dark."""
        qss_path = Path(__file__).parent / "styles" / "dark_theme.qss"
        if qss_path.exists():
            qss = qss_path.read_text(encoding="utf-8")
            self.setStyleSheet(qss)
        else:
            logger.warning("Fichier de thème introuvable : %s", qss_path)

    def _update_step_label(self) -> None:
        """Met à jour le label d'étape dans l'en-tête."""
        index = self._stack.currentIndex()
        labels = [
            "Étape 1/3 — Scan",
            "Étape 2/3 — Options",
            "Étape 3/3 — Exécution",
        ]
        self._lbl_step.setText(labels[index])

    def _on_scan_requested(self, sources: list[Path]) -> None:
        """Lance le scan dans un thread séparé.

        Args:
            sources: Liste des répertoires à scanner.
        """
        self._scan_thread = QThread()
        worker = ScanWorker(sources, self._db)
        worker.moveToThread(self._scan_thread)

        self._scan_thread.started.connect(worker.run)
        worker.finished.connect(self._on_scan_finished)
        worker.error.connect(self._on_scan_error)
        worker.finished.connect(self._scan_thread.quit)
        worker.error.connect(self._scan_thread.quit)

        # Prevent garbage collection
        self._scan_worker = worker
        self._scan_thread.start()

    def _on_scan_finished(self, result: ScanResult) -> None:
        """Traite le résultat du scan.

        Args:
            result: Résultat du scan.
        """
        self._scan_result = result
        self._scan_panel.update_scan_result(result)
        self._btn_next.setVisible(True)
        logger.info("Scan terminé : %d fichiers, %s", len(result.files), format_size(result.total_size))

    def _on_scan_error(self, message: str) -> None:
        """Traite une erreur de scan.

        Args:
            message: Message d'erreur.
        """
        from PySide6.QtWidgets import QMessageBox

        logger.error("Erreur de scan : %s", message)
        QMessageBox.critical(self, "Erreur de scan", message)
        self._scan_panel._btn_scan.setEnabled(True)
        self._scan_panel._btn_scan.setText("Scanner")

    def _on_backup_requested(self, options: dict[str, object]) -> None:
        """Lance la sauvegarde dans un thread séparé.

        Args:
            options: Dictionnaire des options de sauvegarde.
        """
        if self._scan_result is None:
            return

        self._stack.setCurrentIndex(2)
        self._update_step_label()
        self._btn_back.setVisible(False)
        self._btn_next.setVisible(False)

        self._progress_panel.reset()
        self._progress_panel.start()

        self._backup_thread = QThread()
        worker = BackupWorker(self._scan_result, options, self._db)
        worker.moveToThread(self._backup_thread)

        self._backup_thread.started.connect(worker.run)
        worker.progress_updated.connect(self._progress_panel.update_progress)
        worker.log_message.connect(self._progress_panel.append_log)
        worker.finished.connect(self._on_backup_finished)
        worker.error.connect(self._on_backup_error)
        worker.finished.connect(self._backup_thread.quit)
        worker.error.connect(self._backup_thread.quit)

        # Prevent garbage collection
        self._backup_worker = worker
        self._backup_thread.start()

    def _on_backup_finished(self, archive_paths: list[str]) -> None:
        """Traite la fin de la sauvegarde.

        Args:
            archive_paths: Chemins des archives créées.
        """
        self._progress_panel.finish_success(archive_paths)
        logger.info("Sauvegarde terminée : %d archive(s)", len(archive_paths))

    def _on_backup_error(self, message: str) -> None:
        """Traite une erreur de sauvegarde.

        Args:
            message: Message d'erreur.
        """
        self._progress_panel.finish_error(message)
        logger.error("Erreur de sauvegarde : %s", message)

    def _on_next(self) -> None:
        """Avance à l'étape suivante."""
        current = self._stack.currentIndex()
        if current < self._stack.count() - 1:
            self._stack.setCurrentIndex(current + 1)
            self._update_step_label()
            self._btn_back.setVisible(current + 1 > 0)
            if current + 1 == 2:
                self._btn_next.setVisible(False)

    def _on_back(self) -> None:
        """Retourne à l'étape précédente."""
        current = self._stack.currentIndex()
        if current > 0:
            self._stack.setCurrentIndex(current - 1)
            self._update_step_label()
            self._btn_back.setVisible(current - 1 > 0)
            self._btn_next.setVisible(True)

    def _on_new_backup(self) -> None:
        """Réinitialise pour une nouvelle sauvegarde."""
        self._scan_result = None
        self._stack.setCurrentIndex(0)
        self._update_step_label()
        self._btn_back.setVisible(False)
        self._btn_next.setVisible(False)
        self._progress_panel.reset()

    def closeEvent(self, event: object) -> None:
        """Ferme proprement les ressources.

        Args:
            event: Événement de fermeture.
        """
        self._db.close()
        super().closeEvent(event)  # type: ignore[arg-type]
