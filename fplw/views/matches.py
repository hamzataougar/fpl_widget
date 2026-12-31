"""Onglet Matchs : résultats et calendrier."""
from datetime import datetime, timezone

from gi.repository import Gtk

from ..common import JOURS, MOIS, lbl
from ..drawing import crest


class MatchesView:
    def matches_view(self, m):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        if not m:
            box.pack_start(lbl("Aucune donnée de match", "plan-none"), False, False, 0)
            return box
        if "past" in m:
            box.pack_start(lbl("GAMEWEEK %d · RÉSULTATS" % m["past"]["gw"], "section"),
                           False, False, 4)
            for x in m["past"]["matches"]:
                box.pack_start(self.match_row(x), False, False, 0)
        if "next" in m:
            box.pack_start(Gtk.Separator(), False, False, 0)
            box.pack_start(lbl("GAMEWEEK %d · À VENIR" % m["next"]["gw"], "section"),
                           False, False, 4)
            day = None
            for x in m["next"]["matches"]:
                d = self.day_label(x["kickoff"])
                if d != day:
                    day = d
                    box.pack_start(lbl(d, "day"), False, False, 4)
                box.pack_start(self.match_row(x), False, False, 0)
        return box

    @staticmethod

    def day_label(kickoff):
        if not kickoff:
            return "DATE À CONFIRMER"
        k = datetime.strptime(kickoff, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc).astimezone()
        return "%s %d %s" % (JOURS[k.weekday()], k.day, MOIS[k.month - 1])

    def match_row(self, x):
        row = Gtk.Box(spacing=7)
        row.get_style_context().add_class("m-row")
        played = x["status"] in ("FT", "LIVE") and x["hs"] is not None
        h_cls = a_cls = None
        if played and x["status"] == "FT":
            if x["hs"] > x["as"]:
                h_cls, a_cls = "m-win", "m-lose"
            elif x["hs"] < x["as"]:
                h_cls, a_cls = "m-lose", "m-win"
        home = lbl(x["home"]["short"], "m-team", h_cls, xalign=1.0)
        home.set_hexpand(True)
        row.pack_start(home, True, True, 0)
        row.pack_start(crest(x["home"]["code"], 20), False, False, 0)
        if played:
            mid = lbl("%d - %d" % (x["hs"], x["as"]), "score",
                      "live" if x["status"] == "LIVE" else None, xalign=0.5)
        elif x["kickoff"]:
            k = datetime.strptime(x["kickoff"], "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=timezone.utc).astimezone()
            mid = lbl(k.strftime("%H:%M"), "kick", xalign=0.5)
        else:
            mid = lbl("À CONF.", "kick", xalign=0.5)
        row.pack_start(mid, False, False, 0)
        row.pack_start(crest(x["away"]["code"], 20), False, False, 0)
        away = lbl(x["away"]["short"], "m-team", a_cls)
        away.set_hexpand(True)
        row.pack_start(away, True, True, 0)
        status = {"FT": "TERM.", "LIVE": "%d'" % (x["minutes"] or 0)}.get(x["status"], "")
        row.pack_start(lbl(status, "m-status", xalign=1.0), False, False, 0)
        row.set_tooltip_text("%s – %s" % (x["home"]["name"], x["away"]["name"]))
        return row
