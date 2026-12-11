"""Selenium operations against WhatsApp Web, all built on fallback selector lists."""
from __future__ import annotations

import random
import re
import time
from typing import Callable

from selenium.common.exceptions import WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement


def _parse_locator(locator: str) -> tuple[str, str]:
    if locator.startswith("xpath:"):
        return By.XPATH, locator[6:]
    if locator.startswith("css:"):
        return By.CSS_SELECTOR, locator[4:]
    if locator.startswith("//"):
        return By.XPATH, locator
    return By.CSS_SELECTOR, locator


def find_any(driver: WebDriver, locators: list[str], timeout: float = 10.0,
             visible_only: bool = True) -> WebElement | None:
    deadline = time.time() + timeout
    while True:
        for locator in locators:
            try:
                by, value = _parse_locator(locator)
                elements = driver.find_elements(by, value)
                for el in elements:
                    if not visible_only or el.is_displayed():
                        return el
            except WebDriverException:
                continue
        if time.time() >= deadline:
            return None
        time.sleep(0.3)


def wait_gone(driver: WebDriver, locators: list[str], timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if find_any(driver, locators, timeout=0.0) is None:
            return True
        time.sleep(0.4)
    return False


def page_text_contains(driver: WebDriver, needles: list[str], timeout: float = 8.0) -> str | None:
    deadline = time.time() + timeout
    low_needles = [n.lower() for n in needles]
    while time.time() < deadline:
        try:
            body = driver.find_element(By.TAG_NAME, "body").text.lower()
        except WebDriverException:
            body = ""
        for needle in low_needles:
            if needle in body:
                return needle
        time.sleep(0.5)
    return None


def detect_state(driver: WebDriver, sels: dict) -> str:
    try:
        current = driver.current_url
        if "web.whatsapp.com" not in (current or ""):
            return "disconnected"
    except WebDriverException:
        return "disconnected"
    try:
        if find_any(driver, sels["chat_input_or_list"], timeout=0.0):
            return "connected"
        if find_any(driver, sels["landing_qr_panel"], timeout=2.5):
            return "waiting_qr"
    except WebDriverException:
        return "disconnected"
    return "starting"


def open_chat(driver: WebDriver, sels: dict, phone: str, stop: Callable[[], bool]) -> str:
    """Open a chat via wa.me deep link. Returns 'ok', 'invalid' or raises WebDriverException."""
    clean = phone.lstrip("+")
    driver.get(f"https://web.whatsapp.com/send?phone={clean}")
    invalid = find_any(driver, sels["invalid_phone_marker"], timeout=12.0)
    if invalid:
        try:
            ok_btn = find_any(
                driver,
                ["xpath://div[@role='button'][.//text()[contains(., 'OK')]]",
                 "xpath://button[.//text()[contains(., 'OK')]]"],
                timeout=2.0,
            )
            if ok_btn:
                ok_btn.click()
        except WebDriverException:
            pass
        return "invalid"
    if not find_any(driver, sels["chat_input"], timeout=25.0):
        return "timeout"
    time.sleep(random.uniform(0.6, 1.4))
    return "ok"


def human_type(driver: WebDriver, sels: dict, text: str, stop: Callable[[], bool],
               min_ms: int = 45, max_ms: int = 150) -> WebElement:
    """Type character-by-character with randomized human cadence. Returns the input element."""
    box = find_any(driver, sels["chat_input"], timeout=15.0)
    if box is None:
        raise WebDriverException("Message input box not found")
    box.click()
    time.sleep(0.2)
    box.send_keys(Keys.CONTROL, "a")
    box.send_keys(Keys.DELETE)
    rng = random.Random()
    for ch in text:
        if stop():
            break
        if ch == "\n":
            box.send_keys(Keys.SHIFT, Keys.ENTER)
            time.sleep(rng.uniform(min_ms, max_ms) / 1000.0)
            continue
        box.send_keys(ch)
        delay = rng.uniform(min_ms, max_ms) / 1000.0
        if ch in " .,!?؛،。" and rng.random() < 0.25:
            delay += rng.uniform(0.15, 0.6)
        time.sleep(delay)
    return box


def attach_and_send(driver: WebDriver, sels: dict, file_path: str,
                    wait_sec: int = 30) -> bool:
    """Attach a file to the open chat and send it. Uses the hidden file inputs."""
    attach = find_any(driver, sels["attach_button"], timeout=8.0)
    if attach is None:
        raise WebDriverException("Attach button not found")
    attach.click()
    time.sleep(random.uniform(0.5, 1.0))
    inputs = []
    for locator in sels["file_input"]:
        try:
            by, value = _parse_locator(locator)
            inputs = [el for el in driver.find_elements(by, value)]
            if inputs:
                break
        except WebDriverException:
            continue
    sent_to_input = False
    for el in inputs:
        try:
            el.send_keys(file_path)
            sent_to_input = True
            break
        except WebDriverException:
            continue
    if not sent_to_input:
        raise WebDriverException("No usable file input found")
    if find_any(driver, sels["send_preview_panel"], timeout=wait_sec) is None:
        return False
    time.sleep(random.uniform(0.8, 1.6))
    send = find_any(driver, sels["send_button"], timeout=10.0)
    if send is None:
        raise WebDriverException("Send button not found after attaching")
    send.click()
    wait_gone(driver, sels["send_button"], timeout=wait_sec)
    return True


def send_text(driver: WebDriver, sels: dict, box: WebElement) -> None:
    send = find_any(driver, sels["send_button"], timeout=3.0)
    if send is not None:
        send.click()
    else:
        box.send_keys(Keys.ENTER)
    time.sleep(random.uniform(0.8, 1.5))


def clear_draft(driver: WebDriver, sels: dict, box: WebElement) -> None:
    try:
        box.click()
        box.send_keys(Keys.CONTROL, "a")
        box.send_keys(Keys.DELETE)
    except WebDriverException:
        pass


def join_invite(driver: WebDriver, sels: dict, invite_url: str,
                stop: Callable[[], bool]) -> dict:
    """Open an invite link and classify/execute the join. Returns a result dict."""
    driver.get(invite_url)
    time.sleep(1.0)
    name = ""
    members = None
    result = {"status": "Failed", "name": name, "member_count": members}

    expired = page_text_contains(
        driver,
        ["no longer valid", "revoked", "invite link expired", "invalid invite", "expired"],
        timeout=10.0,
    )
    if expired:
        result["status"] = "Expired"
        return result

    join_btn = find_any(driver, sels["join_button"], timeout=12.0)
    if join_btn is None:
        already = find_any(driver, sels["joined_marker"], timeout=4.0)
        result["status"] = "Joined" if already else "Failed"
        result["name"] = _header_name(driver, sels) if already else ""
        return result

    label = ""
    try:
        label = (join_btn.text or "").strip().lower()
    except WebDriverException:
        pass
    join_btn.click()
    time.sleep(random.uniform(1.5, 3.0))
    if stop():
        result["status"] = "Skipped"
        return result

    approval = page_text_contains(
        driver, ["request", "ask admins", "waiting for admin"], timeout=6.0
    )
    if approval and find_any(driver, sels["approval_marker"], timeout=5.0):
        result["status"] = "WaitingApproval"
        return result

    header = find_any(driver, sels["joined_marker"], timeout=15.0)
    if header is not None:
        result["status"] = "Joined"
        result["name"] = _header_name(driver, sels)
        result["member_count"] = _member_count(driver, sels)
        return result

    second_join = find_any(driver, sels["join_button"], timeout=5.0)
    if second_join is not None:
        try:
            second_join.click()
            time.sleep(2.0)
            header = find_any(driver, sels["joined_marker"], timeout=12.0)
            if header is not None:
                result["status"] = "Joined"
                result["name"] = _header_name(driver, sels)
                result["member_count"] = _member_count(driver, sels)
                return result
        except WebDriverException:
            pass
    if "cancel" in label or approval:
        result["status"] = "WaitingApproval"
    else:
        result["status"] = "Failed"
    return result


def peek_invite(driver: WebDriver, sels: dict, invite_url: str) -> dict:
    """Open an invite link without clicking anything; report the detected state."""
    driver.get(invite_url)
    time.sleep(1.0)
    if page_text_contains(
        driver, ["no longer valid", "revoked", "invite link expired", "invalid invite", "expired"],
        timeout=8.0,
    ):
        return {"state": "Expired", "name": "", "member_count": None}
    join_btn = find_any(driver, sels["join_button"], timeout=8.0)
    if join_btn is None:
        if find_any(driver, sels["joined_marker"], timeout=4.0) is not None:
            return {"state": "Joined", "name": _header_name(driver, sels),
                    "member_count": _member_count(driver, sels)}
        return {"state": "Unknown", "name": "", "member_count": None}
    try:
        label = (join_btn.text or "").strip()
    except WebDriverException:
        label = ""
    state = "WaitingApproval" if ("ask" in label.lower() or "request" in label.lower()) else "ReadyToJoin"
    return {"state": state, "name": "", "member_count": None}


def _header_name(driver: WebDriver, sels: dict) -> str:
    el = find_any(driver, sels["group_header_name"], timeout=3.0)
    if el is None:
        return ""
    text = (el.get_attribute("title") or el.text or "").strip()
    return text.split("\n")[0].strip()


def _member_count(driver: WebDriver, sels: dict) -> int | None:
    try:
        header = driver.find_element(By.TAG_NAME, "header")
        text = header.text or ""
        match = re.search(r"([\d.,]+)\s*(members|participants|member)", text, re.IGNORECASE)
        if match:
            return int(re.sub(r"[.,]", "", match.group(1)))
    except (WebDriverException, ValueError):
        pass
    return None


def extract_visible_chats(driver: WebDriver, sels: dict, max_scrolls: int = 60,
                          progress: Callable[[int], None] | None = None,
                          stop: Callable[[], bool] | None = None) -> list[dict]:
    """Scroll the sidebar and collect unique chat/group display names. Names only."""
    found: dict[str, dict] = {}
    stale_rounds = 0
    for _ in range(max_scrolls):
        if stop is not None and stop():
            break
        rows = []
        for locator in sels["chat_list_row"]:
            try:
                by, value = _parse_locator(locator)
                rows = [r for r in driver.find_elements(by, value) if r.is_displayed()]
                if rows:
                    break
            except WebDriverException:
                continue
        for row in rows:
            try:
                title = ""
                for loc in sels["chat_item_title"]:
                    try:
                        by, value = _parse_locator(loc)
                        spans = row.find_elements(by, value)
                        for span in spans:
                            t = (span.get_attribute("title") or span.text or "").strip()
                            if t and "\n" not in t and len(t) > 1:
                                title = t
                                break
                        if title:
                            break
                    except WebDriverException:
                        continue
                if not title:
                    continue
                is_group = False
                for loc in sels["chat_item_group_icon"]:
                    try:
                        by, value = _parse_locator(loc)
                        if row.find_elements(by, value):
                            is_group = True
                            break
                    except WebDriverException:
                        continue
                if not is_group:
                    try:
                        label = (row.get_attribute("aria-label") or "").lower()
                        if "group" in label or "مجموعة" in label:
                            is_group = True
                    except WebDriverException:
                        pass
                if title not in found:
                    found[title] = {"title": title,
                                    "kind": "group" if is_group else "contact"}
                    if progress is not None:
                        progress(len(found))
            except WebDriverException:
                continue
        container = find_any(driver, sels["chat_list_container"], timeout=3.0)
        if container is None:
            break
        try:
            before = int(container.get_attribute("scrollTop") or 0)
            driver.execute_script("arguments[0].scrollTop = Math.max(0, arguments[0].scrollTop - 700);",
                                  container)
            time.sleep(random.uniform(0.7, 1.4))
            after = int(container.get_attribute("scrollTop") or 0)
        except WebDriverException:
            break
        if after >= before:
            stale_rounds += 1
            if stale_rounds >= 3:
                break
        else:
            stale_rounds = 0
    return list(found.values())
