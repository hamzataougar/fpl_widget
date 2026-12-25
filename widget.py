#!/usr/bin/env python3
"""Widget de bureau GTK3 : équipe FPL d'inspiration (vue terrain / liste)."""
import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser("~/.local/share/fpl-widget")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
POS_FILE = os.path.join(DATA_DIR, "position.json")
UI_FILE = os.path.join(DATA_DIR, "ui.json")
PHOTO_DIR = os.path.expanduser("~/.cache/fpl-widget/photos")
BADGE_DIR = os.path.expanduser("~/.cache/fpl-widget/badges")
FORM_RGB = {"W": (0.0, 0.898, 0.627), "D": (0.55, 0.57, 0.72), "L": (1.0, 0.36, 0.478)}

WIDTH = 380
BG_AVATAR = (0.13, 0.15, 0.29)
STATUS_RGB = {"a": (0.0, 0.898, 0.627), "d": (1.0, 0.71, 0.278), "x": (1.0, 0.36, 0.478)}
JOURS = ["LUN", "MAR", "MER", "JEU", "VEN", "SAM", "DIM"]
MOIS = ["JAN", "FÉV", "MAR", "AVR", "MAI", "JUIN", "JUIL", "AOÛT", "SEPT", "OCT", "NOV", "DÉC"]

