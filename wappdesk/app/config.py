"""WAppDesk paths, constants and persistent settings (all user data lives in %APPDATA%)."""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

APP_NAME = "WAppDesk"
APP_VERSION = "1.0.0"
BUNDLE_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_SETTINGS = {
    "language": "en",
    "theme": "dark",
    "min_delay_sec": 8,
    "max_delay_sec": 20,
    "batch_size": 25,
    "batch_cooldown_sec": 180,
    "session_message_limit": 120,
    "type_min_ms": 45,
    "type_max_ms": 150,
    "working_hours_enabled": False,
    "work_start": "09:00",
    "work_end": "18:00",
    "join_per_minute": 2,
    "join_daily_cap": 40,
    "join_batch_size": 20,
    "join_batch_cooldown_sec": 600,
    "attach_wait_sec": 30,
}


class Paths:
    def __init__(self) -> None:
        base = os.environ.get("APPDATA") or str(Path.home() / ".wappdesk")
        self.root = Path(base) / APP_NAME
        self.data = self.root / "data"
        self.profile = self.root / "browser_profile"
        self.exports = self.root / "exports"
        self.logs = self.root / "logs"
        self.backups = self.root / "backups"
        for d in (self.data, self.profile, self.exports, self.logs, self.backups):
            d.mkdir(parents=True, exist_ok=True)
        self.db = self.data / "wappdesk.db"
        self.selectors = self.root / "selectors.json"
        self.settings_file = self.root / "settings.json"
        self.log_file = self.logs / "wappdesk.log"
        self._ensure_selectors()

    def _ensure_selectors(self) -> None:
        bundled = BUNDLE_ROOT / "selectors.json"
        if not self.selectors.exists():
            if bundled.exists():
                self.selectors.write_text(bundled.read_text(encoding="utf-8"), encoding="utf-8")
            else:
                self.selectors.write_text("{}\n", encoding="utf-8")

    def load_selectors(self) -> dict:
        try:
            data = json.loads(self.selectors.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}


class Settings:
    def __init__(self, paths: Paths) -> None:
        self.paths = paths
        self._lock = threading.RLock()
        self._data = dict(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> None:
        with self._lock:
            try:
                stored = json.loads(self.paths.settings_file.read_text(encoding="utf-8"))
                if isinstance(stored, dict):
                    self._data.update(stored)
            except Exception:
                pass

    def save(self) -> None:
        with self._lock:
            self.paths.settings_file.write_text(
                json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8"
            )

    def get(self, key: str, default=None):
        with self._lock:
            return self._data.get(key, DEFAULT_SETTINGS.get(key, default))

    def set(self, key: str, value) -> None:
        with self._lock:
            self._data[key] = value
        self.save()

    def update(self, values: dict) -> None:
        with self._lock:
            self._data.update(values)
        self.save()

    def as_dict(self) -> dict:
        with self._lock:
            return dict(self._data)


def normalize_phone(raw: str) -> str:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit() or ch == "+")
    if digits.startswith("+"):
        return "+" + digits[1:].lstrip("+")
    cleaned = digits.lstrip("+")
    return cleaned
