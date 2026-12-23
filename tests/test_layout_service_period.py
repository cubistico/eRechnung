import pytest
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview


@pytest.mark.parametrize("labels", ["off", "on"])
@pytest.mark.parametrize("placement", ["details", "before_note", "after_note"])
def test_period_appears_once(labels, placement):
    args = spacing_invoice({"details": "row", "details_align": "left", "date_labels": labels,
                            "service_position": placement})
    args[2].update(service_start="2026-10-01", service_end="2026-10-31", note="Project ID")
    html = render_invoice_preview(*args)[0]
    assert html.count("01.10.2026") == 1
    date = html.index("01.10.2026")
    assert (date < html.index('class="intro"')) == (placement == "details")
    assert (date > html.index("Project ID")) == (placement == "after_note")
    assert date < html.index('<table class="items"')
