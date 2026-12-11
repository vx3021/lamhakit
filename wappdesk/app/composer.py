"""Message composer: contact personalization tokens and nested Spintax expansion."""
from __future__ import annotations

import random
import re

BASE_TOKENS = ("name", "first_name", "last_name", "phone", "category", "notes")


def split_top_level(text: str) -> list[str]:
    parts, depth, buf = [], 0, []
    for ch in text:
        if ch == "{":
            depth += 1
            buf.append(ch)
        elif ch == "}":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "|" and depth == 0:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def spin(text: str, rng: random.Random | None = None) -> str:
    rng = rng or random
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch != "{":
            out.append(ch)
            i += 1
            continue
        depth, j = 1, i + 1
        while j < n and depth:
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
            j += 1
        if depth != 0:
            out.append(text[i:])
            break
        inner = text[i + 1 : j - 1]
        options = [p for p in split_top_level(inner) if p != ""]
        if not options:
            out.append("")
        else:
            out.append(spin(rng.choice(options), rng))
        i = j
    return "".join(out)


def contact_vars(contact: dict) -> dict:
    values = {}
    custom = contact.get("custom_fields") or {}
    if isinstance(custom, str):
        try:
            custom = __import__("json").loads(custom)
        except Exception:
            custom = {}
    for key, value in custom.items():
        if value is not None:
            values[str(key).strip()] = str(value)
    name = str(contact.get("name") or "")
    pieces = name.split()
    values.setdefault("name", name)
    values.setdefault("first_name", pieces[0] if pieces else name)
    values.setdefault("last_name", pieces[-1] if len(pieces) > 1 else "")
    values.setdefault("phone", str(contact.get("phone") or ""))
    values.setdefault("category", str(contact.get("category") or ""))
    values.setdefault("notes", str(contact.get("notes") or ""))
    return values


def token_pattern(keys: list[str]) -> re.Pattern:
    escaped = sorted((re.escape(k) for k in keys), key=len, reverse=True)
    return re.compile(r"\{(" + "|".join(escaped) + r")\}", re.IGNORECASE)


def render(template: str, contact: dict, rng: random.Random | None = None) -> str:
    values = contact_vars(contact)
    pattern = token_pattern(list(values.keys()))
    substituted = pattern.sub(lambda m: values.get(m.group(1), m.group(0)), str(template or ""))
    return spin(substituted, rng)


def render_preview(template: str, contacts: list[dict], limit: int = 5) -> list[str]:
    rng = random.Random(20240917)
    return [render(template, c, rng) for c in contacts[:limit]]


def missing_tokens(template: str, contacts: list[dict]) -> set[str]:
    known = set(BASE_TOKENS)
    for c in contacts:
        known.update(contact_vars(c).keys())
    found = set(re.findall(r"\{([^{}|]+)\}", template or ""))
    return {t.strip() for t in found if t.strip() not in known and "|" not in t}
