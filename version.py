"""Einzige Quelle der App-Version. Wird von app.py (Anzeige/Update-Check) und
von eRechnung.spec (CFBundleShortVersionString) gelesen -> kein Drift."""

# Modified by cubistico. Keep the macOS bundle version numeric.
__version__ = "1.8.0"
DISPLAY_VERSION = f"{__version__}-sss"
