import io

import pytest
from pypdf import PdfReader
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview
from zugferd import build_xml, render_html_pdf


@pytest.mark.parametrize("labels", ["off", "on"])
def test_hide_printed_due_only_with_terms(labels):
    seller, buyer, inv, items = spacing_invoice({"details": "row", "date_labels": labels, "details_align": "left"})
    html, _ = render_invoice_preview(seller, buyer, inv, items)
    assert "18.12.2026" in html
    inv["design"]["hide_due_with_terms"] = "on"
    markup, _ = render_invoice_preview(seller, buyer, inv, items)
    text = PdfReader(io.BytesIO(render_html_pdf(markup))).pages[0].extract_text()
    assert "18.12.2026" not in text and "14 Tagen" in text
    data = {"seller": seller, "buyer": buyer, "invoice": inv, "items": items}
    xml = build_xml(data)
    assert b"20261218" in xml and b"14 Tagen" in xml
    assert build_xml(data | {"invoice": inv | {"design": {}}}) == xml
    inv["payment_terms"] = None
    assert "18.12.2026" in render_invoice_preview(seller, buyer, inv, items)[0]
