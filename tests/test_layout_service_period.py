import json

import pytest
from test_designer_layout_matrix import spacing_invoice
from test_invoice_design import FORM
from test_invoice_design import client as client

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


@pytest.mark.parametrize("sample", ["short", "long", "current"])
@pytest.mark.parametrize("extra", ["0", "1"])
def test_designer_uses_invoice_period_before_sample_dates(client, sample, extra):
    fields = FORM | {"service_start": "2026-09-10", "service_end": "2026-09-13",
                     "design_scope": client.get("/designs").json["scope"],
                     "design_sample": sample, "design_sample_extra": extra,
                     "design": json.dumps({"service_position": "after_note"})}
    html = client.post("/designs/preview", data=fields).text
    assert html.count("10.09.2026") == html.count("13.09.2026") == 1
    assert html.index('class="intro"') < html.index("10.09.2026") < html.index('<table class="items"')


def test_implicit_service_date_moves_too():
    html = render_invoice_preview(*spacing_invoice({"service_position": "after_note"}))[0]
    assert html.index('class="intro"') < html.index("wie Rechnungsdatum") < html.index('<table class="items"')
