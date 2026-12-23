import pytest
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview


@pytest.mark.parametrize("header", ["right", "split", "line", "center"])
def test_sender_name_only_hidden_with_logo(header):
    seller, buyer, inv, items = spacing_invoice({"header": header, "hide_sender_name": "on"})
    html, _ = render_invoice_preview(seller, buyer, inv, items)
    head, tail = html.split("</section>", 1)
    assert seller["name"] not in head and seller["name"] in tail
    assert seller["address_line"] in head
    seller.pop("logo")
    html, _ = render_invoice_preview(seller, buyer, inv, items)
    assert seller["name"] in html.split("</section>", 1)[0]
