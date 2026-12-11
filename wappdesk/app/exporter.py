"""Polished exports: styled .xlsx workbooks and Arabic-safe UTF-8-SIG .csv files."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

TEXT_FMT = "@"
HEADER_FILL = "1F8A5B"
HEADER_FONT = "FFFFFF"
ROW_ALT = "EAF4EE"
LINE = "C9D4CC"


def _style_sheet(ws, columns: list[str], rows: list[list], widths: list[int] | None = None) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    side = Side(style="thin", color=LINE)
    border = Border(left=side, right=side, top=side, bottom=side)
    fill = PatternFill("solid", fgColor=HEADER_FILL)
    font = Font(bold=True, color=HEADER_FONT)

    for c, title in enumerate(columns, start=1):
        cell = ws.cell(row=1, column=c, value=title)
        cell.fill = fill
        cell.font = font
        cell.border = border
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 26
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}1"

    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.border = border
            cell.alignment = Alignment(vertical="top", wrap_text=False)
            if r % 2 == 0:
                from openpyxl.styles import PatternFill as PF
                cell.fill = PF("solid", fgColor=ROW_ALT)

    if widths is None:
        widths = []
        for c, title in enumerate(columns, start=1):
            longest = len(str(title))
            for row in rows:
                longest = max(longest, len(str(row[c - 1] if c - 1 < len(row) else "")))
            widths.append(min(max(longest + 3, 10), 55))
    for c, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(c)].width = w


def _force_text(ws, text_columns: list[int], row_count: int) -> None:
    from openpyxl.utils import get_column_letter
    for c in text_columns:
        col = get_column_letter(c)
        for r in range(2, row_count + 2):
            ws[f"{col}{r}"].number_format = TEXT_FMT


def stamp(prefix: str) -> str:
    return f"{prefix}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def export_groups_xlsx(rows: list, path: str) -> str:
    from openpyxl import Workbook
    columns = ["Group Name", "Group Identifier", "Invite Link", "Invite Code", "Members",
               "Status", "Source", "Last Attempt", "Joined At", "Created", "Notes"]
    data = []
    for g in rows:
        data.append([
            g["name"] or "", g["identifier"] or "", str(g["invite_url"]), str(g["invite_code"]),
            "" if g["member_count"] is None else int(g["member_count"]),
            g["status"], g["source"], g["last_attempt_at"] or "", g["joined_at"] or "",
            g["created_at"], g["notes"],
        ])
    wb = Workbook()
    ws = wb.active
    ws.title = "Groups"
    _style_sheet(ws, columns, data)
    _force_text(ws, [3, 4, 7, 8, 9, 10], len(data))
    wb.save(path)
    return path


def export_contacts_xlsx(rows: list, path: str) -> str:
    from openpyxl import Workbook
    columns = ["Name", "Phone", "Category", "Notes", "Do Not Contact", "Created", "Custom Fields"]
    data = []
    for ct in rows:
        custom = ct["custom_fields"]
        try:
            import json as _json
            pairs = [f"{k} = {v}" for k, v in (_json.loads(custom) if custom else {}).items()]
            custom_text = "; ".join(pairs)
        except Exception:
            custom_text = str(custom or "")
        data.append([ct["name"], str(ct["phone"]), ct["category"], ct["notes"],
                     "YES" if ct["dnc"] else "", ct["created_at"], custom_text])
    wb = Workbook()
    ws = wb.active
    ws.title = "Contacts"
    _style_sheet(ws, columns, data)
    _force_text(ws, [2, 6], len(data))
    wb.save(path)
    return path


def export_rejected_xlsx(rejected: list[dict], path: str) -> str:
    from openpyxl import Workbook
    columns = ["Raw Content", "Origin", "Reason"]
    data = [[r.get("raw", ""), r.get("origin", ""), r.get("reason", "")] for r in rejected]
    wb = Workbook()
    ws = wb.active
    ws.title = "Rejected"
    _style_sheet(ws, columns, data)
    wb.save(path)
    return path


def export_chats_xlsx(rows: list, path: str) -> str:
    from openpyxl import Workbook
    columns = ["Chat Name", "Type", "Members", "First Seen", "Last Update"]
    kind_map = {"group": "Group", "contact": "Contact", "unknown": "Unclassified"}
    data = [[c["title"], kind_map.get(c["kind"], c["kind"]),
             "" if c["member_count"] is None else int(c["member_count"]),
             c["first_seen"], c["updated_at"]] for c in rows]
    wb = Workbook()
    ws = wb.active
    ws.title = "Chats"
    _style_sheet(ws, columns, data)
    _force_text(ws, [4, 5], len(data))
    wb.save(path)
    return path


def export_groups_csv(rows: list, path: str) -> str:
    columns = ["Group Name", "Group Identifier", "Invite Link", "Invite Code", "Members",
               "Status", "Source", "Last Attempt", "Joined At", "Created", "Notes"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for g in rows:
            writer.writerow([
                g["name"] or "", g["identifier"] or "", str(g["invite_url"]), str(g["invite_code"]),
                "" if g["member_count"] is None else int(g["member_count"]),
                g["status"], g["source"], g["last_attempt_at"] or "", g["joined_at"] or "",
                g["created_at"], g["notes"],
            ])
    return path


def export_contacts_csv(rows: list, path: str) -> str:
    columns = ["Name", "Phone", "Category", "Notes", "Do Not Contact", "Created", "Custom Fields"]
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for ct in rows:
            try:
                import json as _json
                custom = _json.loads(ct["custom_fields"]) if ct["custom_fields"] else {}
            except Exception:
                custom = {}
            writer.writerow([
                ct["name"], str(ct["phone"]), ct["category"], ct["notes"],
                "YES" if ct["dnc"] else "", ct["created_at"],
                "; ".join(f"{k} = {v}" for k, v in custom.items()),
            ])
    return path


def default_export_path(folder, prefix: str, ext: str) -> str:
    return str(Path(folder) / f"{stamp(prefix)}.{ext}")
