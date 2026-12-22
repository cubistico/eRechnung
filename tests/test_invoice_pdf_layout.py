"""Regression checks for invoice precision, table fit and repeated PDF layout."""

from decimal import Decimal
from pathlib import Path

import pytest
import weasyprint
from test_designer_layout_matrix import spacing_invoice
from weasyprint.urls import URLFetcher

import invoice_design as design
from invoice_core import price_filter, qtyfmt_filter, render_invoice_preview
from zugferd import _render_pdf_document


@pytest.mark.parametrize("font", design.FONT_FILES)
def test_one_page_footer_loads_only_the_selected_fonts_and_combines_passes(font, monkeypatch):
    fetched, passes = [], []
    original_fetch, original_render = URLFetcher.fetch, weasyprint.HTML.render

    def track_fetch(self, url, headers=None):
        if "/static/fonts/" in url:
            fetched.append(Path(url).name)
        return original_fetch(self, url, headers)

    def track_render(self, *args, **kwargs):
        passes.append(1)
        return original_render(self, *args, **kwargs)

    monkeypatch.setattr(URLFetcher, "fetch", track_fetch)
    monkeypatch.setattr(weasyprint.HTML, "render", track_render)
    settings = design.BUNDLED["clear-v3"] | {"font": font}
    seller, buyer, invoice, items = spacing_invoice(settings)
    markup, _ = render_invoice_preview(seller, buyer, invoice, items)
    doc = _render_pdf_document(markup, pdf_a=True)
    assert len(doc.pages) == 1
    assert len(passes) <= 2
    assert set(fetched) == set(design.FONT_FILES[font])
    assert len(fetched) <= 3  # Weights 600 and 700 share a file.
    footer = next(
        b for b in doc.pages[0]._page_box.descendants()
        if b.element is not None and b.element.get("id") == "invoice-page-footer"
    )
    text = " ".join(getattr(b, "text", "") for b in footer.descendants())
    assert "Bankverbindung" in text and seller["iban"] in text
    assert "1 of 1" not in text and "1 von 1" not in text


def test_tall_footer_restores_counters_if_margin_adjustment_adds_a_page():
    # The body fits in 220 mm initially. A tall footer raises the bottom margin
    # and makes the second block flow onto page two during the combined pass.
    doc = _render_pdf_document("""
        <style>
        @page { size: A4; margin: 22mm 18mm 55mm;
            @bottom-center { content: element(invoice-footer); width: 100%;
                             vertical-align: bottom; padding-bottom: 12mm; } }
        .page-footer { position: running(invoice-footer); width: 100%; }
        .page-footer::after { content: "Page " counter(page) " of " counter(pages); }
        </style>
        <footer id="invoice-page-footer" class="page-footer"><div style="height:65mm">Bank</div></footer>
        <div style="height:110mm">First</div><div style="height:100mm">Second</div>
    """)
    assert len(doc.pages) == 2
    for i, page in enumerate(doc.pages, 1):
        text = [getattr(box, "text", "") for box in page._page_box.descendants()]
        assert f"Page {i} of 2" in text and "Bank" in text


@pytest.mark.parametrize("font", design.FONT_FILES)
@pytest.mark.parametrize("price,quantity", [
    ("123.12345678901234567", "75000"),
    ("2." + "7" * 125, "1"),
    ("1e12", "1e12"),
])
def test_long_money_values_fit_their_own_table_cells(font, price, quantity):
    seller, buyer, invoice, items = spacing_invoice(design.DEFAULT | {"font": font})
    invoice["language"] = "en"
    item = items[0] | {"unit_price": price, "quantity": quantity}
    markup, _ = render_invoice_preview(seller, buyer, invoice, [item])
    doc = _render_pdf_document(markup)
    table = next(
        b for b in doc.pages[0]._page_box.descendants()
        if b.element is not None and b.element.get("class") == "items"
    )
    row = next(
        b for b in table.descendants()
        if b.element_tag == "tr" and b.children and b.children[0].element_tag == "td"
    )
    for cell in row.children[1:]:
        lines = [b for b in cell.descendants() if getattr(b, "text", "")]
        assert lines
        for line in lines:
            assert line.position_x >= cell.content_box_x() - 0.1
            assert line.position_x + line.width <= cell.content_box_x() + cell.width + 0.1
        if quantity == "75000" and cell in row.children[2:]:
            assert len(lines) == 1
    visible = "".join(getattr(b, "text", "") for b in row.children[2].descendants())
    assert price_filter(price, "en") in visible


@pytest.mark.parametrize("language", ["en", "de"])
def test_formatting_does_not_round_unit_prices_or_quantities_to_decimal_context(language):
    value = Decimal("2.674999999999999999999999999999999900")
    expected = str(value).rstrip("0")
    if language == "de":
        expected = expected.replace(".", ",")
    assert price_filter(value, language) == qtyfmt_filter(value, language) == expected
    assert price_filter("1000.000", language) == ("1.000,00" if language == "de" else "1,000.00")
    assert qtyfmt_filter("1000.000", language) == "1000"
    assert price_filter("0e-1000000000", language) == ("0,00" if language == "de" else "0.00")
