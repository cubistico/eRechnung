from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview
from zugferd import _render_pdf_document


def test_tighter_running_footer():
    def height(spacing):
        args = spacing_invoice({"footer_position": "page", "footer_spacing": spacing})
        page = _render_pdf_document(render_invoice_preview(*args)[0]).pages[0]
        return next(b.height for b in page._page_box.descendants()
                    if b.element is not None and b.element.get("id") == "invoice-page-footer")

    assert height("tight") < height("compact") < height("auto")
