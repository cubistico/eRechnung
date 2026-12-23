from io import BytesIO

import pytest
from pypdf import PdfReader
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview
from invoice_design import DesignError, validate_settings
from zugferd import _render_pdf_document


def test_local_font_families_and_pdf_fallback():
    args = spacing_invoice({"body_font": "Example Sans", "header_font": "Example Head",
                            "footer_font": "Example Foot", "footer_position": "page"})
    html = render_invoice_preview(*args)[0]
    for part in ("Sans", "Head", "Foot"):
        assert f'font-family: "Example {part}", "IBM Plex Sans"' in html
    doc = _render_pdf_document(html)
    assert len(doc.pages) == 1
    page = PdfReader(BytesIO(doc.write_pdf())).pages[0]
    fonts = page["/Resources"]["/Font"].values()
    assert any("IBM-Plex-Sans" in font.get_object()["/BaseFont"] for font in fonts)


@pytest.mark.parametrize("name", ["url(https://example.com)", "x; color:red", "a,b", 'a"b', "a\nb", "a"*81, 5])
def test_local_font_rejects_non_names(name):
    with pytest.raises(DesignError):
        validate_settings({"body_font": name})


def test_recipient_inherits_body_font():
    args = spacing_invoice({"body_font": "Example Sans", "header_font": "Example Head"})
    doc = _render_pdf_document(render_invoice_preview(*args)[0])
    fonts = {box.text: box.style["font_family"][0] for box in doc.pages[0]._page_box.descendants()
             if hasattr(box, "text")}
    assert fonts[args[1]["name"]] == "Example Sans"
    assert fonts[args[0]["address_line"]] == "Example Head"


@pytest.mark.parametrize("invalid", ["5.5", "16.5", "8.25", "9pt", "12; color:red", None, 10])
def test_point_sizes_are_bounded(invalid):
    with pytest.raises(DesignError):
        validate_settings({"body_pt": invalid})


def test_each_region_uses_its_own_point_size():
    args = spacing_invoice({"body_pt": "11.5", "header_pt": "9", "footer_pt": "7.5", "footer_position": "page"})
    doc = _render_pdf_document(render_invoice_preview(*args)[0])
    sizes = {}
    for box in doc.pages[0]._page_box.descendants():
        if hasattr(box, "text"):
            sizes.setdefault(box.text, set()).add(box.style["font_size"] * 72 / 96)
    assert sizes[args[1]["name"]] == {11.5}
    assert sizes[args[0]["address_line"]] == {9, 7.5}
    assert sizes[args[3][0]["description"]] == {11.5}
