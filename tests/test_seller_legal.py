"""Company details belong to the issuer, including its archived snapshot."""
import io
import json

import pytest
from helpers import confirmed_post, export_invoice
from lxml import html
from pypdf import PdfReader
from test_browser_workflows import browser as browser
from test_browser_workflows import live_page as live_page
from test_browser_workflows import open_editor
from test_designer_layout_matrix import curated_invoice
from test_invoice_revisions import SOURCE, begin, save
from test_issuer_profiles import FORM, SELLER, add_issuer, revision
from test_issuer_profiles import client as client

import app
from designer_preview import paginated_preview
from invoice_core import render_invoice_preview
from zugferd import _render_pdf_document, extract_xml_from_pdf, render_html_pdf

DETAILS = {
    "legal_form": "GmbH", "registered_office": "Hamburg", "register_court": "Amtsgericht Hamburg",
    "register_number": "HRB 123456", "managing_directors": "Lea Beispiel, Timo Muster",
    "legal_extra": "Zusatz <A> & B\nZweite Zeile",
}


def test_optional_company_fields_do_not_change_legacy_issuer_or_invoice():
    empty = dict.fromkeys(DETAILS, "  ")
    legacy = app.apply_seller_form(SELLER.copy(), {})
    assert app.apply_seller_form(legacy.copy(), empty) == legacy
    _, buyer, inv, items = curated_invoice("clear-v2", "short", "de")
    original = render_invoice_preview(legacy, buyer, inv, items)[0]
    assert render_invoice_preview(legacy | empty, buyer, inv, items)[0] == original
    assert "seller-legal" not in original


def test_company_details_persist_per_issuer_and_in_archived_invoice(client):
    other, _ = add_issuer(client)

    def update(fields):
        response = confirmed_post(client, "/settings/autosave", data={
            "issuer": "default", "seller_revision": revision(client), **fields,
        })
        assert response.status_code == 204

    update(DETAILS | {"register_number": " HRB 123456 "})
    update({"phone": "+493012345679"})
    other_form = html.fromstring(client.get("/", query_string={"issuer": other}).data)
    assert other_form.xpath('//input[@name="register_number"]/@value') == [""]
    assert "open" not in other_form.get_element_by_id("company-details").attrib
    assert export_invoice(client, data=FORM | {"issuer": "default"}).status_code == 200
    path = app.OUTPUT_DIR / SOURCE
    archived = json.loads(path.with_suffix(".json").read_bytes())
    assert DETAILS.items() <= archived["seller"].items()
    pdf = path.read_bytes()
    assert b"HRB 123456" in extract_xml_from_pdf(pdf)
    assert "HRB 123456" in PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    update(dict.fromkeys(DETAILS, ""))
    assert not DETAILS.keys() & json.loads(app.SELLER_FILE.read_bytes()).keys()
    editor_url = begin(client)
    editor = html.fromstring(client.get(editor_url).data)
    assert editor.xpath('//fieldset[@disabled]//input[@name="register_number"]/@value') == ["HRB 123456"]
    assert path.read_bytes() == pdf
    # Revising an unsent invoice may change its language, but keeps its issuer snapshot.
    assert save(client, editor_url, language="de").status_code == 200
    revised = path.read_bytes()
    xml = extract_xml_from_pdf(revised).decode()
    assert "HRB 123456" in xml and "Geschäftsführung" in xml
    text = PdfReader(io.BytesIO(revised)).pages[0].extract_text()
    assert "Sitz" in text and "Hamburg" in text


