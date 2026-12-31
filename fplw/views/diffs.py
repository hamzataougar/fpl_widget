"""Onglet Différentiels : joueurs peu sélectionnés à forts xPts."""
from gi.repository import Gtk

from ..common import lbl, fx_chip, player_tooltip, clickable
from ..drawing import Avatar


class DiffsView:
    def diffs_view(self, diffs):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        intro = lbl("Joueurs sélectionnés par moins de 5 % des managers mais avec de "
                    "forts xPts sur les 5 prochaines journées. S'ils marquent, tu "
                    "gagnes des places sur presque tout le monde.", "intro")
        intro.set_line_wrap(True)
        intro.set_max_width_chars(52)
        box.pack_start(intro, False, False, 0)
        pos_title = {"GK": "GARDIENS", "DEF": "DÉFENSEURS", "MID": "MILIEUX",
                     "FWD": "ATTAQUANTS"}
        current = None
        for p in diffs:
            if p["pos"] != current:
                current = p["pos"]
                box.pack_start(lbl(pos_title[current], "section"), False, False, 5)
            box.pack_start(clickable(self.diff_row(p), self.opener(p)), False, False, 0)
        return box

    def diff_row(self, p):
        row = Gtk.Box(spacing=8)
        row.pack_start(Avatar(p["code"], p["status"], 30), False, False, 0)
        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        mid.set_valign(Gtk.Align.CENTER)
        top = Gtk.Box(spacing=5)
        top.pack_start(lbl(p["name"].upper(), "name", chars=13), False, False, 0)
        if p.get("in_squad"):
            top.pack_start(lbl("DANS L'ÉQUIPE", "in-squad"), False, False, 0)
        mid.pack_start(top, False, False, 0)
        mid.pack_start(lbl("%s · %s · %.1f M" % (p["pos"], p["team"].upper(), p["price"]),
                           "meta"), False, False, 0)
        row.pack_start(mid, True, True, 0)

        own = lbl("%.1f %%" % p["ownership"], "own", xalign=0.5)
        own.set_valign(Gtk.Align.CENTER)
        own.set_tooltip_text("Sélectionné par %.1f %% des managers FPL" % p["ownership"])
        row.pack_start(own, False, False, 0)

        fx_box = Gtk.Box(spacing=3)
        fx_box.set_valign(Gtk.Align.CENTER)
        for gw in p["fixtures"]:
            fx_box.pack_start(fx_chip(gw), False, False, 0)
        row.pack_start(fx_box, False, False, 0)

        xp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        xp_box.set_valign(Gtk.Align.CENTER)
        xp_box.pack_start(lbl("%.1f" % p["xp5"], "xp", "xp-hi" if p["xp5"] >= 20 else "xp-mid",
                              xalign=1.0), False, False, 0)
        xp_box.pack_start(lbl("xPTS 5J", "xp-unit", xalign=1.0), False, False, 0)
        row.pack_start(xp_box, False, False, 0)
        row.set_tooltip_text(player_tooltip(p) + "\nTotal sur 5 journées : %.1f xPts" % p["xp5"])
        return row
