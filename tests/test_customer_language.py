"""Customer defaults, per-invoice overrides and archived invoices."""
import pytest
from helpers import confirmed_post, export_invoice
from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import FORM
from test_issuer_profiles import client as client

import app


def test_customer_language_save_validate_and_clear(client):
    data = {"buyer_name": "Example", "buyer_invoice_language": "en"}
    assert confirmed_post(client, "/customers/save", data=data).status_code == 302
    for extra in ({}, {"buyer_invoice_language": "invalid"}):
        confirmed_post(client, "/customers/autosave", data={"buyer_name": "Example", **extra})
        assert app.load_customers()[0]["invoice_language"] == "en"
    confirmed_post(client, "/customers/save", data=dict(data, buyer_invoice_language=""))
    assert app.load_customers()[0]["invoice_language"] == ""


@pytest.mark.parametrize("language,preferred", [("de", "en"), ("en", "de")])
def test_customer_preference_switch_and_reset(live_page, language, preferred):
    from playwright.sync_api import expect

    app._write_json(app.CUSTOMERS_FILE, [{"name": "Alpha", "invoice_language": preferred}, {"name": "Beta"}])
    page, base = live_page
    page.context.add_cookies([{"name": "lang", "value": language, "url": base}])
    open_editor(live_page)
    preference = page.locator('[name="buyer_invoice_language"]')
    invoice = page.locator('[name="language"]')
    preview = page.frame_locator("#preview-frame").locator("html")

    def choose(name):
        page.locator('[name="buyer_name"]').fill(name)
        page.locator(".combo-menu:visible .combo-opt").filter(has_text=name).click()

    choose("Alpha")
    expect(preference).to_have_value(preferred)
    expect(invoice).to_have_value(preferred)
    expect(preview).to_have_attribute("lang", preferred)
    invoice.select_option(language)
    expect(preference).to_have_value(preferred)
    expect(page.locator("#cust-save-btn")).to_be_disabled()
    choose("Alpha")
    expect(invoice).to_have_value(preferred)
    choose("Beta")
    expect(preference).to_have_value("")
    expect(invoice).to_have_value(language)
    expect(preview).to_have_attribute("lang", language)
    preference.select_option(preferred)
    expect(invoice).to_have_value(preferred)
    page.locator("#cust-save-btn").click()
    with page.expect_response(lambda r: "/customers/save?" in r.url and r.status == 200):
        page.locator("#change-confirm-button").click()
    expect(page.locator("#cust-save-btn")).to_be_disabled()
    assert app.load_customers()[1]["invoice_language"] == preferred
    page.locator("#cust-new-btn").click()
    expect(preference).to_have_value("")
    expect(invoice).to_have_value(language)


def test_archive_uses_invoice_language_and_keeps_customer_default(client, live_page):
    from playwright.sync_api import expect

    assert export_invoice(client, data=FORM | {"buyer_invoice_language": "de"}).status_code == 200
    assert app.load_customers()[0]["invoice_language"] == "de"
    page = open_editor(live_page, f'/?from=Invoice_{FORM["number"]}.pdf')
    expect(page.locator('[name="buyer_invoice_language"]')).to_have_value("de")
    expect(page.locator('[name="language"]')).to_have_value("en")
    expect(page.frame_locator("#preview-frame").locator("html")).to_have_attribute("lang", "en")
