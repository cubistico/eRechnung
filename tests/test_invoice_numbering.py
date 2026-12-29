"""Per-issuer annual series and explicit overrides."""
import pytest
from helpers import confirmed_post, export_invoice
from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_issuer_profiles import FORM, SELLER, YEAR, revision
from test_issuer_profiles import client as client
from test_issuer_profiles import fast_generation as fast_generation

import app
from invoice_numbering import compile_pattern, initial_number, numbering_plan

PATTERN = "1{yy}{nnn}-{cc}"


@pytest.mark.parametrize("value", ["{yyyy}", "{nnn}", "{mm}-{nnn}", "{yy}{nnn}{cc}", "../{yy}{nnn}",
                                   "{yy}{yyyy}{nnn}", "{yyyy}{nn}-{n}", "{yyyy}{nnn}-{cc}-{cc}"])
def test_invalid_patterns(value):
    with pytest.raises(ValueError):
        compile_pattern(value)


def test_four_digit_year_and_padding():
    plan = numbering_plan({"invoice_number_pattern": "RE-{YYYY}-{NNN}"}, ["RE-2025-999", "RE-2026-004"])
    assert initial_number(plan, 2025) == "RE-2025-1000"
    assert initial_number(plan, 2026) == "RE-2026-005"
    assert initial_number(plan, 2027) == "RE-2027-001"


def test_settings_and_customer(client):
    data = {"seller_revision": revision(client), "invoice_number_pattern": "{yy}"}
    assert client.post("/settings/autosave", data=data).status_code == 422
    data["invoice_number_pattern"] = PATTERN
    response = confirmed_post(client, "/settings/autosave", data=data)
    assert response.json["numbering"]["pattern"] == PATTERN
    assert app.load_seller()["invoice_number_pattern"] == PATTERN
    confirmed_post(client, "/customers/save", data=FORM | {"buyer_customer_id": "005"})
    assert app.load_customers()[0]["customer_id"] == "005"


def test_same_serial_for_another_customer_blocked(client, fast_generation):
    app._write_json(app.SELLER_FILE, SELLER | {"invoice_number_pattern": PATTERN})
    prefix = "1" + str(YEAR)[-2:] + "013-"
    data = FORM | {"number": prefix + "05", "buyer_customer_id": "05"}
    assert export_invoice(client, data=data).status_code == 200
    assert export_invoice(client, data=data).status_code == 200
    other = FORM | {"number": prefix + "10", "buyer_name": "Second", "buyer_customer_id": "10"}
    assert export_invoice(client, data=other).status_code == 409
    assert not (app.OUTPUT_DIR / f"Invoice_{prefix}10.pdf").exists()


def test_selection_date_and_manual_override(live_page):
    from playwright.sync_api import expect

    app._write_json(app.SELLER_FILE, SELLER | {"invoice_number_pattern": PATTERN, "last_invoice_number": "127003-24"})
    app._write_json(app.CUSTOMERS_FILE, [{"name": "Alpha", "customer_id": "05"}, {"name": "Beta", "customer_id": "10"}])
    page = open_editor(live_page)
    number = page.locator("#invoice-number")
    date = page.locator('[name="issue_date"]')
    date.fill("2027-01-03")
    expect(number).to_have_value("")
    for name, suffix in [("Alpha", "05"), ("Beta", "10")]:
        page.locator('[name="buyer_name"]').fill(name)
        page.locator(".combo-menu:visible .combo-opt").filter(has_text=name).click()
        expect(number).to_have_value("127004-" + suffix)
    date.fill("2028-01-03")
    expect(number).to_have_value("128001-10")
    number.fill("128021-10")
    date.fill("2027-01-03")
    expect(number).to_have_value("128021-10")
    page.locator("#suggest-number").click()
    expect(number).to_have_value("127004-10")
    page.locator('[name="buyer_customer_id"]').fill("3")
    expect(number).to_have_value("127004-03")


def test_directory_and_pattern_settings_in_editor(live_page, tmp_path):
    from playwright.sync_api import expect

    folder = tmp_path / "Invoices"
    folder.mkdir()
    (folder / "Invoice_127016-42.pdf").write_bytes(b"fixture")
    page = open_editor(live_page, "/?edit_issuer=1")
    page.locator('[name="invoice_number_pattern"]').fill(PATTERN)
    page.locator('#settings-form button[type="submit"]').last.click()
    page.locator("#change-confirm-button").click(timeout=4000)
    expect(page.locator("#invoice-number")).to_have_value("")
    page.locator("#settings-toggle").click()
    page.locator("#invoice-dir-input").fill(str(folder))
    page.locator('[name="invoice_yearly"]').check()
    with page.expect_response(lambda response: "/invoice-dir?" in response.url and response.status == 200):
        page.locator('.invoice-dir-form [type="submit"]').click()
    page.locator("#settings-toggle").click()
    page.locator('[name="issue_date"]').fill("2027-01-03")
    page.locator('[name="buyer_customer_id"]').fill("05")
    expect(page.locator("#invoice-number")).to_have_value("127017-05")
