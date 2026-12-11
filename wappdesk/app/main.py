"""WAppDesk application entry point."""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.config import APP_VERSION, Paths, Settings
from app.db import Database
from app.i18n import is_rtl, set_language
from app.theme import apply_theme


def _setup_logging(paths: Paths) -> None:
    handler = logging.handlers.RotatingFileHandler(
        paths.log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.root.setLevel(logging.INFO)
    logging.root.addHandler(handler)


def main() -> int:
    from app.automation.engine import AutomationEngine
    from app.ui.main_window import MainWindow

    paths = Paths()
    _setup_logging(paths)
    logging.getLogger("wappdesk").info("Starting WAppDesk v%s", APP_VERSION)

    settings = Settings(paths)
    set_language(settings.get("language"))

    app = QApplication(sys.argv)
    app.setApplicationName("WAppDesk")
    app.setOrganizationName("WAppDesk")
    app.setLayoutDirection(Qt.RightToLeft if is_rtl() else Qt.LeftToLeft)
    apply_theme(app, settings.get("theme"))

    db = Database(paths.db)
    db.log("INFO", "app", f"WAppDesk v{APP_VERSION} started")

    engine = AutomationEngine(db, settings, paths)
    window = MainWindow(db, settings, engine, paths)
    engine.start()
    window.show()
    exit_code = app.exec()
    engine.shutdown()
    engine.wait(3000)
    db.log("INFO", "app", "WAppDesk stopped")
    db.close()
    return exit_code


if __name__ == "__main__":
    import logging.handlers
    sys.exit(main())
