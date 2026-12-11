"""Contacts CRM: CRUD, search, categories, duplicate cleanup, DNC guard, imports/exports."""
from __future__ import annotations

import json

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from app import exporter, importer
from app.config import normalize_phone
from app.db import Database
from app.i18n import tr
from app.ui.widgets import Toast, confirm_dialog


class ContactDialog(QDialog):
    def __init__(self, parent, contact=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("edit_contact") if contact else tr("add_contact"))
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(contact["name"] if contact else "")
        self.phone_edit = QLineEdit(contact["phone"] if contact else "")
        self.category_edit = QLineEdit(contact["category"] if contact else "")
        self.custom_edit = QLineEdit()
        self.custom_edit.setPlaceholderText("city = Cairo")
        self.notes_edit = QLineEdit(contact["notes"] if contact else "")
        self.dnc_check = QCheckBox()
        self.dnc_check.setChecked(bool(contact["dnc"]) if contact else False)
        if contact:
            try:
                custom = json.loads(contact["custom_fields"] or "{}")
                text = "; ".join(f"{k} = {v}" for k, v in custom.items())
                self.custom_edit.setText(text)
            except Exception:
                pass
        form.addRow(tr("name"), self.name_edit)
        form.addRow(tr("phone"), self.phone_edit)
        form.addRow(tr("category"), self.category_edit)
        form.addRow(tr("custom_fields"), self.custom_edit)
        form.addRow(tr("notes"), self.notes_edit)
        form.addRow(tr("do_not_contact"), self.dnc_check)
        layout.addLayout(form)
        hint = QLabel(tr("custom_fields_hint"))
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._validate)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _parse_custom(self) -> dict:
        out = {}
        for part in self.custom_edit.text().split(";"):
            if "=" in part:
                key, value = part.split("=", 1)
                key, value = key.strip(), value.strip()
                if key:
                    out[key] = value
        return out

    def _validate(self) -> None:
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, tr("app_title"), tr("name_required"))
            return
        phone = normalize_phone(self.phone_edit.text())
        if len(phone.lstrip("+")) < 7:
            QMessageBox.warning(self, tr("app_title"), tr("phone_required"))
            return
        self.phone_edit.setText(phone)
        self.accept()

    def values(self) -> dict:
        return {"name": self.name_edit.text().strip(),
                "phone": normalize_phone(self.phone_edit.text()),
                "category": self.category_edit.text().strip(),
                "custom": self._parse_custom(),
                "notes": self.notes_edit.text().strip(),
                "dnc": self.dnc_check.isChecked()}


