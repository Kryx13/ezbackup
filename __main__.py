"""Point d'entrée de l'application EZbackup (python -m ezbackup)."""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow
from utils.logger import setup_logger


def main() -> None:
    """Lance l'application EZbackup."""
    setup_logger()

    app = QApplication(sys.argv)
    app.setApplicationName("EZbackup")
    app.setApplicationVersion("1.0.0")

    window = MainWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