CSS = """
window { background: transparent; }
* { font-family: "Barlow", sans-serif; }
label { color: #E8EAF6; font-size: 11px; }
.card {
  background-image: linear-gradient(170deg, rgb(27, 31, 68), rgb(10, 12, 28));
  border-radius: 22px;
  border: 1px solid rgba(255, 255, 255, 0.07);
  padding: 16px 16px 12px 16px;
}
.cond { font-family: "Barlow Condensed", sans-serif; }
.brand { color: #00E5A0; font-size: 10px; font-weight: 800; letter-spacing: 3px; }
.title { font-family: "Barlow Condensed"; font-size: 26px; font-weight: 800; }
.sub { color: #8186B3; font-size: 10px; font-weight: 600; letter-spacing: 1px; }
.urgent { color: #FFB547; }
.big-xp { font-family: "Barlow Condensed"; font-size: 30px; font-weight: 800; color: #00E5A0; }
.big-xp-unit { color: #00E5A0; font-size: 9px; font-weight: 700; letter-spacing: 2px; }
.section { color: #5F6491; font-size: 9px; font-weight: 700; letter-spacing: 2.5px; }

/* segmented control */
.seg { background: rgba(255, 255, 255, 0.05); border-radius: 9px; padding: 2px; }
.seg button {
  background: none; border: none; box-shadow: none; min-height: 0;
  padding: 2px 10px; border-radius: 7px;
}
.seg button label { font-family: "Barlow Condensed"; font-size: 11px; font-weight: 700;
  letter-spacing: 1px; color: #6B7099; }
.seg button.active { background: rgba(0, 229, 160, 0.16); }
.seg button.active label { color: #00E5A0; }
.refresh { background: none; border: none; box-shadow: none; padding: 0 4px; min-height: 0; }
.refresh label { color: #5F6491; font-size: 15px; }
.refresh:hover label { color: #00E5A0; }

/* terrain */
.tok-name {
  font-family: "Barlow Condensed"; font-size: 12px; font-weight: 700;
  background: rgba(8, 10, 24, 0.82); border-radius: 5px; padding: 0 5px; letter-spacing: 0.5px;
}
.tok-xp {
  font-family: "Barlow Condensed"; font-size: 11px; font-weight: 800;
  background: #0B0D1E; color: #00E5A0; border: 1px solid rgba(0, 229, 160, 0.5);
  border-radius: 7px; padding: 0 4px;
}
.tok-xp.low { color: #B4B9DE; border-color: rgba(180, 185, 222, 0.35); }
.badge {
  font-family: "Barlow Condensed"; background: #00E5A0; color: #0B0D1E;
  border-radius: 8px; font-size: 10px; font-weight: 800; padding: 0 5px;
}
.badge-v { background: #0B0D1E; color: #00E5A0; border: 1px solid #00E5A0; }

/* pastilles adversaires : plein = domicile, contour = extérieur */
.fx { font-family: "Barlow Condensed"; border-radius: 5px; font-size: 10px; font-weight: 700;
  padding: 0 4px; min-width: 26px; border: 1px solid transparent; }
.fdr1, .fdr2 { background: rgba(0, 229, 160, 0.22); color: #4DF5C0; }
.fdr3 { background: rgba(255, 255, 255, 0.10); color: #D5D8F0; }
.fdr4 { background: rgba(255, 181, 71, 0.22); color: #FFC56B; }
.fdr5 { background: rgba(255, 92, 122, 0.24); color: #FF8BA0; }
.fdr0 { background: rgba(255, 255, 255, 0.04); color: #5F6491; }
.away { background: transparent; }
.away.fdr1, .away.fdr2 { border-color: rgba(0, 229, 160, 0.55); }
.away.fdr3 { border-color: rgba(255, 255, 255, 0.25); }
.away.fdr4 { border-color: rgba(255, 181, 71, 0.6); }
.away.fdr5 { border-color: rgba(255, 92, 122, 0.6); }

/* liste */
.name { font-family: "Barlow Condensed"; font-weight: 700; font-size: 14px; letter-spacing: 0.3px; }
.meta { color: #8186B3; font-size: 10px; font-weight: 500; }
.xp { font-family: "Barlow Condensed"; font-size: 18px; font-weight: 800; min-width: 34px; }
.xp-hi { color: #00E5A0; }
.xp-mid { color: #E8EAF6; }
.xp-lo { color: #8186B3; }
.xp-unit { color: #5F6491; font-size: 8px; font-weight: 700; letter-spacing: 1px; }

/* banc */
.bench-strip { background: rgba(255, 255, 255, 0.035); border-radius: 14px; padding: 8px 6px; }
.bench-name { font-family: "Barlow Condensed"; font-size: 11px; font-weight: 600; color: #9DA2CC; }
.bench-xp { font-family: "Barlow Condensed"; font-size: 10px; font-weight: 700; color: #6B7099; }

/* plan */
.plan-gw { font-family: "Barlow Condensed"; font-size: 12px; font-weight: 800; color: #6B7099;
  min-width: 40px; }
.plan-gw.now { color: #00E5A0; }
.plan-none { color: #5F6491; font-size: 11px; }
.plan-out { font-family: "Barlow Condensed"; color: #FF8BA0; font-size: 13px; font-weight: 600; }
.plan-in { font-family: "Barlow Condensed"; color: #4DF5C0; font-size: 13px; font-weight: 700; }
.plan-arrow { color: #5F6491; }
.gain { font-family: "Barlow Condensed"; color: #00E5A0; font-size: 12px; font-weight: 800; }
.footer { color: #4F5480; font-size: 9px; font-weight: 500; }
separator { background: rgba(255, 255, 255, 0.06); min-height: 1px; margin: 10px 0; }
tooltip { background: #0B0D1E; border-radius: 8px; }
tooltip label { font-size: 11px; }

/* onglets */
.tabs { background: rgba(255, 255, 255, 0.045); border-radius: 12px; padding: 3px; }
.tabs button {
  background: none; border: none; box-shadow: none; min-height: 0;
  padding: 5px 0; border-radius: 9px;
}
.tabs button label { font-family: "Barlow Condensed"; font-size: 11px; font-weight: 700;
  letter-spacing: 1px; color: #6B7099; }
.tabs button:hover label { color: #B4B9DE; }
.tabs button.active { background-image: linear-gradient(135deg, rgba(0, 229, 160, 0.24), rgba(0, 229, 160, 0.10)); }
.tabs button.active label { color: #00E5A0; }

/* matchs */
.day { font-family: "Barlow Condensed"; color: #8186B3; font-size: 11px; font-weight: 700;
  letter-spacing: 1.5px; }
.m-team { font-family: "Barlow Condensed"; font-size: 14px; font-weight: 600; color: #B4B9DE; }
.m-win { color: #FFFFFF; font-weight: 800; }
.m-lose { color: #6B7099; }
.score { font-family: "Barlow Condensed"; font-size: 15px; font-weight: 800; color: #FFFFFF;
  background: rgba(255, 255, 255, 0.08); border-radius: 7px; padding: 1px 0; min-width: 54px; }
.score.live { background: rgba(255, 92, 122, 0.22); color: #FF8BA0; }
.kick { font-family: "Barlow Condensed"; font-size: 14px; font-weight: 700; color: #00E5A0;
  border: 1px solid rgba(0, 229, 160, 0.35); border-radius: 7px; padding: 0 0; min-width: 54px; }
.m-status { font-family: "Barlow Condensed"; font-size: 10px; font-weight: 700; color: #5F6491;
  min-width: 26px; }
.m-row { padding: 3px 4px; border-radius: 8px; }
.m-row:hover { background: rgba(255, 255, 255, 0.04); }

/* classement */
.th { font-family: "Barlow Condensed"; color: #5F6491; font-size: 10px; font-weight: 700;
  letter-spacing: 1px; }
.td { font-family: "Barlow Condensed"; color: #B4B9DE; font-size: 13px; font-weight: 500; }
.td-team { font-family: "Barlow Condensed"; color: #E8EAF6; font-size: 13px; font-weight: 700;
  letter-spacing: 0.5px; }
.td-pts { font-family: "Barlow Condensed"; color: #FFFFFF; font-size: 14px; font-weight: 800; }
.td-rank { font-family: "Barlow Condensed"; color: #6B7099; font-size: 12px; font-weight: 700; }
.zone-ucl { color: #00E5A0; }
.zone-rel { color: #FF8BA0; }
.legend { color: #5F6491; font-size: 9px; font-weight: 500; }
.own { font-family: "Barlow Condensed"; font-size: 11px; font-weight: 800; color: #C9A7FF;
  background: rgba(170, 120, 255, 0.16); border-radius: 6px; padding: 0 5px; min-width: 38px; }
.in-squad { font-family: "Barlow Condensed"; font-size: 9px; font-weight: 800; color: #0B0D1E;
  background: #C9A7FF; border-radius: 5px; padding: 0 4px; }
.intro { color: #8186B3; font-size: 10px; }
.legend.zone-ucl { color: #00E5A0; }
.legend.zone-rel { color: #FF8BA0; }
"""
CSS = CSS.encode("utf-8")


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


