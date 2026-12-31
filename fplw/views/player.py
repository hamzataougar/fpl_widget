"""Fiche détaillée d'un joueur et blocs partagés (tuile, note)."""
from gi.repository import Gtk

from ..common import lbl, fx_chip, price_text
from ..drawing import Avatar, HBar, HistoryChart


class PlayerView:

    # -------------------------------------------------- fiche joueur

    def opener(self, p):
        def open_card():
            self.detail = p
            self.settings_open = False
            self.render()
        return open_card

    def back_button(self):
        b = Gtk.Button(label="←  RETOUR")
        b.get_style_context().add_class("btn-ghost")
        b.connect("clicked", self.on_back)
        return b

    def on_back(self, *_):
        self.detail = None
        self.settings_open = False
        self.render()

    def tile(self, value, label, cls=None):
        t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        t.get_style_context().add_class("tile")
        t.pack_start(lbl(value, "tile-v", cls, xalign=0.5), False, False, 0)
        t.pack_start(lbl(label, "tile-l", xalign=0.5), False, False, 0)
        return t

    def note(self, text, kind=None):
        box = Gtk.Box()
        box.get_style_context().add_class("note")
        if kind:
            box.get_style_context().add_class(kind)
        n = lbl(text)
        n.set_line_wrap(True)
        n.set_max_width_chars(48)
        box.pack_start(n, True, True, 0)
        return box

    def player_card(self, p, v):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        nav = Gtk.Box()
        nav.pack_start(self.back_button(), False, False, 0)
        if p.get("role"):
            badge = lbl("CAPITAINE" if p["role"] == "C" else "VICE-CAPITAINE", "badge")
            badge.set_valign(Gtk.Align.CENTER)
            nav.pack_end(badge, False, False, 0)
        box.pack_start(nav, False, False, 0)

        head = Gtk.Box(spacing=12)
        head.pack_start(Avatar(p["code"], p["status"], 72), False, False, 0)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_valign(Gtk.Align.CENTER)
        info.pack_start(lbl(p["name"].upper(), "p-name", chars=16), False, False, 0)
        info.pack_start(lbl(p.get("full_name", ""), "p-sub", chars=30), False, False, 0)
        info.pack_start(lbl("%s · %s · %.1f M" % (
            p.get("team_name", p["team"]), p["pos"], p["price"]), "p-sub"), False, False, 0)
        head.pack_start(info, True, True, 0)
        box.pack_start(head, False, False, 0)

        tiles = Gtk.Box(spacing=6, homogeneous=True)
        tiles.pack_start(self.tile("%.1f" % p["xp"], "xPTS GW%d" % v["gw"], "xp-hi"),
                         True, True, 0)
        tiles.pack_start(self.tile(str(p.get("total_points", "–")), "PTS SAISON"), True, True, 0)
        tiles.pack_start(self.tile("%.1f" % p.get("form", 0), "FORME"), True, True, 0)
        tiles.pack_start(self.tile("%.1f%%" % p.get("ownership", 0), "SÉLECTION"), True, True, 0)
        box.pack_start(tiles, False, False, 0)

        if p.get("news"):
            box.pack_start(self.note("⚠ " + p["news"], "bad" if p["status"] != "d" else None),
                           False, False, 0)
        if p.get("price_alert"):
            a = p["price_alert"]
            box.pack_start(self.note(("▼ " if a["dir"] == "down" else "▲ ") + price_text(a)
                                     + (" : pense à vendre avant." if a["dir"] == "down" else "."),
                                     "bad" if a["dir"] == "down" else "good"), False, False, 0)
        if p.get("recent_starts"):
            s_, g_ = p["recent_starts"].split("/")
            box.pack_start(lbl("Titulaire lors de %s des %s derniers matchs de son équipe"
                               % (s_, g_), "p-sub"), False, False, 0)

        # Prochaines journées
        box.pack_start(lbl("PROCHAINES JOURNÉES · xPTS", "section"), False, False, 6)
        xs = p.get("xp_all") or [p["xp"]]
        vmax = max([8.0] + xs)
        for i, gw in enumerate(p.get("gws", [])[:len(xs)]):
            row = Gtk.Box(spacing=8)
            row.pack_start(lbl("GW%d" % gw, "plan-gw"), False, False, 0)
            chips = Gtk.Box(spacing=3)
            chips.set_size_request(70, -1)
            fx = p.get("fixtures_all", [])
            chips.pack_start(fx_chip(fx[i] if i < len(fx) else []), False, False, 0)
            row.pack_start(chips, False, False, 0)
            row.pack_start(HBar(xs[i], vmax), True, True, 0)
            row.pack_start(lbl("%.1f" % xs[i], "bar-v", xalign=1.0), False, False, 0)
            box.pack_start(row, False, False, 0)

        # Détail des xPts
        if p.get("breakdown"):
            box.pack_start(lbl("DÉTAIL DES xPTS · GW%d (BARÈME FPL)" % v["gw"], "section"),
                           False, False, 6)
            items = sorted(p["breakdown"].items(), key=lambda kv: -abs(kv[1]))
            bmax = max(abs(x) for _k, x in items)
            for k, val in items:
                row = Gtk.Box(spacing=8)
                row.pack_start(lbl(k.capitalize(), "bar-k"), False, False, 0)
                row.pack_start(HBar(val, bmax), True, True, 0)
                row.pack_start(lbl("%+.1f" % val, "bar-v",
                                   "delta-pos" if val >= 0 else "delta-neg", xalign=1.0),
                               False, False, 0)
                box.pack_start(row, False, False, 0)

        # Historique
        box.pack_start(lbl("DERNIÈRES JOURNÉES · POINTS FPL RÉELS", "section"), False, False, 6)
        if p.get("history"):
            box.pack_start(HistoryChart(p["history"]), False, False, 0)
        else:
            box.pack_start(lbl("Pas encore de données cette saison", "plan-none"),
                           False, False, 0)
        return box
