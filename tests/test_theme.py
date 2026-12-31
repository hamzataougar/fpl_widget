"""Feuille de style : contraste des textes (WCAG AA), taille du texte, réglages."""
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from fplw import theme  # noqa: E402
import fpl_core as core  # noqa: E402

CARD_TOP = "#1B1F44"        # couleur la plus claire du fond de la carte (dégradé)


def luminance(hex_color):
    def chan(c):
        c = int(c, 16) / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (chan(hex_color[i:i + 2]) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def palette(css):
    return dict(re.findall(r"@define-color (\w+) (#[0-9A-Fa-f]{6});", css))


class TestContrast(unittest.TestCase):
    def test_text_colors_meet_wcag_aa(self):
        for mode in (False, True):
            colors = palette(theme.build_css(high_contrast=mode))
            for name in ("text_1", "text_2", "text_3", "text_4"):
                with self.subTest(name=name, high_contrast=mode):
                    self.assertGreaterEqual(contrast(colors[name], CARD_TOP), 4.5)

    def test_high_contrast_is_lighter(self):
        normal = palette(theme.build_css())
        high = palette(theme.build_css(high_contrast=True))
        for name in ("text_2", "text_3", "text_4"):
            self.assertGreater(contrast(high[name], CARD_TOP), contrast(normal[name], CARD_TOP))

    def test_no_hardcoded_dim_grey_left(self):
        """Les anciens gris trop sombres ne doivent pas revenir dans la feuille de style."""
        css = theme.build_css()
        for old in ("#5F6491", "#4F5480", "#6B7099"):
            self.assertNotIn(old, css)


class TestTextScale(unittest.TestCase):
    def sizes(self, css):
        return [float(x) for x in re.findall(r"font-size: ([\d.]+)px", css)]

    def test_scale_multiplies_every_font_size(self):
        base = self.sizes(theme.build_css(100))
        big = self.sizes(theme.build_css(130))
        self.assertEqual(len(base), len(big))
        for a, b in zip(base, big):
            self.assertAlmostEqual(b, a * 1.3, delta=0.06)

    def test_config_rejects_unknown_scale(self):
        cfg = dict(core.DEFAULT_CONFIG, text_scale=170)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "config.json")
            with open(path, "w") as f:
                json.dump(cfg, f)
            with mock.patch.object(core, "CONFIG_FILE", path):
                self.assertEqual(core.load_config()["text_scale"], 100)


if __name__ == "__main__":
    unittest.main()
