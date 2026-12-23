"""Check the real WinForms controls without opening a window or loading a page."""
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from windows_startup import show_startup


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows Forms")
@pytest.mark.parametrize("initialized", [True, False])
def test_startup_removed_on_navigation_or_initialization_error(initialized):
    clr = pytest.importorskip("clr")
    clr.AddReference("System.Drawing")
    clr.AddReference("System.Windows.Forms")
    from System.Drawing import SystemIcons
    from System.Windows.Forms import Panel

    host = Panel()
    ready, completed = MagicMock(), MagicMock()
    view = SimpleNamespace(CoreWebView2InitializationCompleted=ready, NavigationCompleted=completed)
    try:
        show_startup(SimpleNamespace(Controls=host.Controls, Icon=SystemIcons.Application,
                                     is_dark_theme=lambda: True, webview=view))
        overlay = host.Controls[0]
        assert overlay.Controls[0].Image is not None
        assert "eRechnung" in overlay.Controls[1].Text
        ready.__iadd__.call_args.args[0](view, SimpleNamespace(IsSuccess=initialized))
        if initialized:
            assert not overlay.IsDisposed
            completed.__iadd__.call_args.args[0](view, None)
        assert overlay.IsDisposed
        assert host.Controls.Count == 0
    finally:
        host.Dispose()
