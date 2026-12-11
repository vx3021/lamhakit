"""Built-in WhatsApp Web locators with ordered fallbacks; selectors.json can override or extend."""
from __future__ import annotations

BUILTIN_SELECTORS = {
    "landing_qr_panel": [
        "css:div[data-ref]",
        "css:canvas[aria-label]",
        "xpath://div[contains(., 'Scan this QR code')]",
    ],
    "chat_input": [
        "css:footer div[contenteditable='true']",
        "css:div[contenteditable='true'][data-tab='10']",
        "css:div[title='Type a message']",
    ],
    "chat_list_row": [
        "css:#pane-side div[role='row']",
        "css:div[role='grid'] div[role='row']",
        "css:#side div[role='row']",
    ],
    "chat_list_container": [
        "css:#pane-side",
        "css:#side",
    ],
    "chat_input_or_list": [
        "css:footer div[contenteditable='true']",
        "css:#pane-side div[role='row']",
        "css:div[role='grid'] div[role='row']",
    ],
    "send_button": [
        "css:footer span[data-icon='send']",
        "css:span[data-icon='send']",
        "xpath://footer//*[@aria-label='Send' or @data-icon='send']",
    ],
    "attach_button": [
        "css:footer div[title='Attach']",
        "css:div[title='Attach']",
        "css:footer span[data-icon='plus']",
    ],
    "file_input": [
        "css:footer input[type='file']",
        "css:input[type='file']",
    ],
    "attach_document_item": [
        "css:li[title='Document']",
        "css:li[title='Photos & Videos']",
        "xpath://li[contains(@title,'Document') or contains(@title,'Photos')]",
    ],
    "invalid_phone_marker": [
        "xpath://div[contains(., 'Phone number shared via url is invalid')]",
        "xpath://div[contains(., 'invalid') and contains(., 'number')]",
    ],
    "join_button": [
        "xpath://div[@role='button'][.//text()[contains(., 'Join group')]]",
        "xpath://div[@role='button'][.//text()[contains(., 'Join chat')]]",
        "xpath://div[@role='button'][.//text()[contains(., 'Join')]]",
        "css:div[role='button'][aria-label*='Join']",
    ],
    "expired_marker": [
        "xpath://div[contains(., 'no longer valid')]",
        "xpath://div[contains(., 'revoked')]",
        "xpath://div[contains(., 'Invite link expired')]",
        "xpath://div[contains(., 'invalid invite')]",
        "xpath://div[contains(., 'expired')]",
    ],
    "approval_marker": [
        "xpath://div[contains(., 'request') and contains(., 'sent')]",
        "xpath://div[@role='button'][.//text()[contains(., 'Cancel request')]]",
        "xpath://div[contains(., 'Ask admins')]",
    ],
    "joined_marker": [
        "css:header span[dir='auto']",
        "css:header span[title]",
        "css:header",
    ],
    "group_header_name": [
        "css:header span[title]",
        "css:header div[role='button'] span[dir='auto']",
        "css:header span[dir='auto']",
    ],
    "chat_item_title": [
        "css:span[title]",
        "css:div[role='row'] span[dir='auto']",
        "css:span[dir='auto']",
    ],
    "chat_item_group_icon": [
        "css:span[data-icon='group']",
        "css:span[data-icon='default-group']",
        "css:span[data-icon='description-group']",
    ],
    "send_preview_panel": [
        "css:div[data-animate-media-viewer]",
        "css:div#main div[data-tab] img[src^='blob']",
    ],
    "clear_chat_ok": [
        "xpath://div[@role='button'][.//text()[contains(., 'Clear messages')]]",
        "xpath://div[@role='button'][.//text()[contains(., 'Clear')]]",
    ],
}


def resolve(selectors: dict, key: str) -> list[str]:
    custom = selectors.get(key)
    if isinstance(custom, list) and custom:
        return [str(x) for x in custom]
    return BUILTIN_SELECTORS.get(key, [])
