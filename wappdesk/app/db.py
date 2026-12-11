"""SQLite persistence layer: contacts, groups, campaigns, join/send queues, chats, logs, stats."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def today_iso() -> str:
    return datetime.now().date().isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    phone TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT '',
    custom_fields TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT '',
    dnc INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS blacklist (
    phone TEXT PRIMARY KEY,
    reason TEXT NOT NULL DEFAULT '',
    added_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL DEFAULT '',
    identifier TEXT NOT NULL DEFAULT '',
    invite_url TEXT NOT NULL UNIQUE,
    invite_code TEXT NOT NULL UNIQUE,
    member_count INTEGER,
    status TEXT NOT NULL DEFAULT 'Imported',
    source TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    run_after TEXT,
    last_attempt_at TEXT,
    joined_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    template TEXT NOT NULL DEFAULT '',
    attachment_path TEXT NOT NULL DEFAULT '',
    dry_run INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'draft',
    created_at TEXT NOT NULL,
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS send_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
    contact_id INTEGER,
    phone TEXT NOT NULL,
    rendered_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending',
    error TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    sent_at TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'contact',
    member_count INTEGER,
    first_seen TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS activity_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL DEFAULT 'INFO',
    source TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_send_jobs_campaign ON send_jobs(campaign_id, status);
CREATE INDEX IF NOT EXISTS idx_groups_status ON groups(status, run_after);
CREATE INDEX IF NOT EXISTS idx_log_ts ON activity_log(ts DESC);
"""

GROUP_STATUSES = (
    "Imported", "Queued", "Processing", "Joined", "WaitingApproval", "Expired", "Failed", "Skipped",
)


