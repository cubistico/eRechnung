"""Currency defaults are separate from amounts and the actual invoice currency."""
import json

import pytest
from helpers import confirmed_post, export_invoice
from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import FORM
from test_issuer_profiles import client as client

import app


@pytest.mark.parametrize("endpoint", ["/customers/save", "/customers/autosave", "/customers/items/save"])
def test_customer_currency_save_validate_clear(client, endpoint):
    data = FORM | {"buyer_invoice_currency": "usd"}
    assert confirmed_post(client, endpoint, data=data).status_code in (200, 302)
    assert app.load_customers()[0]["invoice_currency"] == "USD"
    assert client.post(endpoint, data=FORM | {"buyer_invoice_currency": "d4"}).status_code == 422
    confirmed_post(client, "/customers/save", data=FORM)
    assert app.load_customers()[0]["invoice_currency"] == "USD"
    confirmed_post(client, "/customers/save", data=FORM | {"buyer_invoice_currency": ""})
    assert app.load_customers()[0]["invoice_currency"] == ""


def test_currency_selection_preview_and_independent_overrides(live_page):
    from playwright.sync_api import expect

    app._write_json(app.CUSTOMERS_FILE, [
        {"name": "Alpha", "invoice_language": "en", "invoice_currency": "USD"},
        {"name": "Beta"},
    ])
    page = open_editor(live_page)
    default = page.locator('[name="buyer_invoice_currency"]')
    currency = page.locator('[name="currency"]')
    language = page.locator('[name="language"]')
    amount = page.frame_locator("#preview-frame").locator(".grand .amt")
    price = page.locator('[name="unit_price"]')
    price.fill("123.45")

    def choose(name):
        page.locator('[name="buyer_name"]').fill(name)
        page.locator(".combo-menu:visible .combo-opt").filter(has_text=name).click()

    choose("Alpha")
    expect(default).to_have_value("USD")
    expect(currency).to_have_value("USD")
    expect(language).to_have_value("en")
    expect(amount).to_contain_text("USD")
    currency.fill("CHF")
    expect(default).to_have_value("USD")
    expect(page.locator("#cust-save-btn")).to_be_disabled()
    choose("Beta")
    expect(default).to_have_value("")
    expect(currency).to_have_value("EUR")
    expect(amount).to_contain_text("EUR")
    language.select_option("en")
    default.fill("gbp")
    expect(default).to_have_value("GBP")
    expect(currency).to_have_value("GBP")
    expect(language).to_have_value("en")
    currency.fill("CAD")
    page.locator('[name="buyer_invoice_language"]').select_option("de")
    expect(currency).to_have_value("CAD")
    expect(price).to_have_value("123.45")
    page.locator("#cust-save-btn").click()
    with page.expect_response(lambda r: "/customers/save?" in r.url and r.status == 200):
        page.locator("#change-confirm-button").click()
    assert app.load_customers()[1]["invoice_currency"] == "GBP"
    page.locator("#cust-new-btn").click()
    expect(default).to_have_value("")
    expect(currency).to_have_value("EUR")
    choose("Beta")
    expect(currency).to_have_value("GBP")


def test_export_and_archive_use_currency_override(client, live_page):
    from playwright.sync_api import expect

    data = FORM | {"buyer_invoice_currency": "USD", "currency": "CHF"}
    assert export_invoice(client, data=data).status_code == 200
    assert app.load_customers()[0]["invoice_currency"] == "USD"
    pdf = app.OUTPUT_DIR / f'Invoice_{FORM["number"]}.pdf'
    assert b"InvoiceCurrencyCode>CHF<" in app.extract_xml_from_pdf(pdf.read_bytes())
    archived = json.loads(pdf.with_suffix(".json").read_bytes())
    assert archived["invoice"]["currency"] == "CHF"
    assert "invoice_currency" not in archived["buyer"]
    page = open_editor(live_page, f"/?from={pdf.name}")
    expect(page.locator('[name="buyer_invoice_currency"]')).to_have_value("USD")
    expect(page.locator('[name="currency"]')).to_have_value("CHF")
    expect(page.frame_locator("#preview-frame").locator(".grand .amt")).to_contain_text("CHF")


def test_currency_default_reaches_export_without_an_override(client):
    data = FORM | {"buyer_invoice_currency": "usd"}
    assert export_invoice(client, data=data).status_code == 200
    pdf = app.OUTPUT_DIR / f'Invoice_{FORM["number"]}.pdf'
    assert b"InvoiceCurrencyCode>USD<" in app.extract_xml_from_pdf(pdf.read_bytes())
    assert app.load_customers()[0]["invoice_currency"] == "USD"