class ContactsPage(QWidget):
    def __init__(self, db: Database, settings, engine, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.paths = paths

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)

        toolbar = QHBoxLayout()
        self.add_btn = QPushButton()
        self.add_btn.setObjectName("accent")
        self.add_btn.clicked.connect(self._add)
        self.edit_btn = QPushButton()
        self.edit_btn.clicked.connect(self._edit)
        self.delete_btn = QPushButton()
        self.delete_btn.setObjectName("outlineDanger")
        self.delete_btn.clicked.connect(self._delete)
        self.import_btn = QPushButton()
        self.import_btn.clicked.connect(self._import)
        self.export_btn = QPushButton()
        self.export_btn.clicked.connect(self._export)
        self.dedupe_btn = QPushButton()
        self.dedupe_btn.clicked.connect(self._dedupe)
        for b in (self.add_btn, self.edit_btn, self.delete_btn, self.import_btn,
                  self.export_btn, self.dedupe_btn):
            toolbar.addWidget(b)
        self.cat_filter = QComboBox()
        self.cat_filter.currentTextChanged.connect(lambda _t: self.refresh())
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(tr("search"))
        self.search_edit.textChanged.connect(lambda _t: self.refresh())
        toolbar.addWidget(self.cat_filter)
        toolbar.addWidget(self.search_edit, 1)
        root.addLayout(toolbar)

        self.table = QTableWidget(0, 5)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.ExtendedSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.doubleClicked.connect(lambda _i: self._edit())
        root.addWidget(self.table, 1)

        self.toast = Toast(self)
        self.refresh_categories()
        self.refresh()

    def _selected_rows(self) -> list:
        sel = self.table.selectionModel().selectedRows()
        rows = self.db.contacts(search=self.search_edit.text().strip(),
                                category=self.cat_filter.currentText() or "")
        return [rows[idx.row()] for idx in sel]

    def _add(self) -> None:
        dialog = ContactDialog(self)
        if dialog.exec() == QDialog.Accepted:
            v = dialog.values()
            self.db.add_contact(v["name"], v["phone"], v["category"], v["custom"],
                                v["notes"], v["dnc"])
            self.db.log("INFO", "contacts", tr("contact_saved"))
            self.toast.show_message(tr("contact_saved"))
            self.refresh_categories()
            self.refresh()

    def _edit(self) -> None:
        sel = self._selected_rows()
        if not sel:
            self.toast.show_message(tr("no_selection"))
            return
        contact = self.db.contact(sel[0]["id"])
        dialog = ContactDialog(self, contact)
        if dialog.exec() == QDialog.Accepted:
            v = dialog.values()
            self.db.update_contact(contact["id"], v["name"], v["phone"], v["category"],
                                   v["custom"], v["notes"], v["dnc"])
            self.toast.show_message(tr("contact_saved"))
            self.refresh()

    def _delete(self) -> None:
        sel = self._selected_rows()
        if not sel:
            self.toast.show_message(tr("no_selection"))
            return
        if not confirm_dialog(self, tr("confirm"), tr("confirm_delete")):
            return
        self.db.delete_contacts([r["id"] for r in sel])
        self.toast.show_message(tr("deleted"))
        self.refresh()

    def _import(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("import_contacts"), "",
                                              tr("select_contact_files"))
        if not path:
            return
        valid, rejected = importer.import_contacts(path)
        for record in valid:
            self.db.add_contact(record["name"], record["phone"], record["category"], {},
                                record["notes"], False)
        self.db.log("INFO", "contacts",
                    tr("import_report", n=len(valid), skipped=len(rejected)))
        self.toast.show_message(tr("import_report", n=len(valid), skipped=len(rejected)), 5000)
        self.refresh_categories()
        self.refresh()

    def _export(self) -> None:
        rows = self.db.contacts(search=self.search_edit.text().strip(),
                                category=self.cat_filter.currentText() or "")
        sel = self._selected_rows()
        if sel:
            rows = sel
        if not rows:
            self.toast.show_message(tr("no_data"))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("export"), "", tr("xlsx_files"))
        if not path:
            return
        if not path.endswith(".xlsx"):
            path += ".xlsx"
        try:
            exporter.export_contacts_xlsx(rows, path)
            self.toast.show_message(tr("export_done", path=path))
        except Exception as exc:
            self.toast.show_message(tr("export_failed", err=exc))

    def _dedupe(self) -> None:
        groups = self.db.duplicate_contact_groups()
        if not groups:
            self.toast.show_message(tr("dedupe_done", n=0))
            return
        if not confirm_dialog(self, tr("dedupe"), tr("duplicates_found", n=len(groups))):
            return
        removed = 0
        for group in groups:
            for row in group[:-1]:
                self.db.delete_contacts([row["id"]])
                removed += 1
        self.db.log("INFO", "contacts", tr("dedupe_done", n=removed))
        self.toast.show_message(tr("dedupe_done", n=removed))
        self.refresh()

    def refresh_categories(self) -> None:
        current = self.cat_filter.currentText()
        self.cat_filter.blockSignals(True)
        self.cat_filter.clear()
        self.cat_filter.addItem("")
        for cat in self.db.categories():
            self.cat_filter.addItem(cat)
        if current:
            self.cat_filter.setCurrentText(current)
        self.cat_filter.blockSignals(False)

    def refresh(self) -> None:
        rows = self.db.contacts(search=self.search_edit.text().strip(),
                                category=self.cat_filter.currentText() or "")
        headers = [tr("name"), tr("phone"), tr("category"), tr("notes"), tr("do_not_contact")]
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(rows))
        for i, ct in enumerate(rows):
            values = [ct["name"], ct["phone"], ct["category"], ct["notes"],
                      "✓" if ct["dnc"] else ""]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if c == 4:
                    item.setTextAlignment(Qt.AlignCenter)
                self.table.setItem(i, c, item)
        self.table.resizeColumnsToContents()

    def retranslate(self) -> None:
        self.title.setText(tr("contacts_title"))
        self.add_btn.setText(tr("add_contact"))
        self.edit_btn.setText(tr("edit"))
        self.delete_btn.setText(tr("delete"))
        self.import_btn.setText(tr("import_contacts"))
        self.export_btn.setText(tr("export_contacts"))
        self.dedupe_btn.setText(tr("dedupe"))
        self.search_edit.setPlaceholderText(tr("search"))
        self.refresh_categories()
        self.refresh()
