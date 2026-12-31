"""Onglet Suivi : points réels contre xPts prévus."""
from gi.repository import Gtk

from ..common import lbl, deadline_info
from ..drawing import PerfChart


class PerfView:
    def perf_view(self, state):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        perf = state.get("performance", [])
        intro = lbl("Points réellement marqués par l'équipe virtuelle (onze figé à la "
                    "deadline, remplacements automatiques et capitaine compris), comparés "
                    "aux xPts prévus.", "intro")
        intro.set_line_wrap(True)
        intro.set_max_width_chars(52)
        box.pack_start(intro, False, False, 0)
        if not perf:
            v = state["view"]
            date, _left, _u = deadline_info(v["deadline"])
            box.pack_start(self.note("Le suivi commence avec la GW%d : les premiers points "
                                     "réels s'afficheront dès les premiers matchs après la "
                                     "deadline (%s)." % (v["gw"], date.lower()), "good"),
                           False, False, 6)
            return box

        actual = sum(p["actual"] for p in perf)
        pred = sum(p["predicted"] for p in perf)
        avgs = [p["average"] for p in perf if p.get("average")]
        mae = sum(abs(p["actual"] - p["predicted"]) for p in perf) / len(perf)
        tiles = Gtk.Box(spacing=6, homogeneous=True)
        tiles.pack_start(self.tile(str(actual), "PTS RÉELS", "xp-hi"), True, True, 0)
        tiles.pack_start(self.tile("%.0f" % pred, "xPTS PRÉVUS"), True, True, 0)
        tiles.pack_start(self.tile("%.1f" % (actual / len(perf)), "MOY. / GW"), True, True, 0)
        tiles.pack_start(self.tile("%.1f" % (sum(avgs) / len(avgs)) if avgs else "–",
                                   "MOY. FPL"), True, True, 0)
        box.pack_start(tiles, False, False, 4)
        box.pack_start(PerfChart(perf), False, False, 4)
        legend = Gtk.Box(spacing=10)
        legend.pack_start(lbl("▮ réel", "legend", "zone-ucl"), False, False, 0)
        legend.pack_start(lbl("— prévu", "legend"), False, False, 0)
        legend.pack_start(lbl("● moyenne FPL", "legend"), False, False, 0)
        legend.pack_end(lbl("écart moyen %.1f pts" % mae, "legend"), False, False, 0)
        box.pack_start(legend, False, False, 0)

        g = Gtk.Grid(column_spacing=10, row_spacing=3)
        for c, h in enumerate(["GW", "RÉEL", "PRÉVU", "ÉCART", "CAPITAINE", ""]):
            g.attach(lbl(h, "th", xalign=0.0 if c in (0, 4) else 0.5), c, 0, 1, 1)
        for r, p in enumerate(reversed(perf), 1):
            d = p["actual"] - p["predicted"]
            g.attach(lbl("GW%d" % p["gw"], "td-team"), 0, r, 1, 1)
            g.attach(lbl(str(p["actual"]), "td-pts", xalign=0.5), 1, r, 1, 1)
            g.attach(lbl("%.1f" % p["predicted"], "td", xalign=0.5), 2, r, 1, 1)
            g.attach(lbl("%+.1f" % d, "td", "delta-pos" if d >= 0 else "delta-neg",
                         xalign=0.5), 3, r, 1, 1)
            cap = lbl("%s %d" % (p["captain"].upper(), p["captain_pts"]), "td", chars=14)
            cap.set_hexpand(True)
            g.attach(cap, 4, r, 1, 1)
            g.attach(lbl("" if p["final"] else "PROVISOIRE", "prov", xalign=1.0), 5, r, 1, 1)
        box.pack_start(g, False, False, 6)
        box.pack_start(self.calibration_block(state), False, False, 4)
        return box

    def calibration_block(self, state):
        """Précision du modèle sur tous les joueurs, comparée à la forme seule."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        cal = state.get("calibration")
        if not cal:
            box.pack_start(lbl("PRÉCISION DU MODÈLE", "section"), False, False, 0)
            txt = lbl("Les xPts de tous les joueurs sont notés jusqu'à la deadline de la "
                      "GW%d, puis comparés aux points réels et à la forme seule."
                      % state["view"]["gw"], "legend")
            txt.set_line_wrap(True)
            txt.set_max_width_chars(60)
            box.pack_start(txt, False, False, 0)
            return box
        box.pack_start(lbl("PRÉCISION DU MODÈLE · %d JOURNÉE%s · %d JOUEURS" % (
            len(cal["gws"]), "S" if len(cal["gws"]) > 1 else "", cal["n"]), "section"),
            False, False, 0)
        better = cal["mae_model"] <= cal["mae_form"]
        tiles = Gtk.Box(spacing=6, homogeneous=True)
        tiles.pack_start(self.tile("%.2f" % cal["mae_model"], "ÉCART MODÈLE",
                                   "xp-hi" if better else None), True, True, 0)
        tiles.pack_start(self.tile("%.2f" % cal["mae_form"], "ÉCART FORME"), True, True, 0)
        top_m = sum(g["top_model"] for g in cal["per_gw"]) / len(cal["per_gw"])
        top_f = sum(g["top_form"] for g in cal["per_gw"]) / len(cal["per_gw"])
        tiles.pack_start(self.tile("%.1f" % top_m, "TOP 20 MODÈLE",
                                   "xp-hi" if top_m >= top_f else None), True, True, 0)
        tiles.pack_start(self.tile("%.1f" % top_f, "TOP 20 FORME"), True, True, 0)
        box.pack_start(tiles, False, False, 0)
        txt = lbl("Écart : erreur moyenne par joueur, en points (plus bas = mieux). Top 20 : "
                  "points réels moyens des 20 joueurs les mieux notés (plus haut = mieux). "
                  "Biais : " + " · ".join("%s %+.1f" % kv for kv in cal["bias"].items()),
                  "legend")
        txt.set_line_wrap(True)
        txt.set_max_width_chars(60)
        box.pack_start(txt, False, False, 0)
        return box
