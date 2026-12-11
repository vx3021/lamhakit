"""Signature UI components: risk gauge, bar chart, campaign timeline, status pill, toasts,
and the Ctrl+K command palette."""
from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QVBoxLayout, QWidget)

from app.i18n import tr
from app.theme import colors, status_color


class StatusPill(QLabel):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("pill")
        self.set_state("starting")

    def set_state(self, state: str) -> None:
        app_colors = colors(self)
        color = status_color(app_colors, state)
        self.setStyleSheet(
            f"background: {color}22; color: {color}; border: 1px solid {color}66;"
        )
        key = {
            "connected": "state_connected", "waiting_qr": "state_waiting_qr",
            "starting": "state_starting", "disconnected": "state_disconnected",
            "expired": "session_expired",
        }.get(state, "state_starting")
        self.setText(tr(key))


class RiskGauge(QWidget):
    """Signature widget: live account-safety risk dial with advice."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._score = 0
        self._label = tr("risk_low")
        self.setMinimumSize(230, 190)

    def set_score(self, score: int, label: str) -> None:
        self._score = max(0, min(100, int(score)))
        self._label = label
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = colors(self)
        w, h = self.width(), self.height()
        side = min(w, h - 34)
        rect = QRect(int((w - side) / 2), 8, side, side)
        start, span = 220 * 16, -260 * 16

        pen = QPen(QColor(c["line"]), 12, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(rect, start, span)

        color = c["ok"] if self._score < 40 else (c["warn"] if self._score < 70 else c["danger"])
        pen.setColor(QColor(color))
        p.setPen(pen)
        p.drawArc(rect, start, int(span * (self._score / 100.0)))

        p.setPen(QColor(c["text"]))
        f = QFont()
        f.setPointSize(22)
        f.setBold(True)
        p.setFont(f)
        p.drawText(rect.adjusted(0, int(side * 0.22), 0, 0), Qt.AlignHCenter, str(self._score))
        small = QFont()
        small.setPointSize(8)
        p.setFont(small)
        p.setPen(QColor(c["muted"]))
        p.drawText(rect.adjusted(0, int(side * 0.55), 0, 0), Qt.AlignHCenter, tr("risk_score"))
        p.setPen(QColor(color))
        p.drawText(QRect(0, h - 26, w, 22), Qt.AlignHCenter | Qt.TextWordWrap, self._label)
        p.end()


class BarChart(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._data: list[tuple[str, int]] = []
        self.setMinimumHeight(150)

    def set_data(self, data: list[tuple[str, int]]) -> None:
        self._data = data
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = colors(self)
        w, h = self.width(), self.height()
        p.setPen(QColor(c["muted"]))
        if not self._data or all(v == 0 for _, v in self._data):
            p.drawText(self.rect(), Qt.AlignCenter, tr("no_data"))
            p.end()
            return
        max_v = max(v for _, v in self._data) or 1
        n = len(self._data)
        gap = 8
        bw = max(6, (w - gap * (n + 1)) / n)
        area_h = h - 24
        f = QFont()
        f.setPointSize(7)
        p.setFont(f)
        for i, (day, v) in enumerate(self._data):
            x = gap + i * (bw + gap)
            bh = int(area_h * (v / max_v)) if v else 2
            p.setBrush(QColor(c["accent"] if v else c["line"]))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRect(int(x), int(h - 18 - bh), int(bw), bh), 3, 3)
            p.setPen(QColor(c["muted"]))
            p.drawText(QRect(int(x), h - 16, int(bw), 14), Qt.AlignCenter, day[5:])
        p.end()


class TimelineWidget(QWidget):
    """Signature widget: campaign timeline with a colored tick per recipient outcome."""

    COLORS = {
        "pending": "#8a92a5", "running": "#3b82f6", "sent": "#22c55e",
        "simulated": "#22d3ee", "failed": "#ef4444", "skipped": "#f59e0b",
    }

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._jobs: list[tuple[int, str]] = []
        self.setMinimumHeight(64)

    def set_jobs(self, jobs: list[tuple[int, str]]) -> None:
        self._jobs = jobs
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = colors(self)
        w, h = self.width(), self.height()
        p.fillRect(0, h // 2 - 2, w, 4, QColor(c["line"]))
        if not self._jobs:
            p.setPen(QColor(c["muted"]))
            p.drawText(self.rect(), Qt.AlignCenter, tr("no_data"))
            p.end()
            return
        n = len(self._jobs)
        step = w / max(n, 1)
        tick_w = max(3, min(14, step - 2))
        for i, (_, status) in enumerate(self._jobs):
            x = i * step + (step - tick_w) / 2
            color = QColor(self.COLORS.get(status, c["muted"]))
            height = 26 if status in ("pending",) else 40
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QRect(int(x), int(h / 2 - height / 2), int(tick_w), height), 2, 2)
        p.end()


class Toast(QLabel):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setStyleSheet("padding: 10px 18px; border-radius: 10px; font-weight: 600;")
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, text: str, seconds: int = 3200) -> None:
        self.setText(text)
        self.adjustSize()
        parent = self.parentWidget()
        if parent is not None:
            x = (parent.width() - self.width()) // 2
            self.move(max(12, x), 16)
        self.show()
        self.raise_()
        self._timer.start(seconds)


class CommandPalette(QDialog):
    """Signature widget: Ctrl+K fuzzy command palette."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("palette_title"))
        self.setModal(True)
        self.resize(460, 320)
        self._actions: list[tuple[str, object]] = []
        layout = QVBoxLayout(self)
        self.input = QLineEdit()
        self.input.setPlaceholderText(tr("palette_hint"))
        self.list = QListWidget()
        layout.addWidget(self.input)
        layout.addWidget(self.list)
        self.input.textChanged.connect(self._filter)
        self.list.itemActivated.connect(self._run)
        self.input.setFocus()

    def set_actions(self, actions: list[tuple[str, object]]) -> None:
        self._actions = actions
        self._filter("")

    def _filter(self, text: str) -> None:
        self.list.clear()
        low = text.lower()
        for label, fn in self._actions:
            if low in label.lower():
                item = QListWidgetItem(label)
                item.setData(Qt.UserRole, fn)
                self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run(self, item: QListWidgetItem) -> None:
        fn = item.data(Qt.UserRole)
        self.accept()
        if callable(fn):
            fn()

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            item = self.list.currentItem()
            if item is not None:
                self._run(item)
            return
        if event.key() == Qt.Key_Escape:
            self.reject()
            return
        super().keyPressEvent(event)


def confirm_dialog(parent, title: str, text: str) -> bool:
    from PySide6.QtWidgets import QMessageBox
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


def open_path(path: str) -> None:
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtCore import QUrl
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
