"""Dual QSS themes (dark / light) with a shared design system."""
from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication

DARK = {
    "bg": "#12141a", "bg2": "#181b23", "bg3": "#20242f", "panel": "#1b1e28",
    "text": "#e8eaf0", "muted": "#9aa1b2", "line": "#2a2f3d",
    "accent": "#25d366", "accent_dim": "#1da851", "accent_text": "#08110b",
    "danger": "#ef4444", "warn": "#f59e0b", "ok": "#22c55e",
    "sel": "#25d36622", "sidebar": "#141720", "header": "#141720",
}

LIGHT = {
    "bg": "#f3f5f9", "bg2": "#ffffff", "bg3": "#e8ebf2", "panel": "#ffffff",
    "text": "#1b1f2a", "muted": "#5c6577", "line": "#d8dde7",
    "accent": "#128c7e", "accent_dim": "#0f7263", "accent_text": "#ffffff",
    "danger": "#dc2626", "warn": "#b45309", "ok": "#15803d",
    "sel": "#128c7e1a", "sidebar": "#eef1f7", "header": "#eef1f7",
}


def _qss(c: dict) -> str:
    return f"""
* {{ font-family: 'Segoe UI', 'Tahoma', sans-serif; font-size: 13px; color: {c['text']}; }}
QMainWindow, QDialog {{ background: {c['bg']}; }}
QWidget#sidebar {{ background: {c['sidebar']}; border-right: 1px solid {c['line']}; }}
QWidget#header {{ background: {c['header']}; border-bottom: 1px solid {c['line']}; }}
QLabel {{ background: transparent; }}
QLabel#h1 {{ font-size: 21px; font-weight: 700; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {c['muted']}; }}
QLabel#pill {{ border-radius: 11px; padding: 3px 12px; font-weight: 600; }}
QLabel#card {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 10px; }}
QLabel#statValue {{ font-size: 24px; font-weight: 800; }}
QPushButton {{ background: {c['bg3']}; border: 1px solid {c['line']}; border-radius: 8px;
  padding: 7px 14px; font-weight: 600; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QPushButton#navBtn {{ text-align: left; padding: 10px 16px; border: none; border-radius: 8px;
  background: transparent; color: {c['muted']}; font-size: 14px; }}
QPushButton#navBtn:hover {{ background: {c['bg3']}; color: {c['text']}; }}
QPushButton#navBtn:checked {{ background: {c['sel']}; color: {c['accent']}; font-weight: 700; }}
QPushButton#accent {{ background: {c['accent']}; color: {c['accent_text']}; border: none; }}
QPushButton#accent:hover {{ background: {c['accent_dim']}; }}
QPushButton#danger {{ background: {c['danger']}; color: #ffffff; border: none;
  font-weight: 800; letter-spacing: 1px; }}
QPushButton#danger:hover {{ background: #b91c1c; }}
QPushButton#outlineDanger {{ background: transparent; color: {c['danger']};
  border: 1px solid {c['danger']}; }}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit {{
  background: {c['bg2']}; border: 1px solid {c['line']}; border-radius: 8px; padding: 6px 10px;
  selection-background-color: {c['accent']}; }}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QTimeEdit:focus {{ border-color: {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c['bg2']}; border: 1px solid {c['line']};
  selection-background-color: {c['sel']}; selection-color: {c['text']}; }}
QTableWidget {{ background: {c['bg2']}; border: 1px solid {c['line']}; border-radius: 8px;
  gridline-color: {c['line']}; alternate-background-color: {c['bg3']}; }}
QHeaderView::section {{ background: {c['bg3']}; color: {c['muted']}; font-weight: 700;
  border: none; border-bottom: 1px solid {c['line']}; padding: 8px; }}
QTableWidget::item {{ padding: 4px 8px; }}
QTableWidget::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {c['muted']}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['line']}; border-radius: 5px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QGroupBox {{ background: {c['panel']}; border: 1px solid {c['line']}; border-radius: 10px;
  margin-top: 12px; padding-top: 8px; font-weight: 700; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: {c['accent']}; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 5px;
  border: 1px solid {c['line']}; background: {c['bg2']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}
QProgressBar {{ background: {c['bg3']}; border: 1px solid {c['line']}; border-radius: 8px;
  text-align: center; font-weight: 700; height: 20px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 7px; }}
QListWidget {{ background: {c['bg2']}; border: 1px solid {c['line']}; border-radius: 8px; }}
QListWidget::item {{ padding: 6px 10px; }}
QListWidget::item:selected {{ background: {c['sel']}; color: {c['text']}; }}
QToolTip {{ background: {c['bg3']}; color: {c['text']}; border: 1px solid {c['line']};
  padding: 4px 8px; border-radius: 6px; }}
QDialog {{ background: {c['bg2']}; }}
QTimeEdit {{ font-variant-numeric: tabular-nums; }}
"""


def apply_theme(app: QApplication, theme_name: str) -> None:
    c = DARK if theme_name == "dark" else LIGHT
    app.setProperty("theme_colors", c)
    app.setStyleSheet(_qss(c))


def colors(app: QApplication) -> dict:
    c = app.property("theme_colors")
    return c if isinstance(c, dict) else DARK


def status_color(c: dict, state: str) -> str:
    return {
        "connected": c["ok"],
        "waiting_qr": c["warn"],
        "starting": c["muted"],
        "expired": c["warn"],
        "disconnected": c["danger"],
    }.get(state, c["muted"])


def blend(hex_color: str, alpha: int) -> QColor:
    col = QColor(hex_color)
    col.setAlpha(alpha)
    return col
