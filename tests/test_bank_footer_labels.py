"""Bank labels in the left-aligned two-column page footer."""
import pytest
from lxml import html
from test_designer_layout_matrix import curated_invoice, inspect_document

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
