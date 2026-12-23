from io import BytesIO

import pytest
from pypdf import PdfReader
from test_designer_layout_matrix import spacing_invoice

from invoice_core import account_key, render_invoice_preview, select_account
from zugferd import build_xml, render_html_pdf

SECOND = {"kind": "intl", "bank_name": "Example Bank", "account_number": "123409876",
          "routing": "012340001", "swift": "TESTUS12"}


@pytest.mark.parametrize("style", ["columns", "two_columns", "four_columns", "compact", "off"])
@pytest.mark.parametrize("language,heading", [("de", "Bankverbindungen"), ("en", "Bank accounts")])
def test_both_accounts_in_pdf_selected_only_in_xml(style, language, heading):
    seller, buyer, inv, items = spacing_invoice({"show_all_accounts": "on", "page_footer_style": "columns" if style == "off" else style,
                                                "footer_position": "flow" if style == "off" else "page"})
    seller["accounts"] = [SECOND]
    bank = select_account(seller, "1")
    inv.update(language=language, bank_account=account_key(bank))
    html = render_invoice_preview(seller, buyer, inv, items)[0]
    pdf = PdfReader(BytesIO(render_html_pdf(html)))
    text = "".join(pdf.pages[0].extract_text().split())
    assert text.count(heading.replace(" ", "")) == 1
    assert text.index(SECOND["account_number"]) < text.index(seller["iban"].replace(" ", ""))
    assert SECOND["routing"] in text and SECOND["swift"] in text
    data = {"seller": seller, "buyer": buyer, "invoice": inv, "items": items, "bank": bank}
    xml = build_xml(data)
    assert SECOND["account_number"].encode() in xml and seller["iban"].replace(" ", "").encode() not in xml
    inv["design"]["show_all_accounts"] = "off"
    assert xml == build_xml(data)
    assert seller["iban"] not in render_invoice_preview(seller, buyer, inv, items)[0]


def test_empty_or_duplicate_accounts_do_not_trigger_plural():
    seller, buyer, inv, items = spacing_invoice({"show_all_accounts": "on", "footer_position": "page"})
    seller["accounts"] = [{}, select_account(seller, "0")]
    html = render_invoice_preview(seller, buyer, inv, items)[0]
    assert "Bankverbindungen" not in html and html.count(seller["iban"]) == 1


@pytest.mark.parametrize("style", ["columns", "four_columns"])
def test_bank_accounts_occupy_the_last_two_columns(style):
    from lxml import html

    from zugferd import _render_pdf_document

    seller, buyer, inv, items = spacing_invoice({"show_all_accounts": "on", "page_footer_style": style,
                                                "footer_position": "page"})
    seller["accounts"] = [SECOND]
    markup = render_invoice_preview(seller, buyer, inv, items)[0]
    cells = html.fromstring(markup).xpath('//table[@class="footer-columns"]/tr/td')
    assert len(cells) == 4
    assert seller["iban"] in cells[2].text_content()
    assert SECOND["routing"] in cells[3].text_content()
    for page in _render_pdf_document(markup).pages:
        accounts = [b for b in page._page_box.descendants() if b.element_tag == "td"
                    and b.element.get("class") == "footer-bank account-column" and type(b).__name__ == "TableCellBox"]
        assert len(accounts) == 2
        a, b = accounts
        assert a.position_y == pytest.approx(b.position_y)
        assert a.position_x + a.width <= b.position_x + .1
