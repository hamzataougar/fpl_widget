"""Feuille de style du widget (fplw/style.css)."""
import os

from gi.repository import Gtk

CSS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "style.css")


def load_css(screen):
    provider = Gtk.CssProvider()
    with open(CSS_FILE, encoding="utf-8") as f:
        provider.load_from_data(f.read().encode("utf-8"))
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return provider
