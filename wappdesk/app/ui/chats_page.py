"""Chat & Group Name Extractor page: sidebar scan, preview, save, reclassify, export."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from app import exporter
from app.db import Database
from app.i18n import tr
from app.ui.widgets import Toast, confirm_dialog

KIND_KEYS = {"group": "kind_group", "contact": "kind_contact", "unknown": "kind_unknown"}


class ChatsPage(QWidget):
    def __init__(self, db: Database, settings, engine, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.engine = engine
        self.paths = paths
        self._found: list[dict] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)
        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        actions = QHBoxLayout()
        self.extract_btn = QPushButton()
        self.extract_btn.setObjectName("accent")
        self.extract_btn.clicked.connect(self._extract)
        self.progress = QProgressBar()
        self.progress.setMaximumWidth(320)
        self.save_btn = QPushButton()
        self.save_btn.clicked.connect(self._save)
        self.export_btn = QPushButton()
        self.export_btn.clicked.connect(self._export)
        self.delete_btn = QPushButton()
        self.delete_btn.setObjectName("outlineDanger")
        self.delete_btn.clicked.connect(self._delete_selected)
        self.toggle_btn = QPushButton()
        self.toggle_btn.clicked.connect(self._toggle_kind)
        actions.addWidget(self.extract_btn)
        actions.addWidget(self.progress)
        actions.addStretch(1)
        actions.addWidget(self.save_btn)
        actions.addWidget(self.toggle_btn)
        actions.addWidget(self.export_btn)
        actions.addWidget(self.delete_btn)
        root.addLayout(actions)

        self.preview_label = QLabel()
        self.preview_label.setObjectName("h2")
        root.addWidget(self.preview_label)
        self.preview_table = QTableWidget(0, 2)
        self.preview_table.horizontalHeader().setStretchLastSection(True)
        self.preview_table.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self.preview_table, 1)

        filters = QHBoxLayout()
        self.kind_filter = QComboBox()
        self.kind_filter.addItem(tr("all"))
        self.kind_filter.addItem(tr("kind_group"))
        self.kind_filter.addItem(tr("kind_contact"))
        self.kind_filter.currentTextChanged.connect(lambda _t: self.refresh())
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("search"))
        self.search_edit.textChanged.connect(lambda _t: self.refresh())
        filters.addWidget(self.kind_filter)
        filters.addWidget(self.search_edit, 1)
        root.addLayout(filters)

        self.db_label = QLabel()
        self.db_label.setObjectName("h2")
        root.addWidget(self.db_label)
        self.db_table = QTableWidget(0, 3)
        self.db_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.db_table.horizontalHeader().setStretchLastSection(True)
        self.db_table.setEditTriggers(QTableWidget.NoEditTriggers)
        root.addWidget(self.db_table, 1)

        self.toast = Toast(self)
        self.refresh()

    def _extract(self) -> None:
        result = self.engine.submit({"kind": "extract_chats", "payload": {}})
        if result != "ok":
            self.toast.show_message(tr("engine_offline"))

    def on_extract_progress(self, info: dict) -> None:
        if info.get("phase") == "extract":
            self.progress.setMaximum(0)
            self.progress.setFormat(tr("scroll_progress", n=info.get("found", 0)))
        elif info.get("phase") == "idle":
            self.progress.setMaximum(100)
            self.progress.setValue(100)

    def on_extract_done(self, chats: list[dict]) -> None:
        self._found = chats
        self._fill_preview(chats)
        self.toast.show_message(tr("extraction_done", n=len(chats)))

    def _fill_preview(self, chats: list[dict]) -> None:
        self.preview_table.setColumnCount(2)
        self.preview_table.setHorizontalHeaderLabels([tr("name"), tr("col_kind")])
        self.preview_table.setRowCount(len(chats))
        for i, chat in enumerate(chats):
            self.preview_table.setItem(i, 0, QTableWidgetItem(chat["title"]))
            self.preview_table.setItem(
                i, 1, QTableWidgetItem(tr(KIND_KEYS.get(chat["kind"], "kind_unknown"))))
        self.preview_table.resizeColumnsToContents()

    def _save(self) -> None:
        if not self._found:
            self.toast.show_message(tr("no_data"))
            return
        for chat in self._found:
            self.db.upsert_chat(chat["title"], chat["kind"])
        self.db.log("INFO", "extractor", tr("saved_chats", n=len(self._found)))
        self.toast.show_message(tr("saved_chats", n=len(self._found)))
        self.refresh()

    def _db_rows(self) -> list:
        kind = ""
        text = self.kind_filter.currentText()
        if text == tr("kind_group"):
            kind = "group"
        elif text == tr("kind_contact"):
            kind = "contact"
        return self.db.chats(kind=kind, search=self.search_edit.text().strip())

    def _selected_ids(self, table: QTableWidget, rows: list) -> list[int]:
        sel = table.selectionModel().selectedRows()
        return [int(rows[idx.row()]["id"]) for idx in sel]

    def _toggle_kind(self) -> None:
        rows = self._db_rows()
        ids = self._selected_ids(self.db_table, rows)
        if not ids:
            self.toast.show_message(tr("no_selection"))
            return
        for cid in ids:
            row = next(r for r in rows if r["id"] == cid)
            new_kind = "contact" if row["kind"] == "group" else "group"
            self.db.set_chat_kind(cid, new_kind)
        self.refresh()

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, tr("export"), "", tr("xlsx_files"))
        if not path:
            return
        if not path.endswith(".xlsx"):
            path += ".xlsx"
        rows = self._db_rows()
        try:
            exporter.export_chats_xlsx(rows, path)
            self.toast.show_message(tr("export_done", path=path))
        except Exception as exc:
            self.toast.show_message(tr("export_failed", err=exc))

    def _delete_selected(self) -> None:
        rows = self._db_rows()
        ids = self._selected_ids(self.db_table, rows)
        if not ids:
            self.toast.show_message(tr("no_selection"))
            return
        if not confirm_dialog(self, tr("confirm"), tr("confirm_delete")):
            return
        self.db.delete_chats(ids)
        self.refresh()

    def refresh(self) -> None:
        rows = self._db_rows()
        self.db_table.setColumnCount(3)
        self.db_table.setHorizontalHeaderLabels(
            [tr("name"), tr("col_kind"), tr("first_seen")])
        self.db_table.setRowCount(len(rows))
        for i, chat in enumerate(rows):
            self.db_table.setItem(i, 0, QTableWidgetItem(chat["title"]))
            self.db_table.setItem(
                i, 1, QTableWidgetItem(tr(KIND_KEYS.get(chat["kind"], "kind_unknown"))))
            self.db_table.setItem(i, 2, QTableWidgetItem(chat["first_seen"]))
        self.db_table.resizeColumnsToContents()

    def retranslate(self) -> None:
        self.title.setText(tr("chats_title"))
        self.hint.setText(tr("extract_hint"))
        self.extract_btn.setText(tr("extract_chats"))
        self.save_btn.setText(tr("save_to_db"))
        self.export_btn.setText(tr("export"))
        self.delete_btn.setText(tr("delete"))
        self.toggle_btn.setText(tr("reclassify"))
        self.preview_label.setText(tr("preview_title"))
        self.db_label.setText(tr("saved_chats", n=""))
        current = self.kind_filter.currentText()
        self.kind_filter.blockSignals(True)
        self.kind_filter.clear()
        self.kind_filter.addItem(tr("all"))
        self.kind_filter.addItem(tr("kind_group"))
        self.kind_filter.addItem(tr("kind_contact"))
        self.kind_filter.setCurrentText(current if current else tr("all"))
        self.kind_filter.blockSignals(False)
        self.search_edit.setPlaceholderText(tr("search"))
        self.refresh()
