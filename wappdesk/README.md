# WAppDesk — WhatsApp Web Operations Suite

A local, private desktop suite for Windows 10 x64 that manages WhatsApp Web workflows:
persistent sessions, human-like slow message sending, a slow group-join engine, a chat
name extractor, a contacts CRM, and polished bilingual (English/Arabic RTL), dual-theme
(dark/light) UI.

All persistent data (database, browser session, exports, backups, logs) lives in
`%APPDATA%\WAppDesk` — nothing is stored in the source folder.

## Requirements

- Windows 10 x64
- Python 3.10 or newer ([python.org](https://www.python.org/downloads/) — tick *Add python.exe to PATH*)
- Google Chrome **or** Microsoft Edge (Edge ships with Windows 10)

## One-step setup

1. Double-click **`setup.bat`** — creates a virtual environment and installs
   PySide6, Selenium and openpyxl.
2. Double-click **`run.bat`** — starts WAppDesk.

The first launch opens a visible WhatsApp Web window: scan the QR code **once**.
The session persists across app restarts. The app then shows the session state
(Connected / Waiting for QR / Session Expired / Disconnected) in the header, and
automatically pauses any running task when the connection drops. The red
**EMERGENCY STOP** button (also `Ctrl+Shift+X`) halts all automation instantly.

## Feature map

| Area | What you get |
|---|---|
| **Sender** | Char-by-char human typing (no clipboard), `{name}` / `{first_name}` / `{phone}` / `{category}` + custom-field tokens, nested Spintax `{Hello|Hi}`, live preview, attachments, randomized delays, batch cooldowns, working hours, session limits, blacklist/DNC guard, **Dry Run** (types but never sends), resume-able campaigns |
| **Group Center** | Import `.xlsx`/`.csv`/messy `.txt`, auto-extract & normalize `chat.whatsapp.com` links, dedupe, export rejected rows to Excel, records with status `Imported → Queued → Processing → Joined / WaitingApproval / Expired / Failed`, **Auto-Slow Join** (~2/min, daily caps, batch cooldowns, crash-proof resume) and **Manual Review** mode |
| **Chat Extractor** | Scrolls the visible sidebar, separates groups from contacts, dedupes names, one-click save (names only — no member phone numbers) |
| **Contacts CRM** | Full CRUD, search, categories, custom fields, duplicate cleanup, do-not-contact flag |
| **Exports** | Styled `.xlsx` (frozen headers, filters, text-formatted phone columns) and `UTF-8-SIG` CSV that renders Arabic correctly in Excel |
| **Dashboard** | Live analytics, 14-day send chart, recent activity, **Account Safety Risk gauge** |
| **Extras** | `Ctrl+K` command palette, bilingual AR/EN with full RTL, dark/light themes, database backup/restore, external `selectors.json` for WhatsApp Web DOM updates |

## Project layout

```
wappdesk/
├── create_app.py      # single-file generator that writes this whole folder
├── setup.bat / run.bat
├── requirements.txt
└── app/
    ├── main.py            entry point
    ├── config.py          %APPDATA% paths + settings
    ├── db.py              SQLite (WAL) persistence
    ├── i18n.py            AR/EN strings
    ├── theme.py           dark/light QSS
    ├── composer.py        tokens + nested Spintax
    ├── importer.py        xlsx/csv/txt link & contact importers
    ├── exporter.py        styled xlsx + UTF-8-SIG csv
    ├── automation/
    │   ├── engine.py      QThread worker owning the Selenium session
    │   ├── wa_ops.py      WhatsApp Web operations (typing, joins, extraction)
    │   └── locators.py    built-in selector fallbacks
    └── ui/                PySide6 pages & signature widgets
```

## Safety notes

- Use responsibly and comply with WhatsApp's Terms of Service; bulk unsolicited
  messaging can get numbers banned. Keep the pacing settings conservative
  (defaults are deliberately slow).
- The Safety Risk gauge on the dashboard scores your configuration and shows
  advice whenever the risk climbs.
