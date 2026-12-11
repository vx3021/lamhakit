"""Message Sender page: template editor with live preview, pacing, dry run, campaign timeline."""
from __future__ import annotations

import random

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QProgressBar,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)

from app import composer
from app.db import Database
from app.i18n import tr
from app.ui.widgets import TimelineWidget, Toast, confirm_dialog


class SenderPage(QWidget):
    requestExtract = Signal()

    def __init__(self, db: Database, settings, engine, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.engine = engine
        self.paths = paths
        self.attachment = ""
        self._last_campaign_id = None

        root = QHBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)

        left = QVBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("h1")
        left.addWidget(self.title)

        self.name_label = QLabel()
        self.name_edit = QLineEdit()
        left.addWidget(self.name_label)
        left.addWidget(self.name_edit)

        self.template_label = QLabel()
        self.template_label.setObjectName("h2")
        left.addWidget(self.template_label)
        self.template_edit = QPlainTextEdit()
        self.template_edit.setPlaceholderText(
            "Hello {name}! {Welcome|Hi} to our {club|team} - {How are you|Hope you are well}!")
        self.template_edit.textChanged.connect(self._update_preview)
        self.template_edit.setMinimumHeight(130)
        left.addWidget(self.template_edit)

        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        left.addWidget(self.hint)

        self.token_warn = QLabel()
        self.token_warn.setStyleSheet("color: #f59e0b;")
        self.token_warn.setWordWrap(True)
        self.token_warn.hide()
        left.addWidget(self.token_warn)

        attach_row = QHBoxLayout()
        self.attach_btn = QPushButton()
        self.attach_btn.clicked.connect(self._pick_attachment)
        self.attach_clear_btn = QPushButton()
        self.attach_clear_btn.clicked.connect(self._clear_attachment)
        attach_row.addWidget(self.attach_btn)
        attach_row.addWidget(self.attach_clear_btn)
        attach_row.addStretch(1)
        left.addLayout(attach_row)

        self.dry_run = QCheckBox()
        self.dry_run.setChecked(True)
        left.addWidget(self.dry_run)

        self.preview_label = QLabel()
        self.preview_label.setObjectName("h2")
        left.addWidget(self.preview_label)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setMaximumHeight(110)
        left.addWidget(self.preview)

        filters = QHBoxLayout()
        self.cat_label = QLabel()
        self.cat_combo = QComboBox()
        self.search_label = QLabel()
        self.search_edit = QLineEdit()
        self.search_edit.textChanged.connect(self._update_preview)
        self.cat_combo.currentTextChanged.connect(self._update_preview)
        filters.addWidget(self.cat_label)
        filters.addWidget(self.cat_combo)
        filters.addWidget(self.search_label)
        filters.addWidget(self.search_edit, 1)
        left.addLayout(filters)

        self.start_btn = QPushButton()
        self.start_btn.setObjectName("accent")
        self.start_btn.clicked.connect(self._start_campaign)
        left.addWidget(self.start_btn)
        left.addStretch(1)
        root.addLayout(left, 5)

        right = QVBoxLayout()
        self.progress_title = QLabel()
        self.progress_title.setObjectName("h2")
        self.progress = QProgressBar()
        right.addWidget(self.progress_title)
        right.addWidget(self.progress)
        self.timeline_title = QLabel()
        self.timeline_title.setObjectName("h2")
        right.addWidget(self.timeline_title)
        self.timeline = TimelineWidget()
        self.timeline.setMinimumHeight(70)
        right.addWidget(self.timeline)
        self.status_line = QLabel()
        self.status_line.setObjectName("muted")
        self.status_line.setWordWrap(True)
        right.addWidget(self.status_line)

        self.open_label = QLabel()
        self.open_label.setObjectName("h2")
        right.addWidget(self.open_label)
        self.campaign_table = QTableWidget(0, 4)
        self.campaign_table.horizontalHeader().setStretchLastSection(True)
        self.campaign_table.setSelectionBehavior(QTableWidget.SelectRows)
        right.addWidget(self.campaign_table, 1)
        resume_row = QHBoxLayout()
        self.resume_btn = QPushButton()
        self.resume_btn.clicked.connect(self._resume_selected)
        resume_row.addWidget(self.resume_btn)
        resume_row.addStretch(1)
        right.addLayout(resume_row)
        self.refresh_campaigns()
        root.addLayout(right, 4)

        self.toast = Toast(self)
        self._update_preview()

    # ------------------------------------------------------------- preview
    def _recipients(self) -> list:
        rows = self.db.contacts(search=self.search_edit.text().strip(),
                                category=self.cat_combo.currentText() or "")
        return [r for r in rows if not r["dnc"]]

    def _update_preview(self) -> None:
        template = self.template_edit.toPlainText()
        recipients = self._recipients()
        sample = [dict(r) for r in recipients[:5]] or [
            {"name": "Ahmed", "phone": "+201234567890", "category": "VIP", "custom_fields": "{}",
             "notes": ""}]
        previews = composer.render_preview(template, sample)
        self.preview.setPlainText("\n---\n".join(previews) if previews else tr("preview_empty"))
        missing = composer.missing_tokens(template, [dict(r) for r in self.db.contacts()])
        if missing:
            self.token_warn.setText(tr("missing_tokens_warn", tokens=", ".join(sorted(missing))))
            self.token_warn.show()
        else:
            self.token_warn.hide()

    def refresh_categories(self) -> None:
        current = self.cat_combo.currentText()
        self.cat_combo.clear()
        self.cat_combo.addItem("")
        for cat in self.db.categories():
            self.cat_combo.addItem(cat)
        if current:
            self.cat_combo.setCurrentText(current)

    def refresh_campaigns(self) -> None:
        rows = self.db.campaigns(30)
        self.campaign_table.setRowCount(len(rows))
        status_names = {"running": tr("status_running"), "finished": tr("status_finished"),
                        "stopped": tr("status_stopped")}
        for i, row in enumerate(rows):
            jobs = self.db.job_count(row["id"])
            total = sum(jobs.values())
            done = jobs.get("sent", 0) + jobs.get("simulated", 0) + jobs.get("failed", 0) \
                + jobs.get("skipped", 0)
            values = [row["name"], status_names.get(row["status"], row["status"]),
                      f"{done}/{total}", tr("dry_run") if row["dry_run"] else ""]
            for c, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if c:
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                self.campaign_table.setItem(i, c, item)

    def _resume_selected(self) -> None:
        sel = self.campaign_table.selectionModel().selectedRows()
        if not sel:
            self.toast.show_message(tr("no_selection"))
            return
        rows = self.db.campaigns(30)
        campaign = rows[sel[0].row()]
        jobs = self.db.job_count(campaign["id"])
        pending = jobs.get("pending", 0) + jobs.get("running", 0)
        if not pending:
            self.toast.show_message(tr("join_queue_empty"))
            return
        self._submit_campaign(campaign["id"], bool(campaign["dry_run"]),
                              campaign["attachment_path"])

    # ------------------------------------------------------------- attachment
    def _pick_attachment(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("select_file"), "",
                                              "Files (*.png *.jpg *.jpeg *.webp *.pdf *.doc *.docx *.xlsx *.zip *.mp4)")
        if path:
            self.attachment = path
            self.attach_btn.setText("📎 " + path.rsplit("/", 1)[-1].rsplit("\\", 1)[-1])

    def _clear_attachment(self) -> None:
        self.attachment = ""
        self.attach_btn.setText(tr("attach_pick"))

    # ------------------------------------------------------------- campaign
    def _start_campaign(self) -> None:
        template = self.template_edit.toPlainText().strip()
        if not template:
            QMessageBox.information(self, tr("app_title"), tr("preview_empty"))
            return
        recipients = self._recipients()
        if not recipients:
            QMessageBox.information(self, tr("app_title"), tr("no_recipients"))
            return
        if not self.dry_run.isChecked():
            if not confirm_dialog(self, tr("confirm"),
                                  tr("campaign_confirm", n=len(recipients))):
                return
        name = self.name_edit.text().strip() or f"Campaign {self.db.messages_total() + 1}"
        rng = random.Random()
        jobs = []
        for r in recipients:
            rendered = composer.render(template, dict(r), rng)
            jobs.append({"contact_id": r["id"], "phone": r["phone"], "rendered_text": rendered})
        campaign_id = self.db.create_campaign(name, template, self.attachment,
                                              self.dry_run.isChecked(), jobs)
        self.db.log("INFO", "sender", tr("campaign_created", name=name, n=len(jobs)))
        self._last_campaign_id = campaign_id
        self.refresh_campaigns()
        self._submit_campaign(campaign_id, self.dry_run.isChecked(), self.attachment)

    def _submit_campaign(self, campaign_id: int, dry_run: bool, attachment: str) -> None:
        result = self.engine.submit({"kind": "send_campaign",
                                     "payload": {"campaign_id": campaign_id,
                                                 "dry_run": dry_run,
                                                 "attachment": attachment}})
        if result != "ok":
            self.toast.show_message(tr("engine_offline"))

    # ------------------------------------------------------------- engine events
    def on_task_progress(self, info: dict) -> None:
        phase = info.get("phase", "")
        campaign_id = getattr(self, "_last_campaign_id", None)
        if campaign_id is not None:
            jobs = self.db.job_count(campaign_id)
            total = sum(jobs.values()) or 1
            done = jobs.get("sent", 0) + jobs.get("simulated", 0) + jobs.get("failed", 0) \
                + jobs.get("skipped", 0)
            self.progress.setMaximum(total)
            self.progress.setValue(done)
            rows = self.db.query(
                "SELECT status FROM send_jobs WHERE campaign_id=? ORDER BY id", (campaign_id,))
            self.timeline.set_jobs([(i, r["status"]) for i, r in enumerate(rows)])
        messages = {
            "pacing": lambda: tr("batch_cooldown_wait", sec=info.get("wait_remaining", 0)),
            "batch_cooldown": lambda: tr("batch_cooldown_wait", sec=info.get("wait_remaining", 0)),
            "opening": lambda: tr("opening_chat", phone=info.get("phone", "")),
            "typing": lambda: tr("typing_message", phone=info.get("phone", "")),
            "sent": lambda: tr("message_sent_to", phone=info.get("phone", "")),
            "simulated": lambda: tr("message_simulated", phone=info.get("phone", "")),
            "failed": lambda: tr("message_failed", phone=info.get("phone", ""), err=""),
            "skipped": lambda: tr("blocked_skip", phone=info.get("phone", "")),
            "working_hours": lambda: tr("working_hours_wait", until=info.get("until", "")),
            "session_limit": lambda: tr("session_limit_reached"),
        }
        if phase in messages:
            self.status_line.setText(messages[phase]())

    def on_task_finished(self, kind: str, summary: str) -> None:
        if kind == "send_campaign":
            self.status_line.setText(summary)
            self.refresh_campaigns()
            self.toast.show_message(summary)

    def on_task_failed(self, kind: str, error: str) -> None:
        if kind == "send_campaign":
            self.status_line.setText(tr("task_failed", task=kind, err=error))

    def retranslate(self) -> None:
        self.title.setText(tr("sender_title"))
        self.name_label.setText(tr("campaign_name"))
        self.template_label.setText(tr("template"))
        self.hint.setText(tr("template_hint"))
        self.attach_btn.setText(tr("attach_pick") if not self.attachment else self.attach_btn.text())
        self.attach_clear_btn.setText(tr("attach_clear"))
        self.dry_run.setText(tr("dry_run"))
        self.preview_label.setText(tr("preview_title"))
        self.cat_label.setText(tr("filter_category"))
        self.search_label.setText(tr("filter_search"))
        self.start_btn.setText(tr("start_campaign"))
        self.progress_title.setText(tr("campaign_progress"))
        self.timeline_title.setText(tr("timeline_title"))
        self.open_label.setText(tr("open_campaigns"))
        self.resume_btn.setText(tr("resume"))
        self.refresh_campaigns()
        self._update_preview()
