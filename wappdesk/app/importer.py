"""Universal importers: invite links from xlsx/csv/txt and contacts from xlsx/csv."""
from __future__ import annotations

import csv
import re
from pathlib import Path

from app.config import normalize_phone

LINK_RE = re.compile(
    r"(?:https?://)?(?:www\.)?chat\.whatsapp\.com/(?:join/)?([A-Za-z0-9_-]{16,64})",
    re.IGNORECASE,
)


def _read_lines(path: Path) -> list[tuple[str, str]]:
    """Return (cell_text, origin) pairs from any supported file."""
    suffix = path.suffix.lower()
    cells: list[tuple[str, str]] = []
    if suffix == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(str(path), read_only=True, data_only=True)
        for ws in wb.worksheets:
            for rno, row in enumerate(ws.iter_rows(values_only=True), start=1):
                for idx, value in enumerate(row, start=1):
                    if value is not None:
                        cells.append((str(value), f"{ws.title} row {rno} col {idx}"))
        wb.close()
    elif suffix == ".csv":
        with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
            for rno, row in enumerate(csv.reader(fh), start=1):
                for cno, value in enumerate(row, start=1):
                    if value:
                        cells.append((str(value), f"row {rno}, col {cno}"))
    else:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
            for rno, line in enumerate(fh, start=1):
                cells.append((line.rstrip("\r\n"), f"line {rno}"))
    return cells


def extract_invite_links(path) -> tuple[list[dict], list[dict]]:
    """Extract + normalize WhatsApp invite links. Returns (valid, rejected)."""
    valid: list[dict] = []
    rejected: list[dict] = []
    seen: set[str] = set()
    for text, origin in _read_lines(Path(path)):
        stripped = text.strip()
        if not stripped:
            continue
        matches = LINK_RE.findall(stripped)
        if not matches:
            if "@" in stripped or stripped.startswith("#"):
                continue
            if re.search(r"chat\.whatsapp|whatsapp", stripped, re.IGNORECASE) or len(stripped) > 3:
                rejected.append({"raw": stripped[:300], "origin": origin,
                                 "reason": "no valid invite link found"})
            continue
        for code in matches:
            url = f"https://chat.whatsapp.com/{code}"
            if code.lower() in seen:
                rejected.append({"raw": url, "origin": origin, "reason": "duplicate"})
                continue
            seen.add(code.lower())
            valid.append({"invite_url": url, "invite_code": code, "origin": origin,
                          "raw": stripped[:300]})
    return valid, rejected


def import_contacts(path) -> tuple[list[dict], list[dict]]:
    """Import contacts. Detects name/phone/category/notes columns; falls back to first two columns."""
    p = Path(path)
    rows: list[dict] = []
    if p.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(str(p), read_only=True, data_only=True)
        for ws in wb.worksheets:
            for row in ws.iter_rows(values_only=True):
                rows.append({f"c{i}": ("" if v is None else str(v)) for i, v in enumerate(row)})
        wb.close()
    else:
        with open(p, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
            for row in csv.reader(fh):
                rows.append({f"c{i}": ("" if v is None else str(v)) for i, v in enumerate(row)})

    if not rows:
        return [], []

    def pick_col(header_keys: list[str], needles: list[str]) -> str | None:
        for key in header_keys:
            low = rows[0].get(key, "").strip().lower()
            if any(n in low for n in needles):
                return key
        return None

    header = True
    first = rows[0]
    name_col = pick_col(first.keys(), ["name", "اسم", "contact", "الاسم"])
    phone_col = pick_col(first.keys(), ["phone", "mobile", "number", "هاتف", "جوال", "رقم"])
    cat_col = pick_col(first.keys(), ["categor", "group", "tag", "تصنيف"])
    notes_col = pick_col(first.keys(), ["note", "comment", "ملاحظ"])
    if not phone_col:
        header = False
        cols = sorted(first.keys(), key=lambda k: int(k[1:]))
        name_col, phone_col = cols[0], cols[1] if len(cols) > 1 else cols[0]

    valid: list[dict] = []
    rejected: list[dict] = []
    seen_phones: set[str] = set()
    for idx, row in enumerate(rows[1:] if header else rows, start=2):
        if not any(v.strip() for v in row.values()):
            continue
        raw_phone = row.get(phone_col, "")
        phone = normalize_phone(raw_phone)
        name = row.get(name_col, "").strip() if name_col else ""
        if not phone or len(phone.lstrip("+")) < 7:
            rejected.append({"raw": " | ".join(v for v in row.values() if v)[:200],
                             "origin": f"row {idx}", "reason": "invalid or missing phone"})
            continue
        key = phone.lstrip("+")
        if key in seen_phones:
            rejected.append({"raw": f"{name} {phone}", "origin": f"row {idx}", "reason": "duplicate in file"})
            continue
        seen_phones.add(key)
        valid.append({
            "name": name or phone,
            "phone": phone,
            "category": row.get(cat_col, "").strip() if cat_col else "",
            "notes": row.get(notes_col, "").strip() if notes_col else "",
        })
    return valid, rejected
