"""Bank labels in the left-aligned two-column page footer."""
import pytest
from lxml import html
from test_designer_layout_matrix import MM, curated_invoice, inspect_document

from invoice_core import render_invoice_preview
from zugferd import _render_pdf_document


def labelled_invoice(language="de", scenario="short"):
    seller, buyer, inv, items = curated_invoice("clear-v2", scenario, language)
    inv["design"] = inv["design"] | {
        "page_footer_style": "two_columns", "page_footer_bank_align": "left", "page_footer_bank_labels": "on",
    }
    return seller, buyer, inv, items


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize("international", [False, True])
def test_bank_labels_follow_selected_account_and_skip_missing_values(language, international):
    seller, buyer, inv, items = labelled_invoice(language)
    holder = "Kontoinhaber" if language == "de" else "Account holder"
    if international:
        seller["accounts"] = [{"account_name": "A & B", "account_number": "9876543210",
                               "bank_name": "Second Bank", "routing": "123456789", "swift": "TESTUS00"}]
        inv["bank_account"] = "9876543210"
        expected = [(holder, "A & B"), ("Kontonummer" if language == "de" else "Account number", "9876543210"),
                    ("Bank", "Second Bank"), ("Routing / ABA", "123456789"), ("SWIFT/BIC", "TESTUS00")]
    else:
        seller.update(account_name="", bank_name="", bic="")
        expected = [(holder, seller["name"]), ("IBAN", seller["iban"])]
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    bank, = html.fromstring(markup).xpath('//td[@class="footer-bank"]')
    assert not bank.xpath('.//*[@class="footer-heading"]')
    assert [(row[0].text, row[1].text) for row in bank.xpath('./table/tr')] == expected


@pytest.mark.parametrize("other", [
    {"page_footer_bank_align": "right"}, {"footer_position": "flow"}, {"page_footer_style": "columns"},
    {"page_footer_style": "four_columns"}, {"page_footer_style": "compact"}, {"footer_version": "1"}, None,
])
def test_inactive_bank_labels_have_no_effect(other):
    seller, buyer, inv, items = labelled_invoice()
    if other is None:
        seller["iban"] = ""
    else:
        inv["design"].update(other)
    before = render_invoice_preview(seller, buyer, inv, items)[0]
    inv["design"]["page_footer_bank_labels"] = "off"
    assert before == render_invoice_preview(seller, buyer, inv, items)[0]


@pytest.mark.parametrize("language,header,details,explicit_date", [
    ("en", "right", "row", False), ("de", "split", "right", True),
])
def test_two_column_bank_follows_measured_letterhead_without_moving_it(language, header, details, explicit_date):
    seller, buyer, inv, items = labelled_invoice(language, "long")
    seller.pop("logo")
    seller.update(name="Mia Klein", email="mia@example.org", account_name="Mia Klein",
                  bank_name="Beispielbank für Design und Kommunikation", bic="BYLADEM1001")
    inv["design"].update(header=header, details=details, date_labels="on")
    if explicit_date:
        inv.update(service_start="2026-12-01", service_end="2026-12-01")

    def render(align, labels):
        settings = inv["design"] | {"page_footer_bank_align": align, "page_footer_bank_labels": labels}
        return _render_pdf_document(render_invoice_preview(seller, buyer, inv | {"design": settings}, items)[0])

    def body_text(doc):
        body = next(b for b in doc.pages[0]._page_box.children if b.element_tag == "html")
        return [b for b in body.descendants() if getattr(b, "text", "").strip()]

    reference = body_text(render("right", "off"))
    axis = next(b.position_x for b in reference if b.text == seller["phone"])
    assert axis > 150 * MM
    phone_label = next(b for b in reference if b.text in ("Telefon", "Phone"))
    label_end = phone_label.position_x + phone_label.width
    for labels in ("off", "on"):
        doc = render("left", labels)
        assert len(doc.pages) > 1
        assert not (errors := inspect_document(doc, len(items))), errors
        text = body_text(doc)
        assert next(b.position_x for b in text if b.text == seller["phone"]) == pytest.approx(axis, abs=.1)
        dates = [b for b in text if b.element.get("class") == "date-value"]
        assert len(dates) == 3 and all(b.position_x == pytest.approx(axis, abs=.1) for b in dates)
        for page in doc.pages:
            bank = next(b for b in page._page_box.descendants()
                        if b.element is not None and b.element.get("class") == "footer-bank")
            lines = [b for b in bank.descendants() if getattr(b, "text", "").strip()]
            keys = [b for b in lines if b.element_tag == "th"]
            values = [b for b in lines if b.element_tag != "th"]
            assert len(keys) == (4 if labels == "on" else 0)
            assert all(b.position_x + b.width == pytest.approx(label_end, abs=.1) for b in keys)
            assert all(b.position_x == pytest.approx(axis, abs=.1) for b in values)
            assert seller["iban"] in [b.text for b in values]
            assert seller["bank_name"] in " ".join(b.text.strip() for b in values)
            assert not any(seller["bank_name"] in b.text for b in values)