def player_tooltip(p):
    tip = ["%s · %s · %.1f M" % (p["name"], p["team"].upper(), p["price"]),
           "xPts : %.1f   (suivantes : %s)" % (
               p["xp"], " · ".join("%.1f" % x for x in p.get("xp_next", [])))]
    if p.get("breakdown"):
        tip.append(", ".join("%s %+.1f" % (k, v) for k, v in p["breakdown"].items()))
    if p.get("news"):
        tip.append("⚠ " + p["news"])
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


# ------------------------------------------------------------------ avatar
_PIX_CACHE = {}


def photo_pixbuf(code, size):
    key = (code, size)
    if key in _PIX_CACHE:
        return _PIX_CACHE[key]
    pix = None
    path = os.path.join(PHOTO_DIR, "%s.png" % code)
    if code and os.path.exists(path):
        try:
            full = GdkPixbuf.Pixbuf.new_from_file(path)
            w = full.get_width()
            side = int(w * 0.9)                      # cadrage visage : haut de la photo
            crop = full.new_subpixbuf((w - side) // 2, int(w * 0.02), side, side)
            pix = crop.scale_simple(size, size, GdkPixbuf.InterpType.HYPER)
        except GLib.Error:
            pix = None
    _PIX_CACHE[key] = pix
    return pix


class Avatar(Gtk.DrawingArea):
    def __init__(self, code, status, size=32, ring=True):
        super().__init__()
        self.code, self.size, self.ring = code, size, ring
        self.status = status if status in ("a", "d") else "x"
        self.set_size_request(size + 6, size + 6)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self.on_draw)

    def on_draw(self, _w, cr):
        s = self.size
        c = s / 2 + 3
        # ombre douce
        cr.arc(c, c + 1.5, s / 2 + 1, 0, 2 * math.pi)
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.fill()
        cr.arc(c, c, s / 2, 0, 2 * math.pi)
        cr.set_source_rgb(*BG_AVATAR)
        cr.fill_preserve()
        cr.save()
        cr.clip()
        pix = photo_pixbuf(self.code, s)
        if pix:
            Gdk.cairo_set_source_pixbuf(cr, pix, 3, 3 + s * 0.06)
            cr.paint()
        cr.restore()
        if self.ring:
            cr.arc(c, c, s / 2 + 0.8, 0, 2 * math.pi)
            cr.set_source_rgb(*STATUS_RGB[self.status])
            cr.set_line_width(2.2)
            cr.stroke()
        return False


