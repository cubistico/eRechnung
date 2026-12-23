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


def test_signoff_name_is_independent_of_header_and_logo():
    from lxml import html

    args = spacing_invoice({"hide_signoff_name": "on", "signoff": "Vielen Dank!"})
    args[0].pop("logo", None)
    root = html.fromstring(render_invoice_preview(*args)[0])
    assert root.xpath('//div[@class="signoff"]')[0].text_content().strip() == "Vielen Dank!"
    assert args[0]["name"] in root.xpath('//div[@class="sender"]')[0].text_content()
