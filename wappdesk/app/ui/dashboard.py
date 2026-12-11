"""Analytics dashboard: stat cards, safety risk gauge, 14-day chart, live activity feed."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QListWidget, QVBoxLayout,
                               QWidget)

from app.i18n import tr
from app.ui.widgets import BarChart, RiskGauge


def _card(title_key: str, value: str = "0") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("card")
    layout = QVBoxLayout(card)
    layout.setContentsMargins(16, 12, 16, 12)
    title = QLabel(tr(title_key))
    title.setObjectName("muted")
    val = QLabel(value)
    val.setObjectName("statValue")
    layout.addWidget(title)
    layout.addWidget(val)
    return card, val


class DashboardPage(QWidget):
    requestNavigate = Signal(str)

    def __init__(self, db, settings, engine, paths, parent=None) -> None:
        super().__init__(parent)
        self.db = db
        self.settings = settings
        self.engine = engine
        self.paths = paths

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        self.title = QLabel()
        self.title.setObjectName("h1")
        root.addWidget(self.title)

        cards = QHBoxLayout()
        self.card_contacts, self.v_contacts = _card("stat_contacts")
        self.card_joined, self.v_joined = _card("stat_groups_joined")
        self.card_queued, self.v_queued = _card("stat_groups_queued")
        self.card_today, self.v_today = _card("stat_messages_today")
        self.card_rate, self.v_rate = _card("stat_success_rate")
        for card in (self.card_contacts, self.card_joined, self.card_queued,
                     self.card_today, self.card_rate):
            cards.addWidget(card)
        root.addLayout(cards)

        mid = QHBoxLayout()
        risk_box = QFrame()
        risk_box.setObjectName("card")
        risk_layout = QVBoxLayout(risk_box)
        self.risk_title = QLabel()
        self.risk_title.setObjectName("h2")
        self.gauge = RiskGauge()
        risk_layout.addWidget(self.risk_title)
        risk_layout.addWidget(self.gauge, 1)
        mid.addWidget(risk_box, 1)

        chart_box = QFrame()
        chart_box.setObjectName("card")
        chart_layout = QVBoxLayout(chart_box)
        self.chart_title = QLabel()
        self.chart_title.setObjectName("h2")
        self.chart = BarChart()
        chart_layout.addWidget(self.chart_title)
        chart_layout.addWidget(self.chart, 1)
        mid.addWidget(chart_box, 2)
        root.addLayout(mid, 1)

        self.hint = QLabel()
        self.hint.setObjectName("muted")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        feed_box = QFrame()
        feed_box.setObjectName("card")
        feed_layout = QVBoxLayout(feed_box)
        self.feed_title = QLabel()
        self.feed_title.setObjectName("h2")
        self.feed = QListWidget()
        feed_layout.addWidget(self.feed_title)
        feed_layout.addWidget(self.feed)
        root.addWidget(feed_box, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._timer.start(15000)
        self.refresh()

    def _risk_assessment(self) -> tuple[int, str]:
        s = self.settings
        score, reasons = 5, []
        min_delay = float(s.get("min_delay_sec"))
        if min_delay < 5:
            score += 35
            reasons.append(f"min delay {min_delay:.0f}s < 5s")
        elif min_delay < 10:
            score += 15
            reasons.append(f"min delay {min_delay:.0f}s is tight")
        if int(s.get("batch_size")) > 50:
            score += 15
            reasons.append(f"batch size {s.get('batch_size')} > 50")
        if not s.get("working_hours_enabled"):
            score += 10
            reasons.append("no working-hours window")
        jpm = float(s.get("join_per_minute"))
        if jpm > 4:
            score += 25
            reasons.append(f"join pace {jpm:.1f}/min")
        elif jpm > 2:
            score += 10
            reasons.append(f"join pace {jpm:.1f}/min")
        failures = self.db.recent_failures(24)
        if failures > 20:
            score += 20
            reasons.append(f"{failures} failures in 24h")
        elif failures > 5:
            score += 10
            reasons.append(f"{failures} failures in 24h")
        today = self.db.messages_sent_today()
        if today > 300:
            score += 20
            reasons.append(f"{today} messages today")
        elif today > 150:
            score += 10
            reasons.append(f"{today} messages today")
        score = max(2, min(98, score))
        detail = ", ".join(reasons[:3]) if reasons else ""
        if score < 40:
            label = tr("risk_low")
        elif score < 70:
            label = tr("risk_medium")
        else:
            label = tr("risk_high")
        if detail:
            label = f"{label}  ({detail})"
        return score, label

    def refresh(self) -> None:
        self.v_contacts.setText(str(self.db.contact_count()))
        counts = self.db.group_status_counts()
        self.v_joined.setText(str(counts.get("Joined", 0)))
        self.v_queued.setText(str(counts.get("Queued", 0) + counts.get("Processing", 0)))
        self.v_today.setText(str(self.db.messages_sent_today()))
        self.v_rate.setText(f"{self.db.success_rate():.0f}%")
        score, label = self._risk_assessment()
        self.gauge.set_score(score, label)
        self.chart.set_data(self.db.sent_per_day(14))
        self.feed.clear()
        for row in self.db.activity(40):
            icon = {"INFO": "•", "WARNING": "▲", "ERROR": "✖"}.get(row["level"], "•")
            self.feed.addItem(f"{icon} [{row['ts'][11:19]}] {row['source']}: {row['message']}")

    def retranslate(self) -> None:
        self.title.setText(tr("dash_title"))
        self.risk_title.setText(tr("risk_gauge_title"))
        self.chart_title.setText(tr("chart_sent_14"))
        self.feed_title.setText(tr("recent_activity"))
        self.hint.setText(tr("session_hint"))
        self.refresh()