def badge_pixbuf(code, size):
    key = ("badge", code, size)
    if key in _PIX_CACHE:
        return _PIX_CACHE[key]
    pix = None
    path = os.path.join(BADGE_DIR, "%s.png" % code)
    if os.path.exists(path):
        try:
            pix = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, size, size, True)
        except GLib.Error:
            pix = None
    _PIX_CACHE[key] = pix
    return pix


def crest(code, size=18):
    pix = badge_pixbuf(code, size)
    if pix:
        img = Gtk.Image.new_from_pixbuf(pix)
    else:
        img = Gtk.Box()
    img.set_size_request(size, size)
    img.set_valign(Gtk.Align.CENTER)
    return img


class FormDots(Gtk.DrawingArea):
    """5 derniers résultats : pastilles vert / gris / corail (le plus récent à droite)."""

    def __init__(self, form):
        super().__init__()
        self.form = form
        self.set_size_request(5 * 9, 12)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self.on_draw)

    def on_draw(self, _w, cr):
        offset = 5 - len(self.form)
        for i in range(5):
            cx = i * 9 + 4.5
            if i < offset:
                cr.arc(cx, 6, 2, 0, 2 * math.pi)
                cr.set_source_rgba(1, 1, 1, 0.1)
            else:
                cr.arc(cx, 6, 3.4, 0, 2 * math.pi)
                cr.set_source_rgb(*FORM_RGB[self.form[i - offset]])
            cr.fill()
        return False


# ------------------------------------------------------------------ terrain
class Pitch(Gtk.DrawingArea):
    """Pelouse stylisée (bandes + lignes), but en bas, demi-cercle central en haut."""

    def __init__(self, height):
        super().__init__()
        self.set_size_request(-1, height)
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        r = 16
        cr.new_sub_path()
        cr.arc(W - r, r, r, -math.pi / 2, 0)
        cr.arc(W - r, H - r, r, 0, math.pi / 2)
        cr.arc(r, H - r, r, math.pi / 2, math.pi)
        cr.arc(r, r, r, math.pi, 3 * math.pi / 2)
        cr.close_path()
        cr.save()
        cr.clip()
        import cairo
        g = cairo.LinearGradient(0, 0, 0, H)
        g.add_color_stop_rgb(0, 0.05, 0.27, 0.22)
        g.add_color_stop_rgb(1, 0.03, 0.15, 0.15)
        cr.set_source(g)
        cr.paint()
        bands = 9
        for i in range(bands):
            if i % 2 == 0:
                cr.rectangle(0, i * H / bands, W, H / bands)
        cr.set_source_rgba(1, 1, 1, 0.028)
        cr.fill()
        # halo lumineux central
        rg = cairo.RadialGradient(W / 2, H * 0.35, 10, W / 2, H * 0.35, W * 0.8)
        rg.add_color_stop_rgba(0, 0.0, 0.9, 0.63, 0.10)
        rg.add_color_stop_rgba(1, 0.0, 0.9, 0.63, 0.0)
        cr.set_source(rg)
        cr.paint()

        cr.set_source_rgba(1, 1, 1, 0.14)
        cr.set_line_width(1.3)
        m = 10
        cr.rectangle(m, m, W - 2 * m, H - 2 * m)
        cr.stroke()
        cr.arc(W / 2, m, 42, 0, math.pi)                       # rond central
        cr.stroke()
        bw, bh = W * 0.56, H * 0.16                            # surface de réparation
        cr.rectangle((W - bw) / 2, H - m - bh, bw, bh)
        cr.stroke()
        gw, gh = W * 0.26, H * 0.06                            # surface de but
        cr.rectangle((W - gw) / 2, H - m - gh, gw, gh)
        cr.stroke()
        cr.arc(W / 2, H - m - bh, 26, math.pi + 0.55, 2 * math.pi - 0.55)  # arc
        cr.stroke()
        cr.restore()
        return False


