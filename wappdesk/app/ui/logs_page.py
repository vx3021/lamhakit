"""Activity log page: filterable table view of the audit trail."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from app.db import Database
from app.i18n import tr
from app.ui.widgets import open_path


class LogsPage(QWidget):
    def __init__(self, db: Database, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.paths = paths

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)

        toolbar = QHBoxLayout()
        self.level_filter = QComboBox()
        self.level_filter.addItem(tr("all"))
        self.level_filter.addItem("INFO")
        self.level_filter.addItem("WARNING")
        self.level_filter.addItem("ERROR")
        self.level_filter.currentTextChanged.connect(lambda _t: self.refresh())
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("search"))
        self.search_edit.textChanged.connect(lambda _t: self.refresh())
        self.clear_btn = QPushButton()
        self.clear_btn.setObjectName("outlineDanger")
        self.clear_btn.clicked.connect(self._clear)
        self.open_btn = QPushButton()
        self.open_btn.clicked.connect(lambda: open_path(str(self.paths.logs)))
        toolbar.addWidget(self.level_filter)
        toolbar.addWidget(self.search_edit, 1)
        toolbar.addWidget(self.open_btn)
        toolbar.addWidget(self.clear_btn)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 4)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)
        self.refresh()

    def _clear(self) -> None:
        self.db.clear_activity()
        self.refresh()

    def refresh(self) -> None:
        level = self.level_filter.currentText()
        level = "" if level == tr("all") else level
        rows = self.db.activity(limit=500, level=level, search=self.search_edit.text().strip())
        headers = [tr("timestamp"), tr("level"), "Source", tr("message")]
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            values = [row["ts"], row["level"], row["source"], row["message"]]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if c == 1:
                    item.setForeground(Qt.GlobalColor.white)
                if c in (0, 1):
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, c, item)
        self.table.setColumnWidth(0, 150)
        self.table.setColumnWidth(1, 80)
        self.table.setColumnWidth(2, 110)

    def retranslate(self) -> None:
        self.title.setText(tr("logs_title"))
        self.clear_btn.setText(tr("clear_logs"))
        self.open_btn.setText(tr("open_folder"))
        self.search_edit.setPlaceholderText(tr("search"))
        self.refresh()
