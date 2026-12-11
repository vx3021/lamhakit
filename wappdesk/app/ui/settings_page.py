"""Settings page: pacing, typing speed, working hours, join engine, appearance, backup/restore."""
from __future__ import annotations

from PySide6.QtCore import QTime, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QGroupBox, QHBoxLayout,
                               QLabel, QMessageBox, QPushButton, QSpinBox, QTimeEdit,
                               QVBoxLayout, QWidget)

from app.config import APP_VERSION
from app.i18n import tr
from app.ui.widgets import Toast, confirm_dialog, open_path


class SettingsPage(QWidget):
    themeChanged = Signal(str)
    languageChanged = Signal(str)

    def __init__(self, db, settings, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.paths = paths

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)

        columns = QHBoxLayout()
        left_col = QVBoxLayout()
        right_col = QVBoxLayout()
        columns.addLayout(left_col, 1)
        columns.addLayout(right_col, 1)
        root.addLayout(columns)

        pacing = QGroupBox()
        pacing_layout = QVBoxLayout(pacing)
        self.min_delay = self._spin(pacing_layout, "min_delay", 0, 3600, "min_delay")
        self.max_delay = self._spin(pacing_layout, "max_delay", 1, 7200, "max_delay")
        self.batch_size = self._spin(pacing_layout, "batch_size", 1, 500, "batch_size")
        self.batch_cooldown = self._spin(pacing_layout, "batch_cooldown", 0, 86400, "batch_cooldown")
        self.session_limit = self._spin(pacing_layout, "session_limit", 1, 100000, "session_limit")
        left_col.addWidget(pacing)

        typing = QGroupBox()
        typing_layout = QVBoxLayout(typing)
        self.type_min = self._spin(typing_layout, "type_min", 10, 1000, "type_min")
        self.type_max = self._spin(typing_layout, "type_max", 20, 2000, "type_max")
        left_col.addWidget(typing)

        working = QGroupBox()
        working_layout = QVBoxLayout(working)
        self.work_enabled = QCheckBox()
        self.work_enabled.setChecked(bool(self.settings.get("working_hours_enabled")))
        working_layout.addWidget(self.work_enabled)
        times = QHBoxLayout()
        self.work_start = QTimeEdit()
        self.work_end = QTimeEdit()
        self.work_start.setDisplayFormat("HH:mm")
        self.work_end.setDisplayFormat("HH:mm")
        self.work_start.setTime(QTime.fromString(str(self.settings.get("work_start")), "HH:mm"))
        self.work_end.setTime(QTime.fromString(str(self.settings.get("work_end")), "HH:mm"))
        self.start_label = QLabel(tr("work_start"))
        self.end_label = QLabel(tr("work_end"))
        times.addWidget(self.start_label)
        times.addWidget(self.work_start)
        times.addWidget(self.end_label)
        times.addWidget(self.work_end)
        working_layout.addLayout(times)
        left_col.addWidget(working)

        join = QGroupBox()
        join_layout = QVBoxLayout(join)
        self.join_pace = self._spin(join_layout, "join_per_minute", 1, 30, "join_per_minute")
        self.join_cap = self._spin(join_layout, "join_daily_cap", 1, 1000, "join_daily_cap")
        self.join_batch = self._spin(join_layout, "join_batch_size", 1, 200, "join_batch_size")
        self.join_cooldown = self._spin(join_layout, "join_batch_cooldown", 0, 86400,
                                        "join_batch_cooldown")
        right_col.addWidget(join)

        appearance = QGroupBox()
        appearance_layout = QVBoxLayout(appearance)
        lang_row = QHBoxLayout()
        self.language_label = QLabel(tr("language_label"))
        self.language_combo = QComboBox()
        self.language_combo.addItem("English", "en")
        self.language_combo.addItem("العربية", "ar")
        self.language_combo.setCurrentIndex(
            0 if self.settings.get("language") == "en" else 1)
        self.language_combo.currentIndexChanged.connect(self._language_changed)
        lang_row.addWidget(self.language_label)
        lang_row.addWidget(self.language_combo)
        lang_row.addStretch(1)
        appearance_layout.addLayout(lang_row)
        theme_row = QHBoxLayout()
        self.theme_label = QLabel(tr("theme_label"))
        self.theme_combo = QComboBox()
        self.theme_combo.addItem(tr("theme_dark"), "dark")
        self.theme_combo.addItem(tr("theme_light"), "light")
        self.theme_combo.setCurrentIndex(0 if self.settings.get("theme") == "dark" else 1)
        self.theme_combo.currentIndexChanged.connect(self._theme_changed)
        theme_row.addWidget(self.theme_label)
        theme_row.addWidget(self.theme_combo)
        theme_row.addStretch(1)
        appearance_layout.addLayout(theme_row)
        right_col.addWidget(appearance)

        data = QGroupBox()
        data_layout = QVBoxLayout(data)
        backup_row = QHBoxLayout()
        self.backup_btn = QPushButton()
        self.backup_btn.clicked.connect(self._backup)
        self.restore_btn = QPushButton()
        self.restore_btn.clicked.connect(self._restore)
        self.open_data_btn = QPushButton()
        self.open_data_btn.clicked.connect(lambda: open_path(str(self.paths.root)))
        self.selectors_btn = QPushButton()
        self.selectors_btn.clicked.connect(lambda: open_path(str(self.paths.selectors)))
        backup_row.addWidget(self.backup_btn)
        backup_row.addWidget(self.restore_btn)
        backup_row.addWidget(self.open_data_btn)
        backup_row.addWidget(self.selectors_btn)
        data_layout.addLayout(backup_row)
        right_col.addWidget(data)

        save_row = QHBoxLayout()
        self.save_btn = QPushButton()
        self.save_btn.setObjectName("accent")
        self.save_btn.clicked.connect(self._save)
        save_row.addStretch(1)
        save_row.addWidget(self.save_btn)
        root.addLayout(save_row)

        self.version = QLabel(f"WAppDesk v{APP_VERSION}")
        self.version.setObjectName("muted")
        root.addWidget(self.version)

        self.toast = Toast(self)

    def _spin(self, layout, key: str, lo: int, hi: int, label_key: str) -> QSpinBox:
        row = QHBoxLayout()
        label = QLabel(tr(label_key))
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setValue(int(self.settings.get(key)))
        row.addWidget(label, 1)
        row.addWidget(spin)
        layout.addLayout(row)
        spin._label = label
        return spin

    def _save(self) -> None:
        if self.min_delay.value() > self.max_delay.value() or \
                self.type_min.value() > self.type_max.value():
            QMessageBox.warning(self, tr("app_title"), tr("min_gt_max_warn"))
            return
        self.settings.update({
            "min_delay_sec": self.min_delay.value(),
            "max_delay_sec": self.max_delay.value(),
            "batch_size": self.batch_size.value(),
            "batch_cooldown_sec": self.batch_cooldown.value(),
            "session_message_limit": self.session_limit.value(),
            "type_min_ms": self.type_min.value(),
            "type_max_ms": self.type_max.value(),
            "working_hours_enabled": self.work_enabled.isChecked(),
            "work_start": self.work_start.time().toString("HH:mm"),
            "work_end": self.work_end.time().toString("HH:mm"),
            "join_per_minute": self.join_pace.value(),
            "join_daily_cap": self.join_cap.value(),
            "join_batch_size": self.join_batch.value(),
            "join_batch_cooldown_sec": self.join_cooldown.value(),
        })
        self.db.log("INFO", "settings", tr("saved_msg"))
        self.toast.show_message(tr("saved_msg"))

    def _theme_changed(self, index: int) -> None:
        theme = self.theme_combo.itemData(index)
        if theme:
            self.settings.set("theme", theme)
            self.themeChanged.emit(theme)

    def _language_changed(self, index: int) -> None:
        lang = self.language_combo.itemData(index)
        if lang:
            self.settings.set("language", lang)
            self.languageChanged.emit(lang)

    def _backup(self) -> None:
        from app.db import now_iso
        stamp = now_iso().replace(":", "").replace("-", "")
        path = self.paths.backups / f"wappdesk_backup_{stamp}.db"
        try:
            self.db.backup_to(path)
            self.db.log("INFO", "settings", tr("backup_done", path=str(path)))
            self.toast.show_message(tr("backup_done", path=str(path)))
        except Exception as exc:
            QMessageBox.critical(self, tr("app_title"), str(exc))

    def _restore(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, tr("restore_backup"),
                                              str(self.paths.backups), "Database (*.db)")
        if not path:
            return
        if not confirm_dialog(self, tr("confirm"), tr("restore_confirm")):
            return
        try:
            self.db.restore_from(path)
            self.db.log("INFO", "settings", tr("restore_done"))
            self.toast.show_message(tr("restore_done"))
        except Exception as exc:
            QMessageBox.critical(self, tr("app_title"), str(exc))

    def retranslate(self) -> None:
        self.title.setText(tr("settings_title"))
        self.work_enabled.setText(tr("work_enabled"))
        self.start_label.setText(tr("work_start"))
        self.end_label.setText(tr("work_end"))
        self.language_label.setText(tr("language_label"))
        self.theme_label.setText(tr("theme_label"))
        self.theme_combo.setItemText(0, tr("theme_dark"))
        self.theme_combo.setItemText(1, tr("theme_light"))
        self.backup_btn.setText(tr("backup_now"))
        self.restore_btn.setText(tr("restore_backup"))
        self.open_data_btn.setText(tr("open_data_folder"))
        self.selectors_btn.setText(tr("edit_selectors"))
        self.save_btn.setText(tr("save"))
        for spin, key in ((self.min_delay, "min_delay"), (self.max_delay, "max_delay"),
                          (self.batch_size, "batch_size"),
                          (self.batch_cooldown, "batch_cooldown"),
                          (self.session_limit, "session_limit"),
                          (self.type_min, "type_min"), (self.type_max, "type_max"),
                          (self.join_pace, "join_per_minute"),
                          (self.join_cap, "join_daily_cap"),
                          (self.join_batch, "join_batch_size"),
                          (self.join_cooldown, "join_batch_cooldown")):
            spin._label.setText(tr(key))
        for group, key in zip(self.findChildren(QGroupBox),
                              ("pacing_group", "typing_group", "working_group",
                               "join_group", "appearance_group", "data_group")):
            group.setTitle(tr(key))
