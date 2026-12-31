"""Onglet Classement de Premier League."""
from gi.repository import Gtk

from ..common import lbl
from ..drawing import crest, FormDots


class TableView:
    def table_view(self, table):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        g = Gtk.Grid(column_spacing=7, row_spacing=3)
        heads = ["#", "", "CLUB", "J", "G", "N", "P", "DB", "PTS", "FORME"]
        for c, h in enumerate(heads):
            g.attach(lbl(h, "th", xalign=0.0 if c in (0, 2, 9) else 0.5), c, 0, 1, 1)
        n = len(table)
        for r, t in enumerate(table, 1):
            zone = "zone-ucl" if t["rank"] <= 4 else "zone-rel" if t["rank"] > n - 3 else None
            g.attach(lbl(str(t["rank"]), "td-rank", zone), 0, r, 1, 1)
            g.attach(crest(t["team"]["code"], 16), 1, r, 1, 1)
            name = lbl(t["team"]["short"], "td-team")
            name.set_hexpand(True)
            name.set_tooltip_text(t["team"]["name"])
            g.attach(name, 2, r, 1, 1)
            for c, key in enumerate(("p", "w", "d", "l"), 3):
                g.attach(lbl(str(t[key]), "td", xalign=0.5), c, r, 1, 1)
            g.attach(lbl("%+d" % t["gd"] if t["gd"] else "0", "td", xalign=0.5), 7, r, 1, 1)
            g.attach(lbl(str(t["pts"]), "td-pts", xalign=0.5), 8, r, 1, 1)
            g.attach(FormDots(t["form"]), 9, r, 1, 1)
        box.pack_start(g, False, False, 0)
        legend = Gtk.Box(spacing=10)
        legend.pack_start(lbl("● TOP 4 · LIGUE DES CHAMPIONS", "legend", "zone-ucl"),
                          False, False, 0)
        legend.pack_start(lbl("● RELÉGATION", "legend", "zone-rel"), False, False, 0)
        box.pack_start(legend, False, False, 6)
        box.pack_start(lbl("Calculé à partir des résultats officiels de la saison",
                           "legend"), False, False, 0)
        return box