@pytest.mark.parametrize("style", ["columns", "four_columns", "two_columns", "compact"])
def test_company_details_follow_footer_layout_on_every_page(style):
    seller, buyer, inv, items = curated_invoice("clear-v2", "long", "de")
    seller.update(tax_number="123/456/78910", show_tax_number=False)
    inv["design"] = inv["design"] | {"page_footer_style": style}
    markup = render_invoice_preview(seller | DETAILS, buyer, inv, items)[0]
    assert "Zusatz &lt;A&gt; &amp; B" in markup
    footer = html.fromstring(markup).get_element_by_id("invoice-page-footer")
    columns = footer.xpath('./table[@class="footer-columns"]/tr[1]/td')
    assert len(columns) == {"columns": 3, "four_columns": 4, "two_columns": 2, "compact": 3}[style]
    assert seller["email"] in columns[0].text_content()
    assert "Telefon" not in footer.text_content() and "E-Mail" not in footer.text_content()
    assert seller["iban"] in columns[1 if style == "compact" else -1].text_content()
    register = (columns[0] if style == "two_columns" else footer.find('.//td[@class="footer-register"]')).text_content()
    assert "HRB 123456" in register and "Sitz: Hamburg" in register and seller["vat_id"] in register
    management = (footer.find('.//td[@class="footer-management"]').text_content()
                  if style == "four_columns" else register)
    assert DETAILS["managing_directors"] in management
    assert not footer.xpath('./div[@class="seller-legal"]')
    pages = PdfReader(io.BytesIO(render_html_pdf(markup))).pages
    assert len(pages) > 1
    for page in pages:
        text = page.extract_text()
        assert seller["tax_number"] not in text
        directors = "Geschäftsführung" if style in ("compact", "two_columns") else "Geschäftsführer"
        for value in ("HRB 123456", "Sitz", directors, "Zweite Zeile", seller["vat_id"]):
            assert text.count(value) == 1


