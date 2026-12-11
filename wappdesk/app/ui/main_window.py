"""Main window: sidebar navigation, session header, emergency stop, command palette."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QPushButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from app.i18n import is_rtl, set_language, tr
from app.theme import apply_theme
from app.ui.chats_page import ChatsPage
from app.ui.contacts_page import ContactsPage
from app.ui.dashboard import DashboardPage
from app.ui.groups_page import GroupsPage
from app.ui.logs_page import LogsPage
from app.ui.sender_page import SenderPage
from app.ui.settings_page import SettingsPage
from app.ui.widgets import CommandPalette, StatusPill, Toast, confirm_dialog, open_path

PAGE_KEYS = ["dashboard", "sender", "groups", "chats", "contacts", "logs", "settings"]


class MainWindow(QMainWindow):
    def __init__(self, db, settings, engine, paths) -> None:
        super().__init__()
        self.db = db
        self.settings = settings
        self.engine = engine
        self.paths = paths
        self.setWindowTitle("WAppDesk")
        self.resize(1380, 860)

        central = QWidget()
        self.setCentralWidget(central)
        outer = QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.sidebar = QWidget()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(220)
        side_layout = QVBoxLayout(self.sidebar)
        side_layout.setContentsMargins(12, 18, 12, 12)
        self.brand = QLabel()
        self.brand.setObjectName("h1")
        self.brand_sub = QLabel()
        self.brand_sub.setObjectName("muted")
        side_layout.addWidget(self.brand)
        side_layout.addWidget(self.brand_sub)
        side_layout.addSpacing(14)

        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_buttons = []
        for i, key in enumerate(PAGE_KEYS):
            btn = QPushButton()
            btn.setObjectName("navBtn")
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            btn.setCursor(Qt.PointingHandCursor)
            self.nav_group.addButton(btn, i)
            btn.clicked.connect(lambda _c=False, idx=i: self.navigate(idx))
            side_layout.addWidget(btn)
            self.nav_buttons.append(btn)
        side_layout.addStretch(1)
        self.emergency_side = QPushButton()
        self.emergency_side.setObjectName("danger")
        self.emergency_side.setMinimumHeight(46)
        self.emergency_side.clicked.connect(self._toggle_emergency)
        side_layout.addWidget(self.emergency_side)
        outer.addWidget(self.sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.header = QFrame()
        self.header.setObjectName("header")
        self.header.setFixedHeight(60)
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(20, 8, 20, 8)
        self.page_title = QLabel()
        self.page_title.setObjectName("h2")
        header_layout.addWidget(self.page_title)
        header_layout.addStretch(1)
        self.pill = StatusPill()
        self.theme_btn = QPushButton("◐")
        self.theme_btn.setFixedWidth(42)
        self.theme_btn.clicked.connect(self.toggle_theme)
        self.lang_btn = QPushButton()
        self.lang_btn.setFixedWidth(64)
        self.lang_btn.clicked.connect(self.toggle_language)
        header_layout.addWidget(self.pill)
        header_layout.addWidget(self.lang_btn)
        header_layout.addWidget(self.theme_btn)
        right_layout.addWidget(self.header)

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)
        outer.addWidget(right, 1)

        self.dashboard_page = DashboardPage(db, settings, engine, paths)
        self.sender_page = SenderPage(db, settings, engine, paths)
        self.groups_page = GroupsPage(db, settings, engine, paths)
        self.chats_page = ChatsPage(db, settings, engine, paths)
        self.contacts_page = ContactsPage(db, settings, engine, paths)
        self.logs_page = LogsPage(db, paths)
        self.settings_page = SettingsPage(db, settings, paths)
        self.pages = [self.dashboard_page, self.sender_page, self.groups_page,
                      self.chats_page, self.contacts_page, self.logs_page,
                      self.settings_page]
        for page in self.pages:
            self.stack.addWidget(page)

        self.toast = Toast(self)

        engine.sessionChanged.connect(self._on_session)
        engine.logMsg.connect(self._on_engine_log)
        engine.taskProgress.connect(self.sender_page.on_task_progress)
        engine.taskFinished.connect(self._on_task_finished)
        engine.taskFailed.connect(self._on_task_failed)
        engine.taskStarted.connect(lambda _k: None)
        engine.manualReview.connect(self.groups_page.on_manual_review)
        engine.extractDone.connect(self.chats_page.on_extract_done)
        engine.taskProgress.connect(self.chats_page.on_extract_progress)
        engine.emergencyChanged.connect(self._on_emergency_changed)
        self.settings_page.themeChanged.connect(self._apply_theme)
        self.settings_page.languageChanged.connect(self._apply_language)

        palette_shortcut = QShortcut(QKeySequence("Ctrl+K"), self)
        palette_shortcut.activated.connect(self.open_palette)
        stop_shortcut = QShortcut(QKeySequence("Ctrl+Shift+X"), self)
        stop_shortcut.activated.connect(self._toggle_emergency)

        self.retranslate()

    # ------------------------------------------------------------- navigation
    def navigate(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        self.page_title.setText(tr(f"nav_{PAGE_KEYS[index]}"))
        if PAGE_KEYS[index] == "dashboard":
            self.dashboard_page.refresh()
        elif PAGE_KEYS[index] == "sender":
            self.sender_page.refresh_categories()
            self.sender_page.refresh_campaigns()
        elif PAGE_KEYS[index] == "groups":
            self.groups_page.refresh()
        elif PAGE_KEYS[index] == "contacts":
            self.contacts_page.refresh()
        elif PAGE_KEYS[index] == "logs":
            self.logs_page.refresh()

    def open_palette(self) -> None:
        palette = CommandPalette(self)
        actions = []
        for i, key in enumerate(PAGE_KEYS):
            actions.append((tr("cmd_go", page=tr(f"nav_{key}")),
                            lambda idx=i: self.navigate(idx)))
        actions.append((tr("cmd_toggle_theme"), self.toggle_theme))
        actions.append((tr("cmd_toggle_lang"), self.toggle_language))
        actions.append((tr("cmd_emergency"), self._toggle_emergency))
        actions.append((tr("cmd_backup"), self.settings_page._backup))
        actions.append((tr("cmd_open_exports"), lambda: open_path(str(self.paths.exports))))
        actions.append((tr("cmd_open_logs"), lambda: open_path(str(self.paths.logs))))
        actions.append((tr("cmd_open_data"), lambda: open_path(str(self.paths.root))))
        actions.append((tr("cmd_add_contact"), lambda: (self.navigate(4),
                                                        self.contacts_page._add())))
        actions.append((tr("cmd_extract"), lambda: self.chats_page._extract()))
        palette.set_actions(actions)
        palette.exec()

    # ------------------------------------------------------------- controls
    def toggle_theme(self) -> None:
        theme = "light" if self.settings.get("theme") == "dark" else "dark"
        self.settings.set("theme", theme)
        self._apply_theme(theme)

    def _apply_theme(self, theme: str) -> None:
        apply_theme(QApplication.instance(), theme)

    def toggle_language(self) -> None:
        lang = "ar" if self.settings.get("language") == "en" else "en"
        self.settings.set("language", lang)
        self._apply_language(lang)

    def _apply_language(self, lang: str) -> None:
        set_language(lang)
        app = QApplication.instance()
        app.setLayoutDirection(Qt.RightToLeft if is_rtl() else Qt.LeftToLeft)
        self.retranslate()

    def _toggle_emergency(self) -> None:
        if self.engine.is_emergency():
            if not confirm_dialog(self, tr("emergency_reset"), tr("emergency_cleared")):
                return
            self.engine.reset_emergency()
        else:
            self.engine.emergency_stop()

    def _on_emergency_changed(self, active: bool) -> None:
        self.emergency_side.setText(tr("emergency_reset") if active else tr("emergency_stop"))
        if active:
            self.toast.show_message(tr("emergency_active"))

    # ------------------------------------------------------------- engine events
    def _on_session(self, state: str) -> None:
        self.pill.set_state(state)

    def _on_engine_log(self, level: str, message: str) -> None:
        self.dashboard_page.refresh()

    def _on_task_finished(self, kind: str, summary: str) -> None:
        self.sender_page.on_task_finished(kind, summary)
        self.dashboard_page.refresh()
        if kind == "join_queue":
            self.toast.show_message(summary, 5000)

    def _on_task_failed(self, kind: str, error: str) -> None:
        self.sender_page.on_task_failed(kind, error)
        self.toast.show_message(tr("task_failed", task=kind, err=error), 5000)

    # ------------------------------------------------------------- i18n
    def retranslate(self) -> None:
        self.brand.setText(tr("app_title"))
        self.brand_sub.setText(tr("app_subtitle"))
        for i, key in enumerate(PAGE_KEYS):
            self.nav_buttons[i].setText(tr(f"nav_{key}"))
        self.emergency_side.setText(
            tr("emergency_reset") if self.engine.is_emergency() else tr("emergency_stop"))
        self.lang_btn.setText("EN" if self.settings.get("language") == "ar" else "ع")
        current = self.stack.currentIndex()
        self.page_title.setText(tr(f"nav_{PAGE_KEYS[current]}"))
        for page in self.pages:
            page.retranslate()

    def closeEvent(self, event) -> None:
        self.engine.shutdown()
        self.engine.wait(3000)
        super().closeEvent(event)