def token(p):
    """Joueur sur le terrain : photo, badges, nom maillot, xPts, adversaire."""
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.set_size_request(68, -1)
    box.set_halign(Gtk.Align.CENTER)
    ov = Gtk.Overlay()
    ov.add(Avatar(p["code"], p["status"], 42))
    xp = lbl("%.1f" % p["xp"], "tok-xp", None if p["xp"] >= 4.5 else "low", xalign=0.5)
    xp.set_halign(Gtk.Align.END)
    xp.set_valign(Gtk.Align.END)
    ov.add_overlay(xp)
    if p.get("role"):
        b = lbl(p["role"], "badge", "badge-v" if p["role"] == "V" else None, xalign=0.5)
        b.set_halign(Gtk.Align.START)
        b.set_valign(Gtk.Align.START)
        ov.add_overlay(b)
    ov.set_halign(Gtk.Align.CENTER)
    box.pack_start(ov, False, False, 0)
    name = lbl(p["name"].upper(), "tok-name", xalign=0.5, chars=10)
    name.set_halign(Gtk.Align.CENTER)
    box.pack_start(name, False, False, 0)
    chip = fx_chip(p["fixtures"][0] if p["fixtures"] else [])
    chip.set_halign(Gtk.Align.CENTER)
    box.pack_start(chip, False, False, 0)
    box.set_tooltip_text(player_tooltip(p))
    return box