@pytest.mark.parametrize("style", ["columns", "four_columns"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_company_footer_aligns_directors_and_keeps_bank_details_together(style, language):
    seller, buyer, inv, items = curated_invoice("clear-v2", "short", language)
    seller.update(register_court="Amtsgericht Düren", register_number="HRB 442213",
                  managing_directors="Daniel Crostini\nLaura Schmagenfeld", account_name="Musteratelier GmbH")
    inv["design"] = inv["design"] | {"page_footer_style": style}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    page = _render_pdf_document(markup).pages[0]
    footer = next(box for box in page._page_box.children if getattr(box, "at_keyword", "") == "@bottom-center")
    lines = {box.text: box for box in footer.descendants() if getattr(box, "text", "").strip()}
    label = "Geschäftsführer" if language == "de" else "Managing directors"
    court = lines["Amtsgericht Düren"]
    iban = lines[seller["iban"]]
    assert lines["Musteratelier GmbH"].position_x == pytest.approx(iban.position_x, abs=.2)
    heading = lines["Bankverbindung" if language == "de" else "Bank details"]
    if style == "four_columns":
        first, second = lines["Daniel Crostini"], lines["Laura Schmagenfeld"]
        directors = lines[label]
        assert first.position_x == pytest.approx(second.position_x, abs=.2)
        assert first.position_y < second.position_y
        assert directors.position_y == pytest.approx(heading.position_y, abs=.2)
        assert directors.position_x == pytest.approx(first.position_x, abs=.2)
        assert lines[seller["email"]].position_x < directors.position_x < iban.position_x
        assert directors.position_y < first.position_y
        assert directors.position_x < court.position_x < iban.position_x
        assert first.position_y == pytest.approx(court.position_y, abs=.2)
    else:
        register = html.fromstring(markup).find('.//td[@class="footer-register"]')
        assert len(register.findall('./div[@class="footer-heading"]')) == 1
        assert " ".join(register[-1].text_content().split()) == f"{label}: Daniel Crostini, Laura Schmagenfeld"
        register_heading = lines["Registergericht" if language == "de" else "Register court"]
        assert register_heading.position_y == pytest.approx(heading.position_y, abs=.2)
        assert lines[seller["email"]].position_x < court.position_x < iban.position_x
        assert lines["Daniel Crostini,"].position_y > lines[seller["vat_id"]].position_y
        assert lines["Laura Schmagenfeld"].position_x == pytest.approx(court.position_x, abs=.2)


@pytest.mark.parametrize("with_bank", [False, True])
@pytest.mark.parametrize("with_directors", [False, True])
def test_three_columns_without_contact_or_court_omit_empty_groups(with_bank, with_directors):
    seller, buyer, inv, items = curated_invoice("clear-v2", "short", "de")
    seller.update(phone="", email="", web="")
    if not with_bank:
        seller["iban"] = ""
    if with_directors:
        seller["managing_directors"] = "Lea Beispiel\n\n Timo Muster"
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    footer = html.fromstring(markup).get_element_by_id("invoice-page-footer")
    columns = footer.xpath("./table/tr/td")
    assert len(columns) == 1 + with_directors + with_bank
    assert not footer.xpath('.//td[@class="footer-contact"]')
    if with_bank:
        assert columns[-1].get("class") == "footer-bank"
    if with_directors:
        assert columns[1][0].text_content().strip() == "Gesellschaftsangaben"
        assert " ".join(columns[1][-1].text_content().split()) == "Geschäftsführer: Lea Beispiel, Timo Muster"
        assert seller["managing_directors"] == "Lea Beispiel\n\n Timo Muster"


def example_invoice(registered):
    seller, buyer, inv, items = curated_invoice("clear-v2", "short", "de")
    seller.update(name="Musteratelier GmbH" if registered else "Jonas Beispiel",
                  address_line="Musterstraße 1", phone="+493012345", email="hallo@example.org",
                  web="www.example.org", bank_name="Beispielbank", bic="BYLADEM1001")
    seller["account_name"] = seller["name"]
    if registered:
        seller.update(register_court="Amtsgericht Düren", register_number="HRB 442213",
                      registered_office="Düren", managing_directors="Daniel Crostini\nLaura Schmagenfeld")
    return seller, buyer, inv, items


@pytest.mark.parametrize("registered", [False, True])
@pytest.mark.parametrize("language", ["de", "en"])
def test_two_columns_groups_issuer_and_bank_in_balanced_rows(registered, language):
    seller, buyer, inv, items = example_invoice(registered)
    inv["language"] = language
    inv["design"] = inv["design"] | {"page_footer_style": "two_columns"}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    footer = html.fromstring(markup).get_element_by_id("invoice-page-footer")
    left, right = footer.xpath("./table/tr/td")
    de = language == "de"
    company = [seller["name"], "Musterstraße 1 10115 Berlin", "+493012345 hallo@example.org www.example.org"]
    taxes = ("USt-IdNr.: " if de else "VAT ID: ") + seller["vat_id"]
    bank = ["Bankverbindung" if de else "Bank details", seller["name"], seller["iban"]]
    if registered:
        company.append(("Geschäftsführung: " if de else "Managing directors: ") + "Daniel Crostini, Laura Schmagenfeld")
        company.append(("Sitz: " if de else "Registered office: ") + "Düren Amtsgericht Düren HRB 442213 " + taxes)
        bank.extend(["Beispielbank", "BYLADEM1001"])
    else:
        company.append(taxes)
        bank.append("Beispielbank BYLADEM1001")
    for cell, expected in ((left, company), (right, bank)):
        assert [" ".join(row.text_content().split()) for row in cell] == expected

    page = _render_pdf_document(markup).pages[0]
    box = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
    first, second = [b for b in box.descendants() if type(b).__name__ == "TableCellBox"]
    assert first.border_width() == pytest.approx(.64 * (first.border_width() + second.border_width()))
    for cell in (first, second):
        assert len(cell.children) == len(company)
        assert all(len(block.children) == 1 for block in cell.children)


@pytest.mark.parametrize("language,align,labels", [("de", "right", "off"), ("de", "left", "on"), ("en", "left", "off")])
def test_two_columns_wraps_vat_as_one_entry_without_a_separator_at_the_break(language, align, labels):
    seller, buyer, inv, items = example_invoice(True)
    seller["legal_form"] = "GmbH"
    inv["language"] = language
    inv["design"] = inv["design"] | {"page_footer_style": "two_columns", "page_footer_bank_align": align,
                                     "page_footer_bank_labels": labels}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    document = _render_pdf_document(markup)
    footer = next(b for b in document.pages[0]._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
    issuer = next(b for b in footer.descendants() if type(b).__name__ == "TableCellBox")
    register, taxes = issuer.children[-1].children
    vat = ("USt-IdNr.: " if language == "de" else "VAT ID: ") + seller["vat_id"]
    assert [b.text.strip() for b in taxes.descendants() if getattr(b, "text", "").strip()] == [vat]
    assert taxes.children[0].position_x == pytest.approx(issuer.content_box_x(), abs=.2)
    # The last gap collapses completely, including its painted dot. The
    # remaining gaps between the four entries on the first line stay visible.
    gaps = [b for b in register.children if b.element.get("class") == "footer-separator"]
    assert len(gaps) == 4
    assert all(gap.width > 0 and gap.background.layers[0].image for gap in gaps[:-1])
    assert gaps[-1].width == pytest.approx(0, abs=.01)
    text = PdfReader(io.BytesIO(document.write_pdf())).pages[0].extract_text()
    assert vat in text
    assert "HRB 442213 " + vat in " ".join(text.split())


def test_two_columns_without_payment_uses_full_width_and_omits_empty_fields():
    seller, buyer, inv, items = example_invoice(True)
    seller.update(iban="", phone="", web="", vat_id="", tax_number="123/456/789", show_tax_number=True)
    inv["design"] = inv["design"] | {"page_footer_style": "two_columns"}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    footer = html.fromstring(markup).get_element_by_id("invoice-page-footer")
    company, = footer.xpath("./table/tr/td")
    assert company[2].text_content().strip() == seller["email"]
    assert " ".join(company[-1].text_content().split()) == (
        "Sitz: Düren Amtsgericht Düren HRB 442213 Steuernummer: 123/456/789")
    page = _render_pdf_document(markup).pages[0]
    box = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
    cell, = [b for b in box.descendants() if type(b).__name__ == "TableCellBox"]
    assert cell.border_width() == pytest.approx(box.width)


@pytest.mark.parametrize("registered", [False, True])
@pytest.mark.parametrize("closing", ["stacked", "compact", "columns"])
def test_closing_without_page_footer_places_company_details_below_signoff(registered, closing):
    seller, buyer, inv, items = example_invoice(registered)
    inv["design"] = inv["design"] | {"footer_position": "flow", "footer": closing}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    page, = _render_pdf_document(markup).pages
    blocks = {box.element.get("class"): box for box in page._page_box.descendants()
              if box.element is not None and type(box).__name__ == "BlockBox"}
    pay = blocks["pay"]
    signoff = blocks["signoff"]
    gap = 6 * 96 / 25.4
    if closing == "columns":
        assert signoff.border_box_y() == pytest.approx(pay.border_box_y(), abs=.2)
        assert signoff.border_box_x() > pay.border_box_x() + pay.border_width()
    else:
        assert signoff.border_box_y() - pay.border_box_y() - pay.border_height() == pytest.approx(gap, abs=.2)
    if registered:
        legal = blocks["seller-legal"]
        assert legal.style["font_size"] == signoff.style["font_size"] == pay.style["font_size"]
        bottom = max(b.border_box_y() + b.border_height() for b in (pay, signoff))
        assert legal.content_box_y() - bottom == pytest.approx(gap, abs=.2)
        assert legal.content_box_x() == pytest.approx(pay.content_box_x(), abs=.2)
        assert legal.width == pytest.approx(174 * 96 / 25.4, abs=.2)
        assert len(legal.children) == 1
        assert legal.element.text == ("Sitz: Düren · Amtsgericht Düren · HRB 442213 · "
                                      "Geschäftsführung: Daniel Crostini, Laura Schmagenfeld")
        assert seller["managing_directors"] == "Daniel Crostini\nLaura Schmagenfeld"
    else:
        assert "seller-legal" not in blocks
    if closing != "compact":
        assert len(pay.element.findall("./table//tr")) == 4
        return
    assert len(pay.children) == 1
    bank = [b for b in pay.descendants() if getattr(b, "text", "").strip()]
    assert bank[0].style["font_weight"] == 700
    assert bank[0].style["color"] == bank[1].style["color"]
    assert all(b.style["font_size"] == pay.style["font_size"] for b in bank)
    assert bank[1].position_x > bank[0].position_x + bank[0].width
    text = " ".join(b.text.strip() for b in bank)
    assert text == f"Bankverbindung: {seller['account_name']} {seller['iban']} Beispielbank {seller['bic']}"
    separators = [b for b in pay.children[0].children if b.element.get("class") == "bank-separator"]
    assert len(separators) == 3
    for gap in separators:
        dot = gap.background.layers[0].image
        assert dot.shape == "circle" and dot.size == "closest-side"
        assert dot.stop_positions[-1].value <= 30
        gray = dot.colors[0].coordinates
        assert gray[0] == gray[1] == gray[2]
        assert bank[0].style["color"].coordinates[0] < gray[0] < 1
        assert gap.width > pay.style["font_size"] * .8


@pytest.mark.parametrize("registered", [False, True])
def test_compact_footer_fits_contact_bank_and_directors_in_one_line_each(registered):
    seller, buyer, inv, items = example_invoice(registered)
    inv["design"] = inv["design"] | {"page_footer_style": "compact"}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    page = _render_pdf_document(markup).pages[0]
    footer = next(box for box in page._page_box.children if getattr(box, "at_keyword", "") == "@bottom-center")
    rows = {}
    for box in footer.descendants():
        if getattr(box, "text", "").strip():
            rows.setdefault(round(box.position_y), []).append(box.text.strip())
    assert len(rows) == (3 if registered else 2)
    contact, bank, *company = rows.values()
    assert contact[:6] == [seller["name"], "Musterstraße 1", "10115 Berlin", seller["phone"],
                           seller["email"], seller["web"]]
    assert bank == ["Bankverbindung", seller["account_name"], seller["iban"], "Beispielbank", seller["bic"]]
    if registered:
        assert "Geschäftsführung: Daniel Crostini, Laura Schmagenfeld" in company[0]
        assert "HRB 442213" in company[0] and seller["vat_id"] in company[0]
    else:
        assert seller["vat_id"] in contact


@pytest.mark.parametrize("alignment", ["left", "center", "right"])
def test_compact_footer_wraps_long_director_list_in_the_register_row(alignment):
    seller, buyer, inv, items = curated_invoice("editorial-v2", "short", "de")
    names = [f"Alexander Beispiel-Mustermann {i:03}" for i in range(16)]
    seller.update(register_court="Amtsgericht Berlin Charlottenburg", register_number="HRB 123456",
                  legal_form="GmbH", registered_office="Berlin", managing_directors="\n".join(names),
                  legal_extra="Erste Zeile\nZweite Zeile")
    inv["design"] = inv["design"] | {"page_footer_align": alignment}
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    document = _render_pdf_document(markup)
    page, = document.pages
    footer = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
    row = next(b for b in footer.descendants() if b.element is not None and b.element.get("class") == "footer-register")
    # Guard the expensive shrink-to-fit case without timing the renderer. The
    # names must span several row lines, not one auto-sized inline block.
    lines = [line for line in row.children if any("Alexander" in getattr(b, "text", "") for b in line.descendants())]
    assert len(lines) > 1
    fraction = {"left": 0, "center": .5, "right": 1}[alignment]
    for line in lines:
        assert line.width <= row.width + .2
        assert line.position_x == pytest.approx(row.content_box_x() + (row.width - line.width) * fraction, abs=.2)
    text = PdfReader(io.BytesIO(document.write_pdf())).pages[0].extract_text()
    assert "Erste Zeile\nZweite Zeile" in text
    assert "".join(("Geschäftsführung: " + ", ".join(names)).split()) in "".join(text.split())


@pytest.mark.parametrize("closing", ["stacked", "compact", "columns"])
@pytest.mark.parametrize("with_bank", [True, False])
def test_company_details_without_page_footer_follow_closing_layout(closing, with_bank):
    seller, buyer, inv, items = curated_invoice("standard", "long", "de")
    inv["design"] = inv["design"] | {"footer": closing}
    if not with_bank:
        seller["iban"] = ""
    markup = render_invoice_preview(seller | DETAILS, buyer, inv, items)[0]
    root = html.fromstring(markup)
    assert not root.xpath('//footer')
    closing_block = root.xpath('//*[@class="payment-end"]')[0]
    signoff = closing_block.find('./div[@class="signoff"]')
    assert "HRB 123456" in signoff.getnext().text_content()
    assert bool(closing_block.xpath('./div[@class="pay"]')) == with_bank
    pages = PdfReader(io.BytesIO(render_html_pdf(markup))).pages
    assert len(pages) > 1
    for index, page in enumerate(pages):
        text = page.extract_text()
        assert text.count("HRB 123456") == int(index == len(pages) - 1)


@pytest.mark.parametrize("position, style", [("page", "compact"), ("page", "two_columns"), ("page", "columns"),
                                             ("flow", "stacked"), ("flow", "columns")])
def test_long_company_information_can_continue_on_another_page(position, style):
    seller, buyer, inv, items = curated_invoice("editorial-v2", "short", "en")
    field = "page_footer_style" if position == "page" else "footer"
    inv["design"] = inv["design"] | {"footer_position": position, field: style}
    names = [f"Alex Example-{i:03}" for i in range(120)]
    seller.update(register_number="HRB 123456", managing_directors="\n".join(names))
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    pages = paginated_preview(markup)["pages"]
    assert len(pages) > 1
    if position == "page":
        assert all("HRB 123456" in page["text"] for page in pages)
    else:
        assert sum(page["text"].count("HRB 123456") for page in pages) == 1
    assert all(any(r["module"] == "footer" for r in page["regions"])
               for page in pages if "Alex Example" in page["text"])
    text = "\n".join(page["text"] for page in pages)
    assert text.count("Managing directors") == 1
    assert all(text.count(name) == 1 for name in names)


@pytest.mark.parametrize("language, label", [("de", "Registernummer"), ("en", "Registration number")])
def test_company_details_keyboard_save_and_reopen(live_page, language, label):
    from playwright.sync_api import expect

    page, base = live_page
    page.context.add_cookies([{"name": "lang", "value": language, "url": base}])
    open_editor(live_page, "/?edit_issuer=1")
    group = page.locator("#company-details")
    expect(group.get_by_label(label)).to_be_hidden()
    group.locator("summary").press("Enter")
    fields = DETAILS | {"managing_directors": "Lea Beispiel\nTimo Muster"}
    for field, value in fields.items():
        group.locator(f'[name="{field}"]').fill(value)
    page.locator('#settings-form button[type="submit"]').press("Enter")
    expect(page.locator("#change-confirmation")).to_contain_text(label)
    with page.expect_response(lambda r: "/settings/autosave" in r.url and r.status == 204):
        page.locator("#change-confirm-button").press("Enter")
    page.reload()
    expect(group.get_by_label(label)).to_be_visible()
    for field, value in fields.items():
        expect(group.locator(f'[name="{field}"]')).to_have_value(value)
    page.locator("#design-open").click()
    page.locator('[data-module="page_footer"]').click()
    preview = page.frame_locator("#design-frame")
    for style in ("columns", "four_columns", "two_columns"):
        page.locator(f'[data-property="page_footer_style"][data-value="{style}"]').press("Enter")
        expect(preview.locator("body")).to_have_attribute("data-design-page-footer-style", style)
        names = "Lea Beispiel Timo Muster" if style == "four_columns" else "Lea Beispiel, Timo Muster"
        expect(preview.locator(".page-text").first).to_contain_text(names)
        expect(preview.locator(".page-text").first).to_contain_text("HRB 123456")
