"""Native macOS startup view and application menu."""
import sys
from pathlib import Path


def show_startup(window) -> None:
    import AppKit as kit
    from Foundation import NSLocale

    # pywebview replaces this content view with WKWebView on the first completed
    # navigation. Nothing is placed over the form or retained on later page loads.
    content = window.contentView()
    window.setBackgroundColor_(kit.NSColor.windowBackgroundColor())
    if getattr(sys, "frozen", False):
        image = kit.NSApplication.sharedApplication().applicationIconImage()
    else:
        path = Path(__file__).with_name("assets") / "icon.icns"
        image = kit.NSImage.alloc().initWithContentsOfFile_(str(path))
    languages = NSLocale.preferredLanguages()
    english = languages and languages[0].startswith("en")
    text = "Loading eRechnung …" if english else "eRechnung wird geladen …"
    label = kit.NSTextField.labelWithString_(text)
    label.setFont_(kit.NSFont.systemFontOfSize_(14))
    label.setTextColor_(kit.NSColor.secondaryLabelColor())
    label.sizeToFit()

    # Resize the margins of the group, not the gap between image and text.
    size = content.bounds().size
    side, gap = 96, 10
    width = max(side, label.frame().size.width)
    height = side + gap + label.frame().size.height
    group = kit.NSView.alloc().initWithFrame_(kit.NSMakeRect(
        round((size.width - width) / 2), round((size.height - height) / 2), width, height))
    group.setAutoresizingMask_(kit.NSViewMinXMargin | kit.NSViewMaxXMargin
                               | kit.NSViewMinYMargin | kit.NSViewMaxYMargin)
    icon = kit.NSImageView.alloc().initWithFrame_(kit.NSMakeRect(
        round((width - side) / 2), height - side, side, side))
    icon.setImageScaling_(kit.NSImageScaleProportionallyUpOrDown)
    icon.setImage_(image)
    icon.setAccessibilityElement_(False)
    group.addSubview_(icon)
    group.addSubview_(label)
    content.addSubview_(group)


def settings_menu(window):
    """Put Settings between About and Services in pywebview's application menu."""
    import AppKit as kit
    from PyObjCTools import AppHelper
    from webview.menu import Menu, MenuAction

    titles = {"de": "Einstellungen …", "en": "Settings…"}

    def open_settings():
        window.run_js("window.openAppSettings?.()")

    def configure_menu(language, available):
        # MenuAction has no shortcut API. Only touch Cocoa on the main thread.
        app_menu = kit.NSApplication.sharedApplication().mainMenu().itemAtIndex_(0).submenu()
        for item in app_menu.itemArray():
            if item.title() in titles.values():
                item.setTitle_(titles.get(language, titles["de"]))
                item.setKeyEquivalent_(",")
                item.setKeyEquivalentModifierMask_(kit.NSEventModifierFlagCommand)
                item.setHidden_(not available)
                break

    def page_loaded():
        language, available = window.evaluate_js(
            "[document.documentElement.lang, typeof window.openAppSettings === 'function']")
        AppHelper.callAfter(configure_menu, language, available)

    window.events.loaded += page_loaded
    return [Menu("__app__", [MenuAction(titles["de"], open_settings)])]
