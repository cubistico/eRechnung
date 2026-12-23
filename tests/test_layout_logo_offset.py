import pytest
from test_designer_layout_matrix import MM, spacing_invoice

from invoice_core import render_invoice_preview
from invoice_design import DesignError, validate_settings
from zugferd import _render_pdf_document


def test_logo_offset_moves_only_image_and_stays_on_paper():
    def positions(offset):
        args = spacing_invoice({"logo_offset": offset})
        page = _render_pdf_document(render_invoice_preview(*args)[0]).pages[0]
        boxes = list(page._page_box.descendants())
        logo = next(box for box in boxes if box.element_tag == "img")
        sender = next(box for box in boxes if box.element is not None and box.element.get("class") == "sender")
        assert logo.position_x + logo.width <= 205 * MM + .1
        return logo.position_x / MM, sender.position_x

    x, sender = positions("0")
    assert positions("-10") == pytest.approx((x - 10, sender))
    assert positions("5") == pytest.approx((x + 5, sender))
    positions("100")
    for value in ("101", "-101", "1mm", None):
        with pytest.raises(DesignError):
            validate_settings({"logo_offset": value})


@pytest.mark.parametrize("size, offset", [("small", "-24"), ("standard", "0"), ("large", "-12")])
def test_right_sender_keeps_text_edge_when_logo_moves(size, offset):
    args = spacing_invoice({"header": "right", "sender_align": "right", "logo_size": size, "logo_offset": offset})
    page = _render_pdf_document(render_invoice_preview(*args)[0]).pages[0]
    boxes = list(page._page_box.descendants())
    for value in (args[0]["address_line"], args[0]["email"], args[0]["phone"]):
        line = next(b for b in boxes if getattr(b, "text", "") == value)
        assert (line.position_x + line.width) / MM == pytest.approx(192, abs=.6)
