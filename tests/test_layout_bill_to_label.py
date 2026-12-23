import pytest
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview


@pytest.mark.parametrize("language", ["de", "en"])
def test_bill_to_toggle_preserves_recipient(language):
    seller, buyer, inv, items = spacing_invoice({})
    inv["language"] = language
    original, _ = render_invoice_preview(seller, buyer, inv, items)
    assert '<div class="addr-label">' in original
    inv["design"] = {"hide_bill_to": "on"}
    hidden, _ = render_invoice_preview(seller, buyer, inv, items)
    assert '<div class="addr-label">' not in hidden
    assert buyer["name"] in hidden and buyer["address_line"] in hidden
