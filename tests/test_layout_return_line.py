import pytest
from test_designer_layout_matrix import spacing_invoice

from invoice_core import render_invoice_preview
from invoice_design import DesignError, validate_settings


def test_return_line_is_optional_and_escaped():
    args = spacing_invoice({"return_line": "A <B> & Co · Musterweg 1 · 10115 Berlin"})
    html, _ = render_invoice_preview(*args)
    assert html.index("A &lt;B&gt; &amp; Co") < html.index(args[1]["name"])
    assert 'class="return-line"' not in render_invoice_preview(*spacing_invoice({}))[0]
    for invalid in ("x" * 121, "a\nb", 123):
        with pytest.raises(DesignError):
            validate_settings({"return_line": invalid})
