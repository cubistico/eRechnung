"""Startup checks independent of native GUI availability and machine speed."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_desktop_form_does_not_load_export_or_image_libraries():
    # Other tests import PDF/XML tools during collection. Test a new process just
    # like the desktop launcher, with no issuer data or logo.
    result = subprocess.run([sys.executable, "-c", """
import sys
import desktop

desktop.app.config["DESKTOP"] = True
desktop._warm_form_templates()
response = desktop.app.test_client().get("/")
assert response.status_code == 200 and b'id="invoice-form"' in response.data
loaded = {"drafthorse.models.document", "lxml.etree", "PIL.Image"}.intersection(sys.modules)
assert not loaded, loaded
"""], cwd=Path(__file__).resolve().parents[1], env={**os.environ, "ERECHNUNG_TEST_MODE": "1"},
        capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires macOS")
def test_macos_startup_uses_initial_view_and_stays_centered():
    kit = pytest.importorskip("AppKit")
    from desktop import _show_startup

    kit.NSApplication.sharedApplication()
    view = kit.NSView.alloc().initWithFrame_(((0, 0), (1280, 872)))
    host = SimpleNamespace(contentView=lambda: view, setBackgroundColor_=lambda color: None)
    _show_startup(SimpleNamespace(native=host))
    group, = view.subviews()
    icon, label = group.subviews()
    assert icon.image() is not None
    assert "eRechnung" in label.stringValue()
    assert not label.isEditable()
    for width, height in ((1280, 872), (960, 612)):
        view.setFrameSize_((width, height))
        assert kit.NSMidY(group.frame()) == pytest.approx(height / 2, abs=1)
        for item in (icon, label):
            x = kit.NSMinX(group.frame()) + kit.NSMidX(item.frame())
            assert x == pytest.approx(width / 2, abs=1)
        assert kit.NSMinY(icon.frame()) - kit.NSMaxY(label.frame()) == 10
