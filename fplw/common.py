"""Constantes et petits utilitaires partagés par l'interface."""
import json
import os
from datetime import datetime, timezone

from gi.repository import Gdk, Gtk, Pango

import fpl_core


HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = fpl_core.DATA_DIR
STATE_FILE = fpl_core.STATE_FILE
UI_FILE = fpl_core.UI_FILE
POS_FILE = os.path.join(DATA_DIR, "position.json")
PHOTO_DIR = fpl_core.PHOTO_DIR
BADGE_DIR = fpl_core.BADGE_DIR
FORM_RGB = {"W": (0.0, 0.898, 0.627), "D": (0.55, 0.57, 0.72), "L": (1.0, 0.36, 0.478)}

WIDTH = 380
BG_AVATAR = (0.13, 0.15, 0.29)
STATUS_RGB = {"a": (0.0, 0.898, 0.627), "d": (1.0, 0.71, 0.278), "x": (1.0, 0.36, 0.478)}
JOURS = ["LUN", "MAR", "MER", "JEU", "VEN", "SAM", "DIM"]
MOIS = ["JAN", "FÉV", "MAR", "AVR", "MAI", "JUIN", "JUIL", "AOÛT", "SEPT", "OCT", "NOV", "DÉC"]


def lbl(text, *classes, xalign=0.0, chars=None):
    w = Gtk.Label(label=text)
    w.set_xalign(xalign)
    if chars:
        w.set_ellipsize(Pango.EllipsizeMode.END)
        w.set_max_width_chars(chars)
    for c in classes:
        if c:
            w.get_style_context().add_class(c)
    return w


def deadline_info(deadline):
    dl = datetime.strptime(deadline, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    secs = (dl - datetime.now(timezone.utc)).total_seconds()
    loc = dl.astimezone()
    date = "%s %d %s · %s" % (JOURS[loc.weekday()], loc.day, MOIS[loc.month - 1],
                              loc.strftime("%H:%M"))
    if secs <= 0:
        return date, "DEADLINE PASSÉE", True
    d, rem = divmod(int(secs), 86400)
    h, rem = divmod(rem, 3600)
    left = ("J-%d %02dH" % (d, h)) if d else ("%dH %02dMIN" % (h, rem // 60))
    return date, left, secs < 6 * 3600


def fx_chip(gw_fixtures):
    """Pastille adversaire : code équipe en MAJUSCULES, plein = domicile, contour = ext."""
    if not gw_fixtures:
        return lbl("—", "fx", "fdr0", xalign=0.5)
    txt = "+".join(o["opp"].upper() for o in gw_fixtures)
    fdr = max(o["fdr"] for o in gw_fixtures)
    away = all(not o["home"] for o in gw_fixtures)
    chip = lbl(txt, "fx", "fdr%d" % fdr, "away" if away else None, xalign=0.5)
    chip.set_tooltip_text(" · ".join("%s (%s, difficulté %d)" % (
        o["opp"].upper(), "domicile" if o["home"] else "extérieur", o["fdr"])
        for o in gw_fixtures))
    return chip


def price_text(alert):
    when = {0: "cette nuit", 1: "demain soir"}.get(alert["offset"], "d'ici 3 nuits")
    return "%s de prix probable %s (0,1 M)" % (
        "Baisse" if alert["dir"] == "down" else "Hausse", when)


def player_tooltip(p):
    tip = ["%s · %s · %.1f M" % (p["name"], p["team"].upper(), p["price"]),
           "xPts : %.1f   (suivantes : %s)" % (
               p["xp"], " · ".join("%.1f" % x for x in p.get("xp_next", [])))]
    if p.get("breakdown"):
        tip.append(", ".join("%s %+.1f" % (k, v) for k, v in p["breakdown"].items()))
    if p.get("news"):
        tip.append("⚠ " + p["news"])
    if p.get("price_alert"):
        tip.append(price_text(p["price_alert"]))
    tip.append("Clic : fiche détaillée")
    return "\n".join(tip)


def load_ui():
    try:
        with open(UI_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"view": "pitch"}


def save_ui(ui):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(UI_FILE, "w") as f:
        json.dump(ui, f)


def clickable(widget, callback):
    """Rend un bloc cliquable (curseur main), sans déclencher le déplacement du widget."""
    ev = Gtk.EventBox()
    ev.add(widget)

    def on_press(_w, e):
        if e.button == 1:
            callback()
            return True
        return False

    def on_realize(w):
        w.get_window().set_cursor(Gdk.Cursor.new_from_name(w.get_display(), "pointer"))

    ev.connect("button-press-event", on_press)
    ev.connect("realize", on_realize)
    return ev


def ago(seconds):
    m = int(seconds // 60)
    if m < 60:
        return "%d min" % m
    h = m // 60
    return "%d h" % h if h < 48 else "%d j" % (h // 24)
