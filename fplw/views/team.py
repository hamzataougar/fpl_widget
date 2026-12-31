"""Onglet Équipe : terrain, liste et plan de transferts."""
from gi.repository import Gtk

from ..common import lbl, fx_chip, player_tooltip, save_ui, clickable
from ..drawing import Avatar, Pitch, token


class TeamView:

    def team_tab(self, state, v):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        top = Gtk.Box(spacing=6)
        top.pack_start(lbl("ONZE DE DÉPART", "section"), False, False, 0)
        top.pack_end(self.segmented(), False, False, 0)
        box.pack_start(top, False, False, 0)
        if self.ui.get("view") == "list":
            box.pack_start(self.list_view(v), False, False, 4)
        else:
            box.pack_start(self.pitch_view(v), False, False, 4)
        box.pack_start(Gtk.Separator(), False, False, 0)
        box.pack_start(lbl("PLAN DE TRANSFERTS · 1 PAR JOURNÉE", "section"), False, False, 0)
        plan_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for i, e in enumerate(state.get("plan", [])):
            plan_box.pack_start(self.plan_row(e, now=(i == 0)), False, False, 0)
        box.pack_start(plan_box, False, False, 6)
        return box

    def segmented(self):
        seg = Gtk.Box(spacing=0)
        seg.get_style_context().add_class("seg")
        for key, text in (("pitch", "TERRAIN"), ("list", "LISTE")):
            b = Gtk.Button(label=text)
            if self.ui.get("view", "pitch") == key:
                b.get_style_context().add_class("active")
            b.connect("clicked", self.on_view, key)
            seg.pack_start(b, False, False, 0)
        return seg

    def on_view(self, _b, key):
        self.ui["view"] = key
        save_ui(self.ui)
        self.render()

    # --------------------------------------------------------- terrain

    def pitch_view(self, v):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        ov = Gtk.Overlay()
        ov.add(Pitch(420))
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, homogeneous=True)
        lines.set_margin_top(10)
        lines.set_margin_bottom(8)
        for pos in ("FWD", "MID", "DEF", "GK"):
            row = Gtk.Box(spacing=0, homogeneous=True)
            row.set_halign(Gtk.Align.CENTER)
            players = [p for p in v["xi"] if p["pos"] == pos]
            row.set_size_request(min(len(players), 5) * 70, -1)
            for p in players:
                row.pack_start(clickable(token(p), self.opener(p)), False, False, 0)
            lines.pack_start(row, True, True, 0)
        ov.add_overlay(lines)
        box.pack_start(ov, False, False, 0)

        strip = Gtk.Box(spacing=4, homogeneous=True)
        strip.get_style_context().add_class("bench-strip")
        tag = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        tag.set_valign(Gtk.Align.CENTER)
        tag.pack_start(lbl("BANC", "section", xalign=0.5), False, False, 0)
        strip.pack_start(tag, True, True, 0)
        for p in v["bench"]:
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            b.pack_start(Avatar(p["code"], p["status"], 28), False, False, 0)
            b.pack_start(lbl(p["name"].upper(), "bench-name", xalign=0.5, chars=9),
                         False, False, 0)
            b.pack_start(lbl(p.get("bench_txt") or "%s · %.1f" % (p["pos"], p["xp"]),
                             "bench-xp", xalign=0.5), False, False, 0)
            b.set_tooltip_text(player_tooltip(p))
            strip.pack_start(clickable(b, self.opener(p)), True, True, 0)
        box.pack_start(strip, False, False, 0)
        return box

    # ----------------------------------------------------------- liste

    def list_view(self, v):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        for p in v["xi"]:
            box.pack_start(clickable(self.list_row(p), self.opener(p)), False, False, 0)
        box.pack_start(lbl("BANC", "section"), False, False, 6)
        for p in v["bench"]:
            box.pack_start(clickable(self.list_row(p, bench=True), self.opener(p)),
                           False, False, 0)
        return box

    def list_row(self, p, bench=False):
        row = Gtk.Box(spacing=9)
        row.set_opacity(0.6 if bench else 1.0)
        row.pack_start(Avatar(p["code"], p["status"], 26 if bench else 32), False, False, 0)
        mid = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        mid.set_valign(Gtk.Align.CENTER)
        top = Gtk.Box(spacing=5)
        top.pack_start(lbl(p["name"].upper(), "name", chars=14), False, False, 0)
        if p.get("role"):
            top.pack_start(lbl(p["role"], "badge", "badge-v" if p["role"] == "V" else None),
                           False, False, 0)
        mid.pack_start(top, False, False, 0)
        meta = "%s · %s · %.1f M" % (p["pos"], p["team"].upper(), p["price"])
        if p["status"] != "a" and p.get("chance") is not None:
            meta += " · %d%%" % p["chance"]
        alert = p.get("price_alert")
        if alert:
            meta += "  " + ("▼ PRIX" if alert["dir"] == "down" else "▲ PRIX")
        mid.pack_start(lbl(meta, "meta"), False, False, 0)
        row.pack_start(mid, True, True, 0)

        fx_box = Gtk.Box(spacing=3)
        fx_box.set_valign(Gtk.Align.CENTER)
        for gw in p["fixtures"]:
            fx_box.pack_start(fx_chip(gw), False, False, 0)
        row.pack_start(fx_box, False, False, 0)

        xp = p["xp"]
        cls = "xp-hi" if xp >= 5.5 else "xp-mid" if xp >= 3.5 else "xp-lo"
        xp_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        xp_box.set_valign(Gtk.Align.CENTER)
        xp_box.pack_start(lbl("%.1f" % xp, "xp", cls, xalign=1.0), False, False, 0)
        xp_box.pack_start(lbl("xPTS", "xp-unit", xalign=1.0), False, False, 0)
        row.pack_start(xp_box, False, False, 0)
        row.set_tooltip_text(player_tooltip(p))
        return row

    # ------------------------------------------------------------ plan

    def plan_row(self, e, now):
        row = Gtk.Box(spacing=6)
        row.pack_start(lbl("GW%d" % e["gw"], "plan-gw", "now" if now else None), False, False, 0)
        if "out" not in e:
            row.pack_start(lbl("aucun transfert — on garde l'équipe", "plan-none"),
                           False, False, 0)
        else:
            row.pack_start(Avatar(e.get("out_code"), "x", 18, ring=False), False, False, 0)
            row.pack_start(lbl(e["out_name"].upper(), "plan-out", chars=11), False, False, 0)
            row.pack_start(lbl("→", "plan-arrow"), False, False, 0)
            row.pack_start(Avatar(e.get("in_code"), "a", 18, ring=False), False, False, 0)
            row.pack_start(lbl(e["in_name"].upper(), "plan-in", chars=11), False, False, 0)
            row.pack_end(lbl("+%.1f" % e["gain"], "gain"), False, False, 0)
            row.set_tooltip_text("%s → %s · %.1f M · gain estimé +%.1f xPts sur les "
                                 "prochaines journées%s" % (
                                     e["out_name"], e["in_name"], e["in_price"], e["gain"],
                                     " (joueur indisponible)" if e.get("forced") else ""))
        return row
