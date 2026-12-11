"""Automation engine: one dedicated worker thread owns the Selenium session, monitors
session health, and executes sender / joiner / extractor tasks with crash-proof state."""
from __future__ import annotations

import queue
import random
import time
import traceback
from datetime import datetime, timedelta

from PySide6.QtCore import QThread, Signal
from selenium import webdriver
from selenium.common.exceptions import WebDriverException

from app.automation import wa_ops
from app.automation.locators import BUILTIN_SELECTORS, resolve
from app.db import now_iso, today_iso
from app.i18n import tr


class AutomationEngine(QThread):
    sessionChanged = Signal(str)
    taskStarted = Signal(str)
    taskProgress = Signal(dict)
    taskFinished = Signal(str, str)
    taskFailed = Signal(str, str)
    logMsg = Signal(str, str)
    manualReview = Signal(int, str, str, int)
    extractDone = Signal(list)
    emergencyChanged = Signal(bool)

    WHATSAPP_URL = "https://web.whatsapp.com"

    def __init__(self, db, settings, paths) -> None:
        super().__init__()
        self.db = db
        self.settings = settings
        self.paths = paths
        self.selectors = {**BUILTIN_SELECTORS, **paths.load_selectors()}
        self.driver = None
        self._tasks: "queue.Queue[dict]" = queue.Queue()
        self._stop = False
        self._emergency = False
        self._was_connected = False
        self._messages_this_session = 0

    # ------------------------------------------------------------------ control
    def sels(self, key: str) -> list[str]:
        return resolve(self.selectors, key)

    def stop_flag(self) -> bool:
        return self._stop or self._emergency

    def submit(self, task: dict) -> str:
        if self._emergency:
            return "offline"
        if self._stop:
            return "offline"
        self._tasks.put(task)
        return "ok"

    def emergency_stop(self) -> None:
        self._emergency = True
        with self._tasks.mutex:
            self._tasks.queue.clear()
        self.db.log("WARNING", "engine", tr("emergency_pressed"))
        self.logMsg.emit("WARNING", tr("emergency_pressed"))
        self.emergencyChanged.emit(True)
        self.sessionChanged.emit("disconnected")

    def reset_emergency(self) -> None:
        self._emergency = False
        self.db.log("INFO", "engine", tr("emergency_cleared"))
        self.logMsg.emit("INFO", tr("emergency_cleared"))
        self.emergencyChanged.emit(False)

    def is_emergency(self) -> bool:
        return self._emergency

    def shutdown(self) -> None:
        self._stop = True
        with self._tasks.mutex:
            self._tasks.queue.clear()

    # ------------------------------------------------------------------ browser
    def _browser_options(self, edge: bool):
        opts = webdriver.EdgeOptions() if edge else webdriver.ChromeOptions()
        opts.add_argument(f"--user-data-dir={self.paths.profile / ('edge' if edge else 'chrome')}")
        opts.add_argument("--lang=en-US")
        opts.add_argument("--accept-lang=en-US")
        opts.add_argument("--window-size=1380,900")
        opts.add_argument("--mute-audio")
        opts.add_argument("--no-first-run")
        opts.add_argument("--disable-crash-reporter")
        opts.add_experimental_option("prefs",
                                     {"profile.default_content_setting_values.notifications": 2})
        opts.add_experimental_option("excludeSwitches", ["enable-automation"])
        return opts

    def _launch_browser(self):
        errors = []
        for edge in (False, True):
            try:
                self.logMsg.emit("INFO", tr("browser_launching"))
                if edge:
                    driver = webdriver.Edge(options=self._browser_options(True))
                else:
                    driver = webdriver.Chrome(options=self._browser_options(False))
                driver.set_page_load_timeout(90)
                driver.set_window_size(1380, 900)
                driver.get(self.WHATSAPP_URL)
                return driver
            except Exception as exc:
                errors.append(f"{'Edge' if edge else 'Chrome'}: {exc}")
        raise RuntimeError("; ".join(errors))

    def _recover_browser(self) -> bool:
        try:
            if self.driver is not None:
                self.driver.quit()
        except Exception:
            pass
        self.driver = None
        self.sessionChanged.emit("disconnected")
        for _ in range(30):
            if self.stop_flag():
                return False
            time.sleep(1.0)
        try:
            self.driver = self._launch_browser()
            self._was_connected = False
            return True
        except Exception as exc:
            self.db.log("ERROR", "engine", tr("browser_failed", err=exc))
            self.logMsg.emit("ERROR", tr("browser_failed", err=exc))
            return False

    # ------------------------------------------------------------------ session
    def _check_session(self, interactive: bool = True) -> bool:
        if self.driver is None:
            return False
        try:
            state = wa_ops.detect_state(self.driver, self.selectors)
        except WebDriverException:
            state = "disconnected"
        if state == "connected":
            if not self._was_connected:
                self._was_connected = True
                self.logMsg.emit("INFO", tr("state_connected"))
            self.sessionChanged.emit("connected")
            return True
        if state == "waiting_qr":
            emitted = "expired" if self._was_connected else "waiting_qr"
            self._was_connected = False
            self.sessionChanged.emit(emitted)
            if interactive:
                self.logMsg.emit("WARNING", tr("session_paused"))
        elif state == "disconnected":
            self._was_connected = False
            self.sessionChanged.emit("disconnected")
        return False

    def _wait_connected(self) -> bool:
        """Block until the session is connected again, or stop/emergency fires."""
        paused_announced = False
        while not self.stop_flag():
            if self._check_session(interactive=not paused_announced):
                if paused_announced:
                    self.logMsg.emit("INFO", tr("session_resumed"))
                return True
            paused_announced = True
            time.sleep(5.0)
        return False

    def _ensure_session(self) -> bool:
        if self.driver is None:
            return False
        if self._check_session(interactive=True):
            return True
        return self._wait_connected()

    # ------------------------------------------------------------------ helpers
    def _sleep(self, seconds: float, phase: str = "") -> bool:
        """Interruptible sleep. Returns False if stop/emergency fired."""
        deadline = time.time() + seconds
        while time.time() < deadline:
            if self.stop_flag():
                return False
            remaining = int(deadline - time.time())
            self.taskProgress.emit({"phase": phase, "wait_remaining": remaining})
            time.sleep(min(0.5, max(0.05, deadline - time.time())))
        return True

    def _wait_working_hours(self) -> bool:
        if not self.settings.get("working_hours_enabled"):
            return True
        fmt = "%H:%M"
        try:
            start = datetime.strptime(str(self.settings.get("work_start")), fmt).time()
            end = datetime.strptime(str(self.settings.get("work_end")), fmt).time()
        except (ValueError, TypeError):
            return True
        while not self.stop_flag():
            now = datetime.now().time()
            if start <= end:
                inside = start <= now <= end
                next_start = datetime.combine(datetime.now().date(), start)
            else:
                inside = now >= start or now <= end
                next_start = datetime.combine(datetime.now().date(), start)
                if now > end:
                    next_start += timedelta(days=1)
            if inside:
                return True
            until = next_start.strftime("%H:%M")
            self.taskProgress.emit({"phase": "working_hours", "until": until})
            time.sleep(15.0)
        return False

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        self.db.log("INFO", "engine", tr("browser_launching"))
        try:
            self.driver = self._launch_browser()
        except Exception as exc:
            self.db.log("ERROR", "engine", tr("browser_failed", err=exc))
            self.logMsg.emit("ERROR", tr("browser_failed", err=exc))
            self.sessionChanged.emit("disconnected")
        while not self._stop:
            if self._emergency:
                self.taskProgress.emit({"phase": "emergency"})
                time.sleep(0.5)
                continue
            if self.driver is None:
                if not self._recover_browser():
                    continue
            try:
                task = self._tasks.get(timeout=1.5)
            except queue.Empty:
                if self.driver is not None:
                    self._check_session(interactive=False)
                continue
            self._run_task(task)
        if self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def _run_task(self, task: dict) -> None:
        kind = task.get("kind", "")
        self.taskStarted.emit(kind)
        self.db.log("INFO", "engine", tr("task_started", task=kind))
        try:
            if kind == "send_campaign":
                summary = self._task_send_campaign(task)
            elif kind == "join_queue":
                summary = self._task_join_queue(task)
            elif kind == "open_invite":
                summary = self._task_open_invite(task)
            elif kind == "extract_chats":
                summary = self._task_extract_chats(task)
            else:
                summary = "unknown task"
            self.taskFinished.emit(kind, summary)
            self.db.log("INFO", "engine", tr("task_finished", task=kind, result=summary))
        except WebDriverException as exc:
            if self.stop_flag():
                self.taskFinished.emit(kind, tr("campaign_stopped"))
            else:
                self.taskFailed.emit(kind, str(exc))
                self.db.log("ERROR", "engine", tr("task_failed", task=kind, err=exc))
        except Exception as exc:
            self.taskFailed.emit(kind, str(exc))
            self.db.log("ERROR", "engine",
                        tr("task_failed", task=kind, err=exc) + " " + traceback.format_exc()[-800:])
        finally:
            self.taskProgress.emit({"phase": "idle"})

    # ------------------------------------------------------------------ sender
    def _task_send_campaign(self, task: dict) -> str:
        campaign_id = int(task["payload"]["campaign_id"])
        dry_run = bool(task["payload"].get("dry_run"))
        attachment = str(task["payload"].get("attachment") or "")
        sels = self.selectors
        sent = failed = skipped = 0
        batch_done = 0

        while not self.stop_flag():
            jobs = self.db.pending_jobs(campaign_id)
            if not jobs:
                break
            job = jobs[0]
            if not self.db.claim_job(job["id"]):
                time.sleep(0.5)
                continue
            if not self._ensure_session():
                self.db.finish_job(job["id"], "pending")
                break
            if not self._wait_working_hours():
                self.db.finish_job(job["id"], "pending")
                break

            phone = job["phone"]
            if self.db.is_blocked(phone):
                self.db.finish_job(job["id"], "skipped", tr("blocked_skip", phone=phone))
                skipped += 1
                self.taskProgress.emit({"phase": "skipped", "phone": phone})
                continue

            if sent > 0 or failed > 0 or skipped > 0:
                delay = random.uniform(float(self.settings.get("min_delay_sec")),
                                       float(self.settings.get("max_delay_sec")))
                self.taskProgress.emit({"phase": "pacing", "wait_remaining": int(delay)})
                if not self._sleep(delay, "pacing"):
                    self.db.finish_job(job["id"], "pending")
                    break

            self.taskProgress.emit({"phase": "opening", "phone": phone})
            try:
                state = wa_ops.open_chat(self.driver, sels, phone, self.stop_flag)
            except WebDriverException:
                if not self._ensure_session():
                    self.db.finish_job(job["id"], "pending")
                    break
                state = wa_ops.open_chat(self.driver, sels, phone, self.stop_flag)
            if state != "ok":
                self.db.finish_job(job["id"], "failed", f"chat open: {state}")
                failed += 1
                self.taskProgress.emit({"phase": "failed", "phone": phone})
                continue

            self.taskProgress.emit({"phase": "typing", "phone": phone})
            box = wa_ops.human_type(
                self.driver, sels, job["rendered_text"], self.stop_flag,
                int(self.settings.get("type_min_ms")), int(self.settings.get("type_max_ms")),
            )
            if self.stop_flag():
                wa_ops.clear_draft(self.driver, sels, box)
                self.db.finish_job(job["id"], "pending")
                break
            try:
                if dry_run:
                    wa_ops.clear_draft(self.driver, sels, box)
                    self.db.finish_job(job["id"], "simulated")
                    sent += 1
                    self.taskProgress.emit({"phase": "simulated", "phone": phone})
                    self.db.log("INFO", "sender", tr("message_simulated", phone=phone))
                else:
                    if attachment:
                        self.taskProgress.emit(
                            {"phase": "attaching", "phone": phone,
                             "file": attachment.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]})
                        wa_ops.attach_and_send(self.driver, sels, attachment,
                                               int(self.settings.get("attach_wait_sec")))
                    else:
                        wa_ops.send_text(self.driver, sels, box)
                    self.db.finish_job(job["id"], "sent")
                    sent += 1
                    self.taskProgress.emit({"phase": "sent", "phone": phone})
                    self.db.log("INFO", "sender", tr("message_sent_to", phone=phone))
            except WebDriverException as exc:
                try:
                    wa_ops.clear_draft(self.driver, sels, box)
                except WebDriverException:
                    pass
                self.db.finish_job(job["id"], "failed", str(exc).splitlines()[0][:300])
                failed += 1
                self.taskProgress.emit({"phase": "failed", "phone": phone})
                self.db.log("ERROR", "sender", tr("message_failed", phone=phone, err=exc))

            self._messages_this_session += 1
            limit = int(self.settings.get("session_message_limit"))
            if self._messages_this_session >= limit:
                self.db.log("WARNING", "sender", tr("session_limit_reached"))
                self.taskProgress.emit({"phase": "session_limit"})
                break

            batch_done += 1
            if batch_done >= int(self.settings.get("batch_size")):
                batch_done = 0
                cooldown = int(self.settings.get("batch_cooldown_sec"))
                self.db.log("INFO", "sender", tr("batch_cooldown_wait", sec=cooldown))
                if not self._sleep(cooldown, "batch_cooldown"):
                    break

        remaining = len(self.db.pending_jobs(campaign_id))
        if remaining == 0:
            self.db.finish_campaign(campaign_id, "finished")
            summary = tr("campaign_done", sent=sent, failed=failed, skipped=skipped)
        else:
            self.db.finish_campaign(campaign_id, "running")
            summary = tr("campaign_stopped")
        return summary

    # ------------------------------------------------------------------ joiner
    def _task_join_queue(self, task: dict) -> str:
        joined = approval = failed = 0
        batch_done = 0
        processed = 0

        while not self.stop_flag():
            cap = int(self.settings.get("join_daily_cap"))
            if cap > 0 and self.db.joins_attempted_today() >= cap:
                self.db.log("WARNING", "joiner", tr("join_daily_cap_reached", cap=cap))
                break
            group = self.db.claim_next_join()
            if group is None:
                break
            if not self._ensure_session():
                self.db.update_group(group["id"], status="Queued")
                break

            jpm = max(0.5, float(self.settings.get("join_per_minute")))
            interval = (60.0 / jpm) * random.uniform(0.8, 1.25)
            if processed > 0:
                self.taskProgress.emit({"phase": "join_pacing",
                                        "wait_remaining": int(interval)})
                if not self._sleep(interval, "join_pacing"):
                    self.db.update_group(group["id"], status="Queued")
                    break

            self.taskProgress.emit({"phase": "joining", "url": group["invite_url"]})
            self.db.update_group(group["id"], last_attempt_at=today_iso())
            try:
                result = wa_ops.join_invite(self.driver, self.selectors,
                                            group["invite_url"], self.stop_flag)
            except WebDriverException:
                if not self._ensure_session():
                    self.db.update_group(group["id"], status="Queued")
                    break
                result = wa_ops.join_invite(self.driver, self.selectors,
                                            group["invite_url"], self.stop_flag)
            status = result["status"]
            fields = {"status": status, "last_attempt_at": now_iso()}
            if result.get("name"):
                fields["name"] = result["name"]
            if result.get("member_count") is not None:
                fields["member_count"] = result["member_count"]
            if status == "Joined":
                fields["joined_at"] = now_iso()
                joined += 1
                self.db.log("INFO", "joiner", tr("join_ok", name=result.get("name") or group["invite_code"]))
            elif status == "WaitingApproval":
                fields["last_attempt_at"] = now_iso()
                approval += 1
                self.db.log("INFO", "joiner", tr("join_requested"))
            elif status == "Expired":
                fields["last_attempt_at"] = now_iso()
                failed += 1
                self.db.log("WARNING", "joiner", tr("link_expired"))
            else:
                fields["last_attempt_at"] = now_iso()
                fields["status"] = "Failed"
                failed += 1
                self.db.log("WARNING", "joiner", f"{tr('state_failed')}: {group['invite_url']}")
            self.db.update_group(group["id"], **fields)
            processed += 1
            self.taskProgress.emit({"phase": "join_result", "status": status,
                                    "url": group["invite_url"]})

            batch_done += 1
            if batch_done >= int(self.settings.get("join_batch_size")):
                batch_done = 0
                cooldown = int(self.settings.get("join_batch_cooldown_sec"))
                self.db.log("INFO", "joiner", tr("batch_cooldown_wait", sec=cooldown))
                if not self._sleep(cooldown, "batch_cooldown"):
                    break

        remaining = int(self.db.query_one(
            "SELECT COUNT(*) c FROM groups WHERE status='Queued'")["c"])
        self.db.log("INFO", "joiner",
                    tr("join_queue_done", joined=joined, approval=approval, failed=failed))
        if remaining > 0:
            self.db.log("INFO", "joiner", f"{remaining} groups still queued")
        return tr("join_queue_done", joined=joined, approval=approval, failed=failed)

    # ------------------------------------------------------------------ manual review
    def _task_open_invite(self, task: dict) -> str:
        group_id = int(task["payload"]["group_id"])
        group = self.db.group(group_id)
        if group is None:
            return "missing group"
        if not self._ensure_session():
            return tr("session_paused")
        info = wa_ops.peek_invite(self.driver, self.selectors, group["invite_url"])
        self.manualReview.emit(group_id, info["state"], info.get("name", ""),
                               info.get("member_count") or 0)
        return f"{group['invite_code']} -> {info['state']}"

    # ------------------------------------------------------------------ extractor
    def _task_extract_chats(self, task: dict) -> str:
        if not self._ensure_session():
            return tr("session_paused")

        def progress(count: int) -> None:
            self.taskProgress.emit({"phase": "extract", "found": count})

        chats = wa_ops.extract_visible_chats(
            self.driver, self.selectors,
            max_scrolls=60, progress=progress, stop=self.stop_flag,
        )
        self.extractDone.emit(chats)
        return tr("extraction_done", n=len(chats))
