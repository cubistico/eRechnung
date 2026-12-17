"""Form and designer regressions from the 1.5 review, with isolated fictional data."""

import json
from datetime import date
from decimal import Decimal
from xml.etree import ElementTree

import pytest
from helpers import export_invoice
from test_browser_workflows import browser as browser
from test_browser_workflows import fill_invoice, open_editor, submit_invoice
from test_browser_workflows import live_page as live_page
from test_invoice_revisions import SOURCE
from test_issuer_profiles import FORM
from test_issuer_profiles import client as client
from test_issuer_profiles import fast_generation as fast_generation

import app as m
from zugferd import extract_xml_from_pdf


def test_reselecting_customer_keeps_reduced_rate_in_archived_cancellation(live_page, client):
    from playwright.sync_api import expect

    original = FORM | {"tax_treatment": "de_7", "buyer_payment_term_days": "14"}
    assert export_invoice(client, data=original).status_code == 200
    page = open_editor(live_page, f"/?correction_source={SOURCE}&doc_type=381")
    page.locator("[name=buyer_name]").click()
    page.locator(".combo-menu:visible .combo-opt").first.click()
    expect(page.locator("#tax_treatment")).to_have_value("de_7")
    assert submit_invoice(page) == 200
    documents = list(m.OUTPUT_DIR.glob("*.pdf"))
    assert len(documents) == 2
    for pdf in documents:
        xml = ElementTree.fromstring(extract_xml_from_pdf(pdf.read_bytes()))
        assert Decimal(xml.findtext(".//{*}GrandTotalAmount")) == Decimal("107.00")


@pytest.mark.parametrize("days", [0, 30])
def test_archive_template_uses_saved_payment_term(client, live_page, fast_generation, days):
    from playwright.sync_api import expect

    original = FORM | {"buyer_payment_term_days": str(days)}
    assert export_invoice(client, data=original).status_code == 200
    page = open_editor(live_page, f"/?from={SOURCE}")
    expect(page.locator("[name=buyer_payment_term_days]")).to_have_value(str(days))
    issue = date.fromisoformat(page.locator("[name=issue_date]").input_value())
    due = date.fromisoformat(page.locator("[name=due_date]").input_value())
    assert (due - issue).days == days


def test_country_change_clears_state_in_form_and_export(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    fill_invoice(page)
    country, state = page.locator("#buyer_country"), page.locator("#buyer_state")
    country.select_option("US")
    state.select_option("WA")
    country.select_option("AU")
    expect(state).to_have_value("")  # Western Australia is not Washington.
    state.select_option("WA")
    country.select_option("DE")
    expect(state).to_be_hidden()
    expect(state).to_have_value("")
    assert submit_invoice(page) == 200
    pdf, = m.OUTPUT_DIR.glob("*.pdf")
    xml = ElementTree.fromstring(extract_xml_from_pdf(pdf.read_bytes()))
    assert xml.find(".//{*}BuyerTradeParty//{*}CountrySubDivisionName") is None
    assert not json.loads(pdf.with_suffix(".json").read_bytes())["buyer"].get("state")


def test_archive_actions_protect_the_draft_until_confirmed(client, live_page, fast_generation):
    from playwright.sync_api import expect

    assert export_invoice(client, data=FORM).status_code == 200
    page = open_editor(live_page)
    description = page.locator("[name=description]").first
    description.fill("Unsaved work")
    page.locator("#settings-toggle").click()
    menu = page.locator(".row-menu").first
    dialog = page.locator("#archive-load-dialog")
    for action in (".archive-revise-form button", 'a[href*="correction_source="]', 'a[href*="from="]'):
        menu.locator("summary").click()
        menu.locator(action).click()
        expect(dialog).to_be_visible()
        dialog.press("Escape")
        expect(dialog).to_be_hidden()
        expect(description).to_have_value("Unsaved work")
    menu.locator("summary").click()
    menu.locator('a[href*="from="]').click()
    with page.expect_navigation():
        dialog.locator('button[value="load"]').click()
    expect(description).to_have_value(FORM["description"])


def test_return_from_pdf_finishes_interrupted_designer_preview(live_page):
    from playwright.sync_api import expect

    page = open_editor(live_page)
    page.locator("#design-open").click()
    frame = page.frame_locator("#design-frame")
    expect(frame.locator("body")).to_have_attribute("data-render-state", "ready")
    expect(frame.locator(".designer-page")).to_have_count(1)
    # Dispatch both actions in one task to reliably beat the preview debounce.
    page.evaluate("""() => {
        const sample = document.querySelector('#design-sample');
        sample.value = 'long';
        sample.dispatchEvent(new Event('change', {bubbles:true}));
        document.querySelector('#design-pdf').click();
    }""")
    expect(page.locator("#design-pdf-frame")).to_be_visible()
    page.locator("#design-pdf").click()
    expect(page.locator("#design-sample")).to_have_value("long")
    expect(frame.locator(".designer-page").nth(1)).to_be_attached()


@pytest.mark.parametrize("inplace", [False, True])
def test_csv_reveal_failure_shows_saved_path(client, live_page, monkeypatch, fast_generation, inplace):
    from playwright.sync_api import expect

    assert export_invoice(client, data=FORM).status_code == 200
    monkeypatch.setitem(m.app.config, "DESKTOP", True)
    page = open_editor(live_page, "/" if inplace else "/validate")
    if inplace:
        page.locator("#settings-toggle").click()
    message = "CSV saved to /example/invoices.csv. Folder unavailable."
    methods = []

    def export(route):
        methods.append(route.request.method)
        route.fulfill(json={"ok": True, "revealed": False, "message": message})

    page.route("**/export/csv**", export)
    page.locator(".row-menu summary").first.click()
    page.locator(".csv-export-btn").first.click()
    expect(page.locator("[data-archive-csv-status]").first).to_have_text(message)
    page.locator("[data-archive-select]").click()
    page.locator("[data-archive-all]").check()
    page.locator('#archive-selection button[type="submit"]').click()
    expect(page.locator("[data-archive-export-status]")).to_have_text(message)
    assert methods == ["GET", "POST"]