# ------------------------------------------------------------------ fenêtre
class FplWidget(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="FPL Widget")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_keep_below(True)
        self.set_icon_from_file(os.path.join(HERE, "icon.svg"))
        self.stick()
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        if visual and screen.is_composited():
            self.set_visual(visual)
        self.set_app_paintable(True)

        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self.on_press)
        self.connect("configure-event", self.on_configure)
        # Après un clic sur l'icône, le widget passe au premier plan puis
        # retourne au niveau du bureau quand la souris le quitte (ou après 15 s)
        self.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.hovered = False
        self.raise_timer = None
        self.connect("enter-notify-event", self.on_enter)
        self.connect("leave-notify-event", self.on_leave)

        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.card.get_style_context().add_class("card")
        self.card.set_size_request(WIDTH, -1)
        self.add(self.card)

        self.ui = load_ui()
        self.updating = False
        self.render()
        self.restore_position()

        mon = Gio.File.new_for_path(STATE_FILE).monitor_file(Gio.FileMonitorFlags.NONE, None)
        mon.connect("changed", lambda *a: GLib.timeout_add(300, self._render_once))
        self.monitor = mon
        GLib.timeout_add_seconds(60, self._tick)

    # ------------------------------------------------------------ rendu
    def _render_once(self):
        _PIX_CACHE.clear()
        self.render()
        return False

    def _tick(self):
        self.render()
        return True

    def render(self):
        for c in self.card.get_children():
            self.card.remove(c)
        try:
            with open(STATE_FILE) as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = None

        if not state or "xpts" not in state.get("view", {}):
            self.card.pack_start(lbl("FANTASY PL", "brand"), False, False, 0)
            msg = ("SAISON TERMINÉE" if state and state.get("season_over")
                   else "CALCUL DE L'ÉQUIPE…")
            self.card.pack_start(lbl(msg, "title"), False, False, 6)
            if not self.updating:
                self.run_update()
            self.card.show_all()
            return

        v = state["view"]
        self.card.pack_start(self.header(v), False, False, 0)
        self.card.pack_start(self.tab_bar(), False, False, 10)
        tab = self.ui.get("tab", "team")
        if tab == "matches":
            self.card.pack_start(self.matches_view(state.get("matches", {})), False, False, 0)
        elif tab == "table":
            self.card.pack_start(self.table_view(state.get("table", [])), False, False, 0)
        elif tab == "diffs":
            self.card.pack_start(self.diffs_view(state.get("differentials", [])),
                                 False, False, 0)
        else:
            self.team_tab(state, v)
        self.card.pack_start(Gtk.Separator(), False, False, 0)

        upd = datetime.fromisoformat(state["updated"]).astimezone()
        foot = Gtk.Box(spacing=6)
        foot.pack_start(lbl("VALEUR %.1f M · BANQUE %.1f M" % (v["value"], v["bank"]),
                            "footer"), False, False, 0)
        foot.pack_end(lbl("MÀJ %s" % upd.strftime("%d/%m %H:%M"), "footer"), False, False, 0)
        self.card.pack_start(foot, False, False, 2)
        self.card.show_all()
        self.resize(1, 1)

    def header(self, v):
        box = Gtk.Box(spacing=8)
        left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        left.pack_start(lbl("FANTASY PL", "brand"), False, False, 0)
        left.pack_start(lbl("GAMEWEEK %d" % v["gw"], "title"), False, False, 0)
        date, remaining, urgent = deadline_info(v["deadline"])
        left.pack_start(lbl("DEADLINE %s  ·  %s" % (date, remaining), "sub",
                            "urgent" if urgent else None), False, False, 0)
        box.pack_start(left, True, True, 0)

        right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        top = Gtk.Box(spacing=4)
        top.pack_end(self.refresh_button(), False, False, 0)
        right.pack_start(top, False, False, 0)
        xp = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        xp.pack_start(lbl("%.1f" % v["xpts"], "big-xp", xalign=1.0), False, False, 0)
        xp.pack_start(lbl("xPTS ÉQUIPE", "big-xp-unit", xalign=1.0), False, False, 0)
        xp.set_tooltip_text("Total des points attendus du onze, capitaine compté double")
        right.pack_start(xp, False, False, 0)
        box.pack_end(right, False, False, 0)
        return box

    def tab_bar(self):
        bar = Gtk.Box(spacing=2, homogeneous=True)
        bar.get_style_context().add_class("tabs")
        current = self.ui.get("tab", "team")
        for key, text in (("team", "ÉQUIPE"), ("matches", "MATCHS"),
                          ("table", "CLASSEMENT"), ("diffs", "DIFFÉRENTIELS")):
            b = Gtk.Button(label=text)
            if key == current:
                b.get_style_context().add_class("active")
            b.connect("clicked", self.on_tab, key)
            bar.pack_start(b, True, True, 0)
        return bar

    def on_tab(self, _b, key):
        self.ui["tab"] = key
        save_ui(self.ui)
        self.render()

    def team_tab(self, state, v):
        top = Gtk.Box(spacing=6)
        top.pack_start(lbl("ONZE DE DÉPART", "section"), False, False, 0)
        top.pack_end(self.segmented(), False, False, 0)
        self.card.pack_start(top, False, False, 0)
        if self.ui.get("view") == "list":
            self.card.pack_start(self.list_view(v), False, False, 4)
        else:
            self.card.pack_start(self.pitch_view(v), False, False, 4)
        self.card.pack_start(Gtk.Separator(), False, False, 0)
        self.card.pack_start(lbl("PLAN DE TRANSFERTS · 1 PAR JOURNÉE", "section"),
                             False, False, 0)
        plan_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for i, e in enumerate(state.get("plan", [])):
            plan_box.pack_start(self.plan_row(e, now=(i == 0)), False, False, 0)
        self.card.pack_start(plan_box, False, False, 6)

    # ---------------------------------------------------------- matchs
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

    # --------------------------------------------------- différentiels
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
            box.pack_start(self.diff_row(p), False, False, 0)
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

    # ------------------------------------------------------ classement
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

    def refresh_button(self):
        btn = Gtk.Button(label="⟳" if not self.updating else "…")
        btn.get_style_context().add_class("refresh")
        btn.set_tooltip_text("Mettre à jour maintenant")
        btn.connect("clicked", lambda *_: self.run_update())
        return btn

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
                row.pack_start(token(p), False, False, 0)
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
            b.pack_start(lbl("%s · %.1f" % (p["pos"], p["xp"]), "bench-xp", xalign=0.5),
                         False, False, 0)
            b.set_tooltip_text(player_tooltip(p))
            strip.pack_start(b, True, True, 0)
        box.pack_start(strip, False, False, 0)
        return box

    # ----------------------------------------------------------- liste
    def list_view(self, v):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        for p in v["xi"]:
            box.pack_start(self.list_row(p), False, False, 0)
        box.pack_start(lbl("BANC", "section"), False, False, 6)
        for p in v["bench"]:
            box.pack_start(self.list_row(p, bench=True), False, False, 0)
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

    # ------------------------------------------------------ mise à jour
    def run_update(self):
        if self.updating:
            return
        self.updating = True
        proc = subprocess.Popen([sys.executable, os.path.join(HERE, "update.py")],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        GLib.child_watch_add(GLib.PRIORITY_DEFAULT, proc.pid, self._update_done)
        self.render()

    def _update_done(self, pid, status):
        self.updating = False
        _PIX_CACHE.clear()
        self.render()

    # ---------------------------------------------------- premier plan
    def bring_to_front(self):
        self.set_keep_below(False)
        self.set_keep_above(True)
        self.present_with_time(Gdk.CURRENT_TIME)
        if self.raise_timer:
            GLib.source_remove(self.raise_timer)
        self.raise_timer = GLib.timeout_add_seconds(15, self._timeout_back)

    def send_to_desktop(self):
        if self.raise_timer:
            GLib.source_remove(self.raise_timer)
            self.raise_timer = None
        self.set_keep_above(False)
        self.set_keep_below(True)

    def _timeout_back(self):
        self.raise_timer = None
        if not self.hovered:
            self.send_to_desktop()
        return False

    def on_enter(self, _w, ev):
        self.hovered = True
        return False

    def on_leave(self, _w, ev):
        if ev.detail == Gdk.NotifyType.INFERIOR:   # passage entre widgets internes
            return False
        self.hovered = False
        self.send_to_desktop()
        return False

    # -------------------------------------------------------- position
    def on_press(self, _w, ev):
        if ev.button == 1:
            self.begin_move_drag(ev.button, int(ev.x_root), int(ev.y_root), ev.time)
        return False

    def on_configure(self, _w, ev):
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(POS_FILE, "w") as f:
            json.dump({"x": ev.x, "y": ev.y}, f)
        return False

    def restore_position(self):
        geo = self.get_screen().get_display().get_primary_monitor().get_geometry()
        try:
            with open(POS_FILE) as f:
                pos = json.load(f)
            x = min(max(pos["x"], geo.x), geo.x + geo.width - WIDTH - 40)
            y = min(max(pos["y"], geo.y), geo.y + geo.height - 200)
            self.move(x, y)
        except (OSError, ValueError, KeyError):
            self.move(geo.x + geo.width - WIDTH - 60, geo.y + 40)


class FplApp(Gtk.Application):
    """Instance unique : relancer l'app ramène le widget au premier plan."""

    def __init__(self):
        super().__init__(application_id="net.fplwidget.Widget")
        self.win = None

    def do_activate(self):
        if self.win is None:
            self.win = FplWidget(self)
            self.win.show_all()
        self.win.bring_to_front()


def main():
    # Nom de classe de la fenêtre = StartupWMClass du raccourci : GNOME relie
    # ainsi la fenêtre à l'icône du dock (comme pour le Terminal)
    GLib.set_prgname("fpl-widget")
    Gdk.set_program_class("fpl-widget")
    GLib.set_application_name("FPL Widget")
    FplApp().run(sys.argv)


if __name__ == "__main__":
    main()