@pytest.mark.parametrize("font", ["sans", "serif", "mono", "geist_mono", "dm_mono"])
@pytest.mark.parametrize("field,identifier", [
    ("iban", "DE02 1203 0000 0000 2020 51"), ("iban", "GB29NWBK60161331926819"),
    ("iban", "ES9121000418450200051332"), ("iban", "ES91 2100 0418 4502 0005 1332"),
    ("account_number", "123456789012345678901234"), ("account_number", "1234567890123456789012345"),
])
def test_selected_account_number_fits_without_moving_sender_on_footer_toggle(font, field, identifier):
    seller, buyer, inv, items = labelled_invoice("en")
    seller.pop("logo")
    seller["accounts"] = [{field: identifier, "bank_name": "International Example Bank"}]
    seller["iban"] = "DE89370400440532013000"
    inv.update(bank_account=identifier, service_start="2026-12-01", service_end="2026-12-01")
    inv["design"].update(font=font, date_labels="on")
    positions = []
    for position in ("flow", "page"):
        inv["design"]["footer_position"] = position
        doc = _render_pdf_document(render_invoice_preview(seller, buyer, inv, items)[0])
        text = [b for b in doc.pages[0]._page_box.descendants() if getattr(b, "text", "").strip()]
        positions.append(next(b.position_x for b in text if b.text == seller["phone"]))
        if position == "page":
            line, = [b for b in text if b.text == identifier]
            assert line.position_x == pytest.approx(positions[0], abs=.1)
            assert line.position_x + line.width <= 192 * MM + .1
    assert positions[0] == pytest.approx(positions[1], abs=.1)


@pytest.mark.parametrize("font", ["sans", "serif", "mono", "geist_mono", "dm_mono"])
@pytest.mark.parametrize("labels,iban", [
    ("on", "PT50 0002 0123 1234 5678 9015 4"),
    ("off", "PT50000201231234567890154"),
    ("on", "FR1420041010050500013M02606"),
    ("on", "EG38 0019 0005 0000 0000 2631 8000 2"),
    ("on", "JO94 CBJO 0010 0000 0000 0131 0003 02"),
    ("on", "RU03 0445 2522 5408 1781 0538 0913 1041 9"),
    ("off", "MT84MALT011000012345MTLCAST001S"),
])
def test_long_iban_only_widens_the_bank_column(font, labels, iban):
    seller, buyer, inv, items = labelled_invoice()
    seller.pop("logo")
    reference = "DE02 1203 0000 0000 2020 51" if " " in iban else seller["iban"]
    seller.update(name="Mia Klein", iban=reference, accounts=[{"iban": iban, "bank_name": "Beispielbank"}])
    inv["design"].update(font=font, date_labels="on", page_footer_bank_labels=labels)

    def render(account):
        markup = render_invoice_preview(seller, buyer, inv | {"bank_account": account}, items)[0]
        doc = _render_pdf_document(markup)
        assert not (errors := inspect_document(doc, len(items))), errors
        text = [b for b in doc.pages[0]._page_box.descendants() if getattr(b, "text", "").strip()]
        phone = next(b for b in text if b.text == seller["phone"])
        dates = [b for b in text if b.element.get("class") == "date-value"]
        assert len(dates) == 3 and all(b.position_x == pytest.approx(phone.position_x, abs=.1) for b in dates)
        line, = [b for b in text if b.text == account]
        assert line.position_x + line.width <= 192 * MM + .1
        return phone.position_x, line

    sender, bank = render(reference)
    assert bank.position_x == pytest.approx(sender, abs=.1)
    long_sender, long_bank = render(iban)
    assert long_sender == pytest.approx(sender, abs=.1)
    # Keep the shared axis if the IBAN fits. Otherwise allow the same 2 px
    # right gap as the sender and a small tolerance for font shaping.
    expected = min(sender, 192 * MM - 2 - long_bank.width)
    assert long_bank.position_x == pytest.approx(expected, abs=.75 * MM)


