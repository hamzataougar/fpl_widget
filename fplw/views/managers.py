"""Onglet Managers : équipe d'un autre manager FPL par son ID."""
import os
import re
import subprocess
import sys
from datetime import datetime

from gi.repository import GLib, Gtk, Pango

import fpl_core
from ..common import HERE, lbl, save_ui
from ..drawing import _PIX_CACHE


class ManagersView:
    def managers_view(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        intro = lbl("Entre l'ID d'équipe d'un manager pour voir sa composition, ses "
                    "points et le transfert que le modèle lui conseillerait.", "intro")
        intro.set_line_wrap(True)
        intro.set_max_width_chars(52)
        box.pack_start(intro, False, False, 0)

        form = Gtk.Box(spacing=6)
        e = Gtk.Entry()
        e.get_style_context().add_class("id-entry")
        e.set_placeholder_text("ID d'équipe ou lien FPL")
        e.set_text(self.entry_text)
        e.connect("changed", lambda w: setattr(self, "entry_text", w.get_text()))
        e.connect("activate", self.on_entry_submit)
        form.pack_start(e, True, True, 0)
        go = Gtk.Button(label="…" if self.entry_loading else "VOIR")
        go.get_style_context().add_class("btn-primary")
        go.set_sensitive(not self.entry_loading)
        go.connect("clicked", self.on_entry_submit)
        form.pack_start(go, False, False, 0)
        box.pack_start(form, False, False, 2)
        self.id_entry = e
        hint = lbl("L'ID est dans l'adresse de l'onglet Points : "
                   "fantasy.premierleague.com/entry/1234567/event/17", "legend")
        hint.set_line_wrap(True)
        hint.set_max_width_chars(60)
        box.pack_start(hint, False, False, 0)
        if self.entry_error:
            box.pack_start(self.note("⚠ " + self.entry_error, "bad"), False, False, 2)

        saved = self.ui.get("managers", [])
        current = self.ui.get("manager_id")
        if saved:
            flow = Gtk.FlowBox()
            flow.set_selection_mode(Gtk.SelectionMode.NONE)
            flow.set_max_children_per_line(3)
            flow.set_column_spacing(4)
            flow.set_row_spacing(4)
            for m in saved:
                chip = Gtk.Box(spacing=0)
                chip.get_style_context().add_class("mgr-chip")
                if m["id"] == current:
                    chip.get_style_context().add_class("active")
                b = Gtk.Button(label=(m.get("name") or str(m["id"])).upper())
                b.get_child().set_ellipsize(Pango.EllipsizeMode.END)
                b.get_child().set_max_width_chars(14)
                b.set_tooltip_text("ID %d" % m["id"])
                b.connect("clicked", self.on_manager_pick, m["id"])
                chip.pack_start(b, True, True, 0)
                x = Gtk.Button(label="✕")
                x.get_style_context().add_class("x")
                x.set_tooltip_text("Retirer de la liste")
                x.connect("clicked", self.on_manager_remove, m["id"])
                chip.pack_start(x, False, False, 0)
                flow.add(chip)
            box.pack_start(flow, False, False, 2)

        if self.entry_loading:
            box.pack_start(lbl("CHARGEMENT DE L'ÉQUIPE %d…" % self.entry_loading, "section"),
                           False, False, 8)
        elif current:
            data = fpl_core.load_entry(current)
            if data and data.get("name"):
                box.pack_start(Gtk.Separator(), False, False, 4)
                if data.get("error"):
                    box.pack_start(self.note("⚠ Dernière mise à jour impossible : %s"
                                             % data["error"]), False, False, 0)
                box.pack_start(self.entry_card(data), False, False, 0)
        return box

    @staticmethod

    def num(n):
        return "{:,}".format(n).replace(",", " ") if isinstance(n, int) else "–"

    def entry_card(self, d):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        head = Gtk.Box(spacing=8)
        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        info.pack_start(lbl(d["name"].upper(), "mgr-name", chars=22), False, False, 0)
        who = d.get("manager", "").strip()
        if d.get("region"):
            who += " · " + d["region"]
        info.pack_start(lbl(who, "p-sub", chars=40), False, False, 0)
        head.pack_start(info, True, True, 0)
        rb = Gtk.Button(label="⟳")
        rb.get_style_context().add_class("refresh")
        rb.set_tooltip_text("Recharger cette équipe")
        rb.set_valign(Gtk.Align.START)
        rb.connect("clicked", lambda *_: self.load_manager(d["id"]))
        head.pack_end(rb, False, False, 0)
        box.pack_start(head, False, False, 0)

        tiles = Gtk.Box(spacing=6, homogeneous=True)
        tiles.pack_start(self.tile(self.num(d.get("gw_points")), "PTS GW%d" % d["gw"], "xp-hi"),
                         True, True, 0)
        tiles.pack_start(self.tile(self.num(d.get("gw_rank")), "RANG GW"), True, True, 0)
        tiles.pack_start(self.tile(self.num(d.get("overall_points")), "TOTAL"), True, True, 0)
        tiles.pack_start(self.tile(self.num(d.get("overall_rank")), "RANG GÉNÉRAL"),
                         True, True, 0)
        box.pack_start(tiles, False, False, 2)

        notes = []
        if d.get("chip"):
            notes.append("Chip joué en GW%d : %s" % (d["gw"], d["chip"]))
        if d.get("transfers_cost"):
            notes.append("Transferts payés : −%d pts" % d["transfers_cost"])
        if notes:
            box.pack_start(self.note(" · ".join(notes)), False, False, 0)

        # Terrain : points réels de la journée à la place des xPts
        def tagged(p):
            q = dict(p)
            pts = p.get("gw_points", 0)
            q["badge"] = str(pts)
            q["badge_low"] = pts < 4
            q["bench_txt"] = "%s · %d PTS" % (p["pos"], pts)
            return q
        xi = [tagged(p) for p in d.get("xi", [])]
        bench = [tagged(p) for p in d.get("bench", [])]
        title = Gtk.Box(spacing=6)
        title.pack_start(lbl("GAMEWEEK %d · POINTS RÉELS%s" % (
            d["gw"], "" if d.get("gw_finished") else " (EN COURS)"), "section"), False, False, 0)
        title.pack_end(lbl("BANC %d PTS" % d.get("bench_points", 0), "section"), False, False, 0)
        box.pack_start(title, False, False, 4)
        box.pack_start(self.pitch_view({"xi": xi, "bench": bench}), False, False, 0)

        # Prochaine journée vue par le modèle
        if d.get("next_gw"):
            box.pack_start(Gtk.Separator(), False, False, 2)
            box.pack_start(lbl("GW%d · CE QUE LE MODÈLE CONSEILLE" % d["next_gw"], "section"),
                           False, False, 2)
            t2 = Gtk.Box(spacing=6, homogeneous=True)
            t2.pack_start(self.tile("%.1f" % d.get("next_xpts", 0), "xPTS MEILLEUR ONZE",
                                    "xp-hi"), True, True, 0)
            t2.pack_start(self.tile((d.get("next_captain") or "–").upper(), "CAPITAINE"),
                          True, True, 0)
            t2.pack_start(self.tile("%.1f M" % d.get("bank", 0), "BANQUE"), True, True, 0)
            box.pack_start(t2, False, False, 2)
            box.pack_start(self.plan_row(dict(d.get("suggestion") or {}, gw=d["next_gw"]),
                                         now=True), False, False, 2)
            legal = lbl("Les prix d'achat ne sont pas publics : la revente est estimée au "
                        "prix actuel du joueur.", "legend")
            legal.set_line_wrap(True)
            legal.set_max_width_chars(60)
            box.pack_start(legal, False, False, 0)
        fetched = d.get("fetched")
        if fetched:
            box.pack_start(lbl("Chargée le %s" % datetime.fromisoformat(fetched).astimezone()
                               .strftime("%d/%m %H:%M"), "legend"), False, False, 0)
        return box

    def on_entry_submit(self, *_):
        text = (self.id_entry.get_text() if self.id_entry else self.entry_text).strip()
        m = re.search(r"entry/(\d+)", text) or re.fullmatch(r"\s*(\d{1,10})\s*", text)
        if not m:
            self.entry_error = "Entre un ID numérique (ex. 1234567) ou le lien de l'équipe"
            self.render()
            return
        self.load_manager(int(m.group(1)))

    def load_manager(self, entry_id):
        if self.entry_loading:
            return
        self.entry_loading = entry_id
        self.entry_error = None
        proc = subprocess.Popen([sys.executable, os.path.join(HERE, "update.py"),
                                 "--entry", str(entry_id)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, self._entry_done, entry_id)
        self.render()

    def _entry_done(self, _pid, _status, entry_id):
        self.entry_loading = None
        _PIX_CACHE.clear()
        data = fpl_core.load_entry(entry_id)
        if not data:
            self.entry_error = "Chargement impossible"
        elif not data.get("name"):
            self.entry_error = data.get("error") or "Chargement impossible"
        else:
            managers = [m for m in self.ui.get("managers", []) if m["id"] != entry_id]
            managers.insert(0, {"id": entry_id, "name": data["name"]})
            self.ui["managers"] = managers[:fpl_core.MAX_SAVED_ENTRIES]
            self.ui["manager_id"] = entry_id
            save_ui(self.ui)
            self.entry_text = ""
        self.render()

    def on_manager_pick(self, _b, entry_id):
        self.entry_error = None
        self.ui["manager_id"] = entry_id
        save_ui(self.ui)
        if not fpl_core.load_entry(entry_id):
            self.load_manager(entry_id)
        else:
            self.render()

    def on_manager_remove(self, _b, entry_id):
        self.ui["managers"] = [m for m in self.ui.get("managers", []) if m["id"] != entry_id]
        if self.ui.get("manager_id") == entry_id:
            self.ui["manager_id"] = (self.ui["managers"][0]["id"]
                                     if self.ui["managers"] else None)
        save_ui(self.ui)
        try:
            os.remove(fpl_core.entry_file(entry_id))
        except OSError:
            pass
        self.render()