class Database:
    def __init__(self, path) -> None:
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.executescript(SCHEMA)
            self.conn.commit()
        self.reset_processing()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def execute(self, sql: str, params: tuple = ()) -> None:
        with self.lock:
            self.conn.execute(sql, params)
            self.conn.commit()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def query_one(self, sql: str, params: tuple = ()):
        with self.lock:
            return self.conn.execute(sql, params).fetchone()

    def reset_processing(self) -> None:
        self.execute("UPDATE groups SET status='Queued' WHERE status='Processing'")
        self.execute("UPDATE send_jobs SET status='pending' WHERE status='running'")

    # ---------- activity log ----------
    def log(self, level: str, source: str, message: str) -> None:
        try:
            self.execute(
                "INSERT INTO activity_log(ts, level, source, message) VALUES (?,?,?,?)",
                (now_iso(), level, source, message[:2000]),
            )
        except Exception:
            pass

    def activity(self, limit: int = 300, level: str = "", search: str = "") -> list[sqlite3.Row]:
        sql = "SELECT * FROM activity_log WHERE 1=1"
        params: list = []
        if level:
            sql += " AND level=?"
            params.append(level)
        if search:
            sql += " AND message LIKE ?"
            params.append(f"%{search}%")
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return self.query(sql, tuple(params))

    def clear_activity(self) -> None:
        self.execute("DELETE FROM activity_log")

    # ---------- contacts ----------
    def add_contact(self, name: str, phone: str, category: str = "", custom: dict | None = None,
                    notes: str = "", dnc: bool = False) -> int:
        phone = phone.strip()
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO contacts(name, phone, category, custom_fields, notes, dnc, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (name, phone, category, json.dumps(custom or {}, ensure_ascii=False), notes,
                 1 if dnc else 0, now_iso(), now_iso()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def update_contact(self, contact_id: int, name: str, phone: str, category: str,
                       custom: dict, notes: str, dnc: bool) -> None:
        self.execute(
            "UPDATE contacts SET name=?, phone=?, category=?, custom_fields=?, notes=?, dnc=?, updated_at=?"
            " WHERE id=?",
            (name, phone, category, json.dumps(custom or {}, ensure_ascii=False), notes,
             1 if dnc else 0, now_iso(), contact_id),
        )

    def delete_contacts(self, ids: list[int]) -> None:
        with self.lock:
            self.conn.executemany("DELETE FROM contacts WHERE id=?", [(i,) for i in ids])
            self.conn.commit()

    def set_dnc(self, contact_id: int, dnc: bool) -> None:
        self.execute("UPDATE contacts SET dnc=?, updated_at=? WHERE id=?",
                     (1 if dnc else 0, now_iso(), contact_id))

    def contacts(self, search: str = "", category: str = "") -> list[sqlite3.Row]:
        sql, params = "SELECT * FROM contacts WHERE 1=1", []
        if search:
            sql += " AND (name LIKE ? OR phone LIKE ? OR notes LIKE ?)"
            params += [f"%{search}%"] * 3
        if category:
            sql += " AND category=?"
            params.append(category)
        sql += " ORDER BY name COLLATE NOCASE"
        return self.query(sql, tuple(params))

    def categories(self) -> list[str]:
        rows = self.query("SELECT DISTINCT category FROM contacts WHERE category<>'' ORDER BY category")
        return [r["category"] for r in rows]

    def contact(self, contact_id: int):
        return self.query_one("SELECT * FROM contacts WHERE id=?", (contact_id,))

    def is_blocked(self, phone: str) -> bool:
        row = self.query_one("SELECT 1 FROM blacklist WHERE phone=?", (phone,))
        if row:
            return True
        row = self.query_one("SELECT 1 FROM contacts WHERE phone=? AND dnc=1", (phone,))
        return row is not None

    def blacklist(self) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM blacklist ORDER BY added_at DESC")

    def blacklist_add(self, phone: str, reason: str = "") -> None:
        self.execute("INSERT OR REPLACE INTO blacklist(phone, reason, added_at) VALUES (?,?,?)",
                     (phone, reason, now_iso()))

    def blacklist_remove(self, phone: str) -> None:
        self.execute("DELETE FROM blacklist WHERE phone=?", (phone,))

    def duplicate_contact_groups(self) -> list[list[sqlite3.Row]]:
        rows = self.query(
            "SELECT * FROM contacts ORDER BY phone, id"
        )
        by_phone: dict[str, list] = {}
        for r in rows:
            key = (r["phone"] or "").lstrip("+").lstrip("0") or (r["phone"] or "")
            by_phone.setdefault(key, []).append(r)
        return [g for g in by_phone.values() if len(g) > 1]

    # ---------- groups ----------
    def upsert_group(self, invite_url: str, invite_code: str, source: str,
                     name: str = "", member_count=None) -> int:
        with self.lock:
            row = self.query_one("SELECT id FROM groups WHERE invite_code=?", (invite_code,))
            if row:
                self.conn.execute(
                    "UPDATE groups SET name=CASE WHEN name='' THEN ? ELSE name END,"
                    " member_count=COALESCE(?, member_count), source=CASE WHEN source='' THEN ? ELSE source END,"
                    " updated_at=? WHERE id=?",
                    (name, member_count, source, now_iso(), row["id"]),
                )
                self.conn.commit()
                return int(row["id"])
            cur = self.conn.execute(
                "INSERT INTO groups(name, invite_url, invite_code, member_count, status, source,"
                " created_at, updated_at) VALUES (?,?,?,?,'Imported',?,?,?)",
                (name, invite_url, invite_code, member_count, source, now_iso(), now_iso()),
            )
            self.conn.commit()
            return int(cur.lastrowid)

    def update_group(self, group_id: int, **fields) -> None:
        allowed = ("name", "identifier", "member_count", "status", "notes", "run_after",
                   "last_attempt_at", "joined_at")
        sets, params = [], []
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k}=?")
                params.append(v)
        if not sets:
            return
        sets.append("updated_at=?")
        params.append(now_iso())
        params.append(group_id)
        self.execute(f"UPDATE groups SET {', '.join(sets)} WHERE id=?", tuple(params))

    def delete_groups(self, ids: list[int]) -> None:
        with self.lock:
            self.conn.executemany("DELETE FROM groups WHERE id=?", [(i,) for i in ids])
            self.conn.commit()

    def groups(self, status: str = "", search: str = "", ids: list[int] | None = None) -> list[sqlite3.Row]:
        sql, params = "SELECT * FROM groups WHERE 1=1", []
        if status:
            sql += " AND status=?"
            params.append(status)
        if search:
            sql += " AND (name LIKE ? OR invite_url LIKE ? OR notes LIKE ?)"
            params += [f"%{search}%"] * 3
        if ids:
            sql += f" AND id IN ({','.join('?' * len(ids))})"
            params += list(ids)
        sql += " ORDER BY id"
        return self.query(sql, tuple(params))

    def group(self, group_id: int):
        return self.query_one("SELECT * FROM groups WHERE id=?", (group_id,))

    def claim_next_join(self) -> sqlite3.Row | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM groups WHERE status='Queued' AND (run_after IS NULL OR run_after<=?)"
                " ORDER BY id LIMIT 1", (now_iso(),),
            ).fetchone()
            if not row:
                return None
            self.conn.execute(
                "UPDATE groups SET status='Processing', updated_at=? WHERE id=?", (now_iso(), row["id"])
            )
            self.conn.commit()
            return row

    def queue_groups(self, ids: list[int]) -> int:
        n = 0
        for gid in ids:
            row = self.query_one("SELECT status FROM groups WHERE id=?", (gid,))
            if row and row["status"] not in ("Joined",):
                self.update_group(gid, status="Queued", run_after=None)
                n += 1
        return n

    def requeue_interrupted(self) -> int:
        self.reset_processing()
        return int(self.query_one("SELECT COUNT(*) c FROM groups WHERE status='Queued'")["c"])

    def joins_attempted_today(self) -> int:
        row = self.query_one(
            "SELECT COUNT(*) c FROM groups WHERE last_attempt_at>=?", (today_iso(),)
        )
        return int(row["c"])

    def group_status_counts(self) -> dict[str, int]:
        rows = self.query("SELECT status, COUNT(*) c FROM groups GROUP BY status")
        return {r["status"]: int(r["c"]) for r in rows}

    # ---------- campaigns / send jobs ----------
    def create_campaign(self, name: str, template: str, attachment_path: str, dry_run: bool,
                        jobs: list[dict]) -> int:
        with self.lock:
            cur = self.conn.execute(
                "INSERT INTO campaigns(name, template, attachment_path, dry_run, status, created_at)"
                " VALUES (?,?,?,?, 'running', ?)",
                (name, template, attachment_path, 1 if dry_run else 0, now_iso()),
            )
            cid = int(cur.lastrowid)
            for j in jobs:
                self.conn.execute(
                    "INSERT INTO send_jobs(campaign_id, contact_id, phone, rendered_text, created_at)"
                    " VALUES (?,?,?,?,?)",
                    (cid, j.get("contact_id"), j["phone"], j.get("rendered_text", ""), now_iso()),
                )
            self.conn.commit()
            return cid

    def pending_jobs(self, campaign_id: int) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM send_jobs WHERE campaign_id=? AND status IN ('pending','running')"
            " ORDER BY id", (campaign_id,),
        )

    def job_count(self, campaign_id: int) -> dict[str, int]:
        rows = self.query(
            "SELECT status, COUNT(*) c FROM send_jobs WHERE campaign_id=? GROUP BY status",
            (campaign_id,),
        )
        return {r["status"]: int(r["c"]) for r in rows}

    def claim_job(self, job_id: int) -> bool:
        with self.lock:
            cur = self.conn.execute(
                "UPDATE send_jobs SET status='running', attempts=attempts+1 WHERE id=? AND status='pending'",
                (job_id,),
            )
            self.conn.commit()
            return cur.rowcount == 1

    def finish_job(self, job_id: int, status: str, error: str = "") -> None:
        sent_at = now_iso() if status in ("sent", "simulated") else None
        if sent_at is None:
            self.execute("UPDATE send_jobs SET status=?, error=? WHERE id=?", (status, error, job_id))
        else:
            self.execute(
                "UPDATE send_jobs SET status=?, error='', sent_at=? WHERE id=?",
                (status, sent_at, job_id),
            )

    def finish_campaign(self, campaign_id: int, status: str = "finished") -> None:
        self.execute("UPDATE campaigns SET status=?, finished_at=? WHERE id=?",
                     (status, now_iso(), campaign_id))

    def campaigns(self, limit: int = 50) -> list[sqlite3.Row]:
        return self.query("SELECT * FROM campaigns ORDER BY id DESC LIMIT ?", (limit,))

    def campaign(self, campaign_id: int):
        return self.query_one("SELECT * FROM campaigns WHERE id=?", (campaign_id,))

    def open_campaigns(self) -> list[sqlite3.Row]:
        rows = self.query("SELECT id, name, dry_run FROM campaigns WHERE status='running' ORDER BY id")
        return rows

    # ---------- chats (extractor) ----------
    def upsert_chat(self, title: str, kind: str, member_count=None) -> None:
        title = title.strip()
        if not title:
            return
        with self.lock:
            self.conn.execute(
                "INSERT INTO chats(title, kind, member_count, first_seen, updated_at)"
                " VALUES (?,?,?,?,?) ON CONFLICT(title) DO UPDATE SET"
                " kind=excluded.kind, member_count=COALESCE(excluded.member_count, member_count),"
                " updated_at=excluded.updated_at",
                (title, kind, member_count, now_iso(), now_iso()),
            )
            self.conn.commit()

    def chats(self, kind: str = "", search: str = "") -> list[sqlite3.Row]:
        sql, params = "SELECT * FROM chats WHERE 1=1", []
        if kind:
            sql += " AND kind=?"
            params.append(kind)
        if search:
            sql += " AND title LIKE ?"
            params.append(f"%{search}%")
        sql += " ORDER BY title COLLATE NOCASE"
        return self.query(sql, tuple(params))

    def set_chat_kind(self, chat_id: int, kind: str) -> None:
        self.execute("UPDATE chats SET kind=?, updated_at=? WHERE id=?", (kind, now_iso(), chat_id))

    def delete_chats(self, ids: list[int]) -> None:
        with self.lock:
            self.conn.executemany("DELETE FROM chats WHERE id=?", [(i,) for i in ids])
            self.conn.commit()

    # ---------- stats / dashboard ----------
    def contact_count(self) -> int:
        return int(self.query_one("SELECT COUNT(*) c FROM contacts")["c"])

    def dnc_count(self) -> int:
        return int(self.query_one("SELECT COUNT(*) c FROM contacts WHERE dnc=1")["c"])

    def chat_counts(self) -> dict[str, int]:
        rows = self.query("SELECT kind, COUNT(*) c FROM chats GROUP BY kind")
        return {r["kind"]: int(r["c"]) for r in rows}

    def messages_sent_today(self) -> int:
        row = self.query_one(
            "SELECT COUNT(*) c FROM send_jobs WHERE status IN ('sent','simulated') AND sent_at>=?",
            (today_iso(),),
        )
        return int(row["c"])

    def messages_total(self) -> int:
        row = self.query_one("SELECT COUNT(*) c FROM send_jobs WHERE status IN ('sent','simulated')")
        return int(row["c"])

    def sent_per_day(self, days: int = 14) -> list[tuple[str, int]]:
        start = (datetime.now() - timedelta(days=days - 1)).date().isoformat()
        rows = self.query(
            "SELECT substr(sent_at,1,10) d, COUNT(*) c FROM send_jobs"
            " WHERE status IN ('sent','simulated') AND sent_at>=? GROUP BY d ORDER BY d",
            (start,),
        )
        by_day = {r["d"]: int(r["c"]) for r in rows}
        out = []
        for i in range(days):
            d = (datetime.now() - timedelta(days=days - 1 - i)).date().isoformat()
            out.append((d, by_day.get(d, 0)))
        return out

    def recent_failures(self, hours: int = 24) -> int:
        start = (datetime.now() - timedelta(hours=hours)).isoformat(timespec="seconds")
        row = self.query_one(
            "SELECT COUNT(*) c FROM send_jobs WHERE status='failed' AND created_at>=?", (start,)
        )
        return int(row["c"])

    def success_rate(self) -> float:
        row = self.query_one(
            "SELECT COUNT(*) total, SUM(CASE WHEN status IN ('sent','simulated') THEN 1 ELSE 0 END) ok"
            " FROM send_jobs WHERE status IN ('sent','simulated','failed')"
        )
        total = int(row["total"] or 0)
        ok = int(row["ok"] or 0)
        return (ok / total * 100.0) if total else 100.0

    # ---------- backup / restore ----------
    def backup_to(self, dest_path) -> None:
        with self.lock:
            dest = sqlite3.connect(str(dest_path))
            with dest:
                self.conn.backup(dest)
            dest.close()

    def restore_from(self, src_path) -> None:
        src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)
        try:
            check = src.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise ValueError(f"Corrupt backup file: {check}")
            with self.lock:
                src.backup(self.conn)
                self.conn.commit()
        finally:
            src.close()
        self.reset_processing()
