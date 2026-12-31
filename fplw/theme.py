"""Feuille de style du widget (fplw/style.css), à la taille et au contraste choisis."""
import os
import re

from gi.repository import Gtk

CSS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "style.css")
# Mode « contraste renforcé » : textes secondaires presque aussi clairs que le texte
HIGH_CONTRAST = {"text_2": "#C9CCEA", "text_3": "#C3C6E6", "text_4": "#BDC0E3"}


def build_css(text_scale=100, high_contrast=False):
    with open(CSS_FILE, encoding="utf-8") as f:
        css = f.read()
    if high_contrast:
        for name, color in HIGH_CONTRAST.items():
            css = re.sub(r"@define-color %s [^;]+;" % name,
                         "@define-color %s %s;" % (name, color), css)
    if text_scale != 100:
        css = re.sub(r"font-size: ([\d.]+)px", lambda m: "font-size: %gpx" % round(
            float(m.group(1)) * text_scale / 100, 1), css)
    return css


def load_css(screen, text_scale=100, high_contrast=False, previous=None):
    """Installe la feuille de style (en remplaçant la précédente) et la renvoie."""
    if previous is not None:
        Gtk.StyleContext.remove_provider_for_screen(screen, previous)
    provider = Gtk.CssProvider()
    provider.load_from_data(build_css(text_scale, high_contrast).encode("utf-8"))
    Gtk.StyleContext.add_provider_for_screen(
        screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    return provider
