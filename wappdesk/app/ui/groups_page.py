"""Group Center: universal link import, group records, dual-mode slow join engine, exports."""
from __future__ import annotations

from datetime import datetime

from PySide6.QtWidgets import (QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from app import exporter, importer
from app.db import Database
from app.i18n import tr
from app.ui.widgets import Toast, confirm_dialog, open_path

STATE_KEYS = {
    "Imported": "state_imported", "Queued": "state_queued", "Processing": "state_processing",
    "Joined": "state_joined", "WaitingApproval": "state_waiting", "Expired": "state_expired",
    "Failed": "state_failed", "Skipped": "state_skipped",
}


class GroupsPage(QWidget):
    def __init__(self, db: Database, settings, engine, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.engine = engine
        self.paths = paths
        self.rejected: list[dict] = []
        self._manual_queue: list[int] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)

        toolbar = QHBoxLayout()
        self.import_btn = QPushButton()
        self.import_btn.clicked.connect(self._import_links)
        self.export_rejected_btn = QPushButton()
        self.export_rejected_btn.clicked.connect(self._export_rejected)
        toolbar.addWidget(self.import_btn)
        toolbar.addWidget(self.export_rejected_btn)
        toolbar.addStretch(1)
        self.status_filter = QComboBox()
        self.status_filter.currentTextChanged.connect(lambda _t: self.refresh())
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("search"))
        self.search_edit.textChanged.connect(lambda _t: self.refresh())
        toolbar.addWidget(self.status_filter)
        toolbar.addWidget(self.search_edit, 1)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 8)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.queue_btn = QPushButton()
        self.queue_btn.clicked.connect(self._queue_selected)
        self.join_btn = QPushButton()
        self.join_btn.setObjectName("accent")
        self.join_btn.clicked.connect(self._start_auto_join)
        self.manual_btn = QPushButton()
        self.manual_btn.clicked.connect(self._start_manual_review)
        self.open_link_btn = QPushButton()
        self.open_link_btn.clicked.connect(self._open_link)
        self.export_xlsx_btn = QPushButton()
        self.export_xlsx_btn.clicked.connect(lambda: self._export("xlsx"))
        self.export_csv_btn = QPushButton()
        self.export_csv_btn.clicked.connect(lambda: self._export("csv"))
        self.delete_btn = QPushButton()
        self.delete_btn.setObjectName("outlineDanger")
        self.delete_btn.clicked.connect(self._delete_selected)
        for b in (self.queue_btn, self.join_btn, self.manual_btn, self.open_link_btn,
                  self.export_xlsx_btn, self.export_csv_btn, self.delete_btn):
            actions.addWidget(b)
        actions.addStretch(1)
        root.addLayout(actions)

        self.toast = Toast(self)
        self._fill_status_filter()
        self.refresh()

    def _fill_status_filter(self) -> None:
        self.status_filter.blockSignals(True)
        self.status_filter.clear()
        self.status_filter.addItem(tr("all"))
        for status in ("Imported", "Queued", "Processing", "Joined", "WaitingApproval",
                       "Expired", "Failed", "Skipped"):
            self.status_filter.addItem(tr(STATE_KEYS[status]))
        self.status_filter.blockSignals(False)

    def _status_from_label(self, label: str) -> str:
        for status, key in STATE_KEYS.items():
            if tr(key) == label:
                return status
        return ""

    def _selected_ids(self) -> list[int]:
        rows = self.table.selectionModel().selectedRows()
        ids = []
        all_rows = self.db.groups(status=self._status_from_label(self.status_filter.currentText()),
                                  search=self.search_edit.text().strip())
        for idx in rows:
            ids.append(int(all_rows[idx.row()]["id"]))
        return ids

    def _import_links(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, tr("import_links"), "",
                                                tr("select_invite_files"))
        if not files:
            return
        total_valid, total_dup, total_invalid = 0, 0, 0
        self.rejected = []
        for path in files:
            source = path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
            valid, rejected = importer.extract_invite_links(path)
            for record in valid:
                self.db.upsert_group(record["invite_url"], record["invite_code"], source)
            total_valid += len(valid)
            total_dup += sum(1 for r in rejected if r["reason"] == "duplicate")
            total_invalid += sum(1 for r in rejected if r["reason"] != "duplicate")
            self.rejected.extend(rejected)
        self.db.log("INFO", "groups",
                    tr("import_summary", valid=total_valid, dups=total_dup, invalid=total_invalid))
        self.toast.show_message(
            tr("import_summary", valid=total_valid, dups=total_dup, invalid=total_invalid), 5000)
        self.refresh()

    def _export_rejected(self) -> None:
        if not self.rejected:
            self.toast.show_message(tr("no_data"))
            return
        path = exporter.default_export_path(self.paths.exports, "rejected_links", "xlsx")
        try:
            exporter.export_rejected_xlsx(self.rejected, path)
            self.toast.show_message(tr("export_done", path=path))
        except Exception as exc:
            self.toast.show_message(tr("export_failed", err=exc))

    def _queue_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.toast.show_message(tr("no_selection"))
            return
        n = self.db.queue_groups(ids)
        self.db.log("INFO", "groups", f"{n} groups queued")
        self.refresh()

    def _start_auto_join(self) -> None:
        queued = self.db.queue_groups([r["id"] for r in self.db.groups()])
        queued = int(self.db.query_one("SELECT COUNT(*) c FROM groups WHERE status='Queued'")["c"])
        if not queued:
            self.toast.show_message(tr("join_queue_empty"))
            return
        result = self.engine.submit({"kind": "join_queue", "payload": {}})
        if result != "ok":
            self.toast.show_message(tr("engine_offline"))

    def _start_manual_review(self) -> None:
        queued = [r["id"] for r in self.db.groups(status="Queued")] or \
            [r["id"] for r in self.db.groups(status="Imported")]
        if not queued:
            self.toast.show_message(tr("join_queue_empty"))
            return
        self._manual_queue = queued
        for gid in self._manual_queue:
            self.db.update_group(gid, status="Queued")
        self._open_next_manual()

    def _open_next_manual(self) -> None:
        if not self._manual_queue:
            self.refresh()
            return
        gid = self._manual_queue[0]
        result = self.engine.submit({"kind": "open_invite", "payload": {"group_id": gid}})
        if result != "ok":
            self.toast.show_message(tr("engine_offline"))

    def on_manual_review(self, group_id: int, state: str, name: str, member_count: int) -> None:
        if not self._manual_queue:
            return
        if self._manual_queue[0] != group_id:
            return
        state_keys = {"Expired": "state_expired", "Joined": "state_joined",
                      "WaitingApproval": "state_waiting", "ReadyToJoin": "state_queued",
                      "Unknown": "state_unknown"}
        box = QMessageBox(self)
        box.setWindowTitle(tr("manual_review"))
        detected = tr(state_keys.get(state, "state_unknown"))
        box.setText(tr("detected_state", state=detected))
        buttons = {
            "join": box.addButton(tr("mark_joined"), QMessageBox.AcceptRole),
            "wait": box.addButton(tr("mark_waiting"), QMessageBox.AcceptRole),
            "expired": box.addButton(tr("mark_expired"), QMessageBox.AcceptRole),
            "failed": box.addButton(tr("mark_failed"), QMessageBox.AcceptRole),
            "skip": box.addButton(tr("skip_group"), QMessageBox.AcceptRole),
        }
        box.addButton(QMessageBox.Cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is box.button(QMessageBox.Cancel):
            self._manual_queue = []
            self.refresh()
            return
        timestamp = datetime.now().isoformat(timespec="seconds")
        self.db.update_group(group_id, last_attempt_at=timestamp)
        if name:
            self.db.update_group(group_id, name=name)
        if member_count:
            self.db.update_group(group_id, member_count=member_count)
        mapping = {
            buttons["join"]: "Joined", buttons["wait"]: "WaitingApproval",
            buttons["expired"]: "Expired", buttons["failed"]: "Failed",
            buttons["skip"]: "Skipped",
        }
        status = mapping.get(clicked, "Failed")
        fields = {"status": status}
        if status == "Joined":
            fields["joined_at"] = timestamp
        self.db.update_group(group_id, **fields)
        self._manual_queue.pop(0)
        self.refresh()
        self._open_next_manual()

    def _open_link(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.toast.show_message(tr("no_selection"))
            return
        group = self.db.group(ids[0])
        if group is not None:
            open_path(group["invite_url"])

    def _export(self, ext: str) -> None:
        rows = self.db.groups(status=self._status_from_label(self.status_filter.currentText()),
                              search=self.search_edit.text().strip())
        if not rows:
            self.toast.show_message(tr("no_data"))
            return
        path = exporter.default_export_path(self.paths.exports, "groups", ext)
        try:
            if ext == "xlsx":
                exporter.export_groups_xlsx(rows, path)
            else:
                exporter.export_groups_csv(rows, path)
            self.toast.show_message(tr("export_done", path=path))
            self.db.log("INFO", "groups", tr("export_done", path=path))
        except Exception as exc:
            self.toast.show_message(tr("export_failed", err=exc))

    def _delete_selected(self) -> None:
        ids = self._selected_ids()
        if not ids:
            self.toast.show_message(tr("no_selection"))
            return
        if not confirm_dialog(self, tr("confirm"), tr("confirm_delete")):
            return
        self.db.delete_groups(ids)
        self.toast.show_message(tr("deleted"))
        self.refresh()

    def refresh(self) -> None:
        status = self._status_from_label(self.status_filter.currentText())
        rows = self.db.groups(status=status, search=self.search_edit.text().strip())
        headers = [tr("group_name"), tr("invite_code"), tr("members"), tr("status"),
                   tr("source"), tr("last_attempt"), tr("joined_at"), tr("notes")]
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(rows))
        for i, g in enumerate(rows):
            values = [g["name"] or "", g["invite_code"],
                      "" if g["member_count"] is None else str(g["member_count"]),
                      tr(STATE_KEYS.get(g["status"], "state_unknown")), g["source"],
                      g["last_attempt_at"] or "", g["joined_at"] or "", g["notes"]]
            for c, value in enumerate(values):
                self.table.setItem(i, c, QTableWidgetItem(str(value)))
        self.table.resizeColumnsToContents()

    def retranslate(self) -> None:
        self.title.setText(tr("groups_title"))
        self.import_btn.setText(tr("import_links"))
        self.export_rejected_btn.setText(tr("export_rejected"))
        self.queue_btn.setText(tr("queue_selected"))
        self.join_btn.setText(tr("auto_join"))
        self.manual_btn.setText(tr("manual_review"))
        self.open_link_btn.setText(tr("open_in_browser"))
        self.export_xlsx_btn.setText(f"{tr('export')} XLSX")
        self.export_csv_btn.setText(f"{tr('export')} CSV")
        self.delete_btn.setText(tr("delete"))
        self.search_edit.setPlaceholderText(tr("search"))
        self._fill_status_filter()
        self.refresh()
