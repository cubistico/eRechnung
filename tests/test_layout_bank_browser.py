"""Check the HTML preview at real A4 width after the fonts finish loading."""
import json

from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import SELLER
from test_issuer_profiles import client as client
from test_layout_multiple_accounts import SECOND

import app
import invoice_design


def test_mini_preview_keeps_every_bank_line_inside_its_column(live_page):
    from playwright.sync_api import expect

    seller = SELLER | {"iban": "DE02 1203 0000 0000 2020 51",
                       "accounts": [SECOND | {"bank_name": "A particularly long bank name for testing"}]}
    app.SELLER_FILE.write_text(json.dumps(seller))
    settings = invoice_design.DEFAULT | {"footer_position": "page", "page_footer_style": "columns",
                                         "show_all_accounts": "on"}
    key = "a" * 32
    state = {"version": 1, "assignments": {"default": key},
             "templates": {key: {"name": "Example", "settings": settings}}}
    (app.SELLER_FILE.parent / invoice_design.FILE_NAME).write_text(json.dumps(state))
    page = open_editor(live_page)
    frame = page.frame_locator('#preview-frame')
    accounts = frame.locator('.payment-account')
    expect(accounts).to_have_count(2)
    expect(accounts.first).not_to_contain_text(SELLER["name"])
    expect(accounts.first).to_contain_text(seller["iban"])
    accounts.first.evaluate('el => el.ownerDocument.fonts.ready.then(() => true)')
    for row in frame.locator('.payment-account > div').all():
        assert row.evaluate('el => el.clientWidth > 0 && el.scrollWidth <= el.clientWidth')
