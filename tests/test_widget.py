"""Test de fumée de l'interface GTK : chaque onglet se construit sans erreur sur
des données réelles enregistrées. Ignoré sans affichage (en CI : xvfb-run)."""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, HERE)

try:
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk
    DISPLAY = Gtk.init_check(sys.argv)[0]
except (ImportError, ValueError):
    DISPLAY = False

import fpl_core as core  # noqa: E402
from fake_api import OfflineAPI  # noqa: E402

TABS = ["team", "matches", "table", "diffs", "perf", "managers"]


def labels(widget):
    """Tous les textes affichés sous un widget."""
    out = []
    if isinstance(widget, Gtk.Label):
        out.append(widget.get_text())
    if isinstance(widget, Gtk.Container):
        for c in widget.get_children():
            out += labels(c)
    return out


@unittest.skipUnless(DISPLAY, "pas d'affichage X11/Wayland")
class TestWidget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = OfflineAPI().__enter__()
        d = cls.api.dir
        core.update()
        core.save_entry(core.fetch_entry_view(core.Data(), 1))
        import fplw.common as common
        import fplw.window as window
        cls.patches = [
            mock.patch.multiple(common, STATE_FILE=core.STATE_FILE,
                                UI_FILE=os.path.join(d, "ui.json"), DATA_DIR=d),
            mock.patch.multiple(window, STATE_FILE=core.STATE_FILE, DATA_DIR=d,
                                POS_FILE=os.path.join(d, "pos.json")),
        ]
        for p in cls.patches:
            p.start()
        cls.app = Gtk.Application(application_id="net.fplwidget.Test")
        cls.app.register(None)
        cls.win = window.FplWidget(cls.app)
        cls.win.ui.update({"managers": [{"id": 1, "name": "Équipe Test"}], "manager_id": 1})

    @classmethod
    def tearDownClass(cls):
        cls.win.destroy()
        for p in cls.patches:
            p.stop()
        cls.api.__exit__(None, None, None)

    def render(self):
        self.win.render()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        return labels(self.win.card)

    def test_every_tab_renders(self):
        for tab in TABS:
            with self.subTest(tab=tab):
                self.win.ui["tab"] = tab
                texts = self.render()
                self.assertIn("MANAGERS", texts)            # barre d'onglets
                self.assertGreater(len(texts), 15)

    def test_team_list_view(self):
        self.win.ui.update({"tab": "team", "view": "list"})
        self.assertIn("BANC", self.render())

    def test_managers_shows_saved_team(self):
        self.win.ui["tab"] = "managers"
        texts = self.render()
        self.assertIn("ÉQUIPE TEST", texts)
        self.assertTrue(any(t.startswith("PTS GW") for t in texts))

    def test_bad_id_shows_error(self):
        self.win.ui["tab"] = "managers"
        self.render()
        self.win.id_entry.set_text("pas un id")
        self.win.on_entry_submit()
        self.assertTrue(any("ID numérique" in t for t in labels(self.win.card)))
        self.win.entry_error = None

    def key(self, name, mods=0):
        from types import SimpleNamespace
        from gi.repository import Gdk
        return self.win.on_key(None, SimpleNamespace(keyval=Gdk.keyval_from_name(name),
                                                     state=mods))

    def test_keyboard_shortcuts(self):
        from gi.repository import Gdk
        alt = Gdk.ModifierType.MOD1_MASK
        self.assertTrue(self.key("3", alt))
        self.assertEqual(self.win.ui["tab"], "table")
        self.assertTrue(self.key("6", alt))
        self.assertEqual(self.win.ui["tab"], "managers")
        self.win.settings_open = True
        self.assertTrue(self.key("Escape"))
        self.assertFalse(self.win.settings_open)
        self.assertFalse(self.key("3"))              # sans Alt : un chiffre se tape

    def test_text_scale_widens_the_widget(self):
        cfg = dict(core.DEFAULT_CONFIG, text_scale=130, high_contrast=True)
        self.win.apply_theme(cfg)
        self.assertEqual(self.win.width, 494)
        self.win.apply_theme(dict(core.DEFAULT_CONFIG))
        self.assertEqual(self.win.width, 380)

    def test_player_card_and_settings(self):
        state = core.load_state()
        self.win.detail = state["view"]["xi"][0]
        self.assertIn("PROCHAINES JOURNÉES · xPTS", self.render())
        self.win.detail = None
        self.win.settings_open = True
        self.assertIn("RÉGLAGES", self.render())
        self.win.settings_open = False


if __name__ == "__main__":
    unittest.main()