@pytest.mark.parametrize("header,density,language", [
    ("right", "standard", "de"), ("split", "airy", "en"), ("center", "compact", "de"),
])
def test_printed_bank_labels_share_letterhead_grid_and_footer_baselines(header, density, language):
    seller, buyer, inv, items = labelled_invoice(language, "long")
    inv["design"].update(header=header, density=density)
    seller.update(account_name="Jonas Beispiel", bic="BYLADEM1001")
    if header == "center":
        seller["bank_name"] = "International Example Bank for Design and Communication " * 3
    document = _render_pdf_document(render_invoice_preview(seller, buyer, inv, items)[0])
    assert len(document.pages) > 1
    assert not (errors := inspect_document(document, len(items))), errors
    first = [b for b in document.pages[0]._page_box.descendants() if getattr(b, "text", "").strip()]
    axis = next(b.position_x for b in first if b.text.startswith(("Datum:", "Date:")))
    if header != "center":
        assert next(b.position_x for b in first if b.text == seller["phone"]) == pytest.approx(axis, abs=.1)
    for page in document.pages:
        footer = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
        company, bank = [b for b in footer.descendants() if type(b).__name__ == "TableCellBox"
                         and b.element.get("class") in ("footer-company", "footer-bank")]
        company_text = [b for b in company.descendants() if getattr(b, "text", "").strip()]
        text = [b for b in bank.descendants() if getattr(b, "text", "").strip()]
        labels = [b for b in text if b.element_tag == "th"]
        values = [b for b in text if b.element_tag == "td"]
        holder = "Kontoinhaber" if language == "de" else "Account holder"
        assert [b.text for b in labels] == [holder, "IBAN", "Bank", "BIC"]
        assert all(b.style["font_size"] == pytest.approx(7 * 96 / 72) for b in text)
        assert all(b.position_x + b.width == pytest.approx(labels[0].position_x + labels[0].width, abs=.1)
                   for b in labels)
        assert max(b.position_x + b.width for b in company_text) < min(b.position_x for b in labels)
        assert all(b.position_x == pytest.approx(axis, abs=.1) for b in values)
        if header == "center":
            assert len(values) > len(labels)
        else:
            left = sorted({round(b.position_y + b.baseline, 3) for b in company_text})
            for column in (labels, values):
                assert [b.position_y + b.baseline for b in column] == pytest.approx(left, abs=.1)


@pytest.mark.parametrize("header,count", [("center", 24), ("line", 24), ("right", 27)])
def test_long_company_details_use_full_footer_width_when_labels_reduce_space(header, count):
    seller, buyer, inv, items = labelled_invoice(scenario="long")
    inv["design"].update(header=header)
    names = [f"Alex Beispiel-{i:03}" for i in range(count)]
    seller.update(name="Musteratelier GmbH", legal_form="GmbH", registered_office="Düren",
                  register_court="Amtsgericht Düren", register_number="HRB 442213",
                  managing_directors="\n".join(names), web="www.example.org", bic="BYLADEM1001")
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    assert html.fromstring(markup).xpath('//footer/div[@class="seller-legal"]')
    document = _render_pdf_document(markup)
    assert not (errors := inspect_document(document, len(items))), errors
    for page in document.pages:
        footer = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
        text = "".join(getattr(b, "text", "") for b in footer.descendants()).replace(" ", "")
        assert "HRB442213" in text and all(name.replace(" ", "") in text for name in names)
    # Without a bank account the company keeps the entire table for its fields.
    without_bank = render_invoice_preview(seller | {"iban": ""}, buyer, inv, items)[0]
    assert not html.fromstring(without_bank).xpath('//footer/div[@class="seller-legal"]')
