"""The original page footer and compact closing are part of saved 1.5.1 layouts."""
import pytest
from test_designer_layout_matrix import curated_invoice, inspect_document

import invoice_design as design
from invoice_core import render_invoice_preview
from zugferd import _render_pdf_document


def render(settings, *, scenario="short", **changes):
    seller, buyer, inv, items = curated_invoice("standard", scenario, "de")
    seller.update(logo="", bic="BYLADEM1001", web="www.example.org", account_name="Beispiel Konto")
    inv["design"] = settings
    html, _ = render_invoice_preview(seller | changes, buyer, inv, items)
    document = _render_pdf_document(html)
    assert not (errors := inspect_document(document, len(items))), errors
    return document.pages


def footer_text(page):
    footer = next(b for b in page._page_box.children if getattr(b, "at_keyword", "") == "@bottom-center")
    return {b.text.strip(): b for b in footer.descendants() if getattr(b, "text", "").strip()}


# Rows on each page measured with the same sample on 1.5.1.
@pytest.mark.parametrize("preset,counts", [
    ("clear-v1", [11, 19, 2]), ("compact-v1", [19, 13]), ("editorial-v1", [9, 19, 4]),
])
def test_original_presets_keep_page_breaks_and_labelled_footers(preset, counts):
    pages = render(design.LEGACY_BUNDLED[preset], scenario="long")
    assert [sum(getattr(b, "text", "").startswith("POSITION-") for b in p._page_box.descendants())
            for p in pages] == counts
    for i, page in enumerate(pages, 1):
        labels = footer_text(page)
        assert {"Zahlbar an", "Bank", "IBAN", "BIC", "Telefon", "E-Mail", "Web",
                f"Seite {i} von {len(pages)}"} <= labels.keys()
        if preset == "editorial-v1":
            assert labels["Zahlbar an"].position_y == pytest.approx(labels["BIC"].position_y)
            assert labels["BIC"].position_y < labels["Telefon"].position_y
        else:
            assert labels["Design Test GmbH"].position_x < labels["IBAN"].position_x < labels["Telefon"].position_x
            leading = 1.15 if preset == "compact-v1" else 1.35
            assert labels["BIC"].position_y - labels["IBAN"].position_y == pytest.approx(7 * 96 / 72 * leading)


@pytest.mark.parametrize("style", ["columns", "two_columns", "compact"])
def test_unversioned_template_adds_company_data_below_original_columns(style):
    settings = {"footer_position": "page", "page_footer_style": style, "details_line": "none"}
    original, = render(settings)
    changed, = render(settings, register_number="HRB 123456", register_court="Amtsgericht Düren",
                      managing_directors="Lea Beispiel\nLars Muster")
    before, after = footer_text(original), footer_text(changed)
    assert "Zahlbar an" in before and "Telefon" in before
    assert all(after[label].position_x == pytest.approx(box.position_x) for label, box in before.items())
    extra = [b for label, b in after.items() if label not in before]
    details = " ".join(b.text for b in extra)
    assert "HRB 123456" in details and "Lea Beispiel, Lars Muster" in details
    assert min(b.position_y for b in extra) > max(after[key].position_y for key in before)
    if style == "two_columns":
        assert before["Telefon"].position_x == pytest.approx(before["Design Test GmbH"].position_x)
        assert before["Telefon"].position_x < before["IBAN"].position_x


def test_legacy_three_columns_do_not_force_the_sender_onto_the_new_bank_grid():
    settings = {"footer_position": "page", "page_footer_style": "columns"}

    def sender_x(**seller):
        page, = render(settings, **seller)
        return next(b.position_x for b in page._page_box.descendants() if getattr(b, "text", "") == "Design Test GmbH")

    assert sender_x() == pytest.approx(sender_x(iban=""))


def test_unversioned_compact_closing_keeps_inline_labels_and_signoff():
    page, = render({"footer": "compact", "footer_position": "flow"}, register_number="HRB 123456")
    text = {b.text.strip(): b for b in page._page_box.descendants() if getattr(b, "text", "").strip()}
    labels = [text[key] for key in ("Zahlbar an", "Bank", "IBAN", "BIC")]
    assert all(b.position_y == pytest.approx(labels[0].position_y) for b in labels)
    assert all(b.style["font_size"] == pytest.approx(8 * 96 / 72) for b in labels)
    assert labels[-1].position_y < text["Mit freundlichen Grüßen"].position_y
    assert text["Design Test GmbH"].position_y < next(b.position_y for key, b in text.items() if "HRB 123456" in key)
