"""Composants dessinés avec cairo : avatars, écussons, graphiques, terrain."""
import math
import os

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

from .common import (PHOTO_DIR, BADGE_DIR, FORM_RGB, BG_AVATAR, STATUS_RGB, lbl, fx_chip,
                     price_text, player_tooltip)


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


def set_font(cr, size, bold=True):
    import cairo
    cr.select_font_face("Barlow Condensed", cairo.FONT_SLANT_NORMAL,
                        cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)


def text_center(cr, txt, x, y):
    ext = cr.text_extents(txt)
    cr.move_to(x - ext.width / 2 - ext.x_bearing, y)
    cr.show_text(txt)


def rounded(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class HBar(Gtk.DrawingArea):
    """Barre horizontale (valeur / max), verte si positive, corail si négative."""

    def __init__(self, value, vmax):
        super().__init__()
        self.value, self.vmax = value, max(vmax, 0.01)
        self.set_size_request(-1, 8)
        self.set_hexpand(True)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        rounded(cr, 0, 0, W, H, H / 2)
        cr.set_source_rgba(1, 1, 1, 0.06)
        cr.fill()
        frac = clamp_f(abs(self.value) / self.vmax)
        if frac > 0:
            rounded(cr, 0, 0, max(W * frac, H), H, H / 2)
            cr.set_source_rgb(*(STATUS_RGB["a"] if self.value >= 0 else STATUS_RGB["x"]))
            cr.fill()
        return False


def clamp_f(x):
    return max(0.0, min(1.0, x))


class HistoryChart(Gtk.DrawingArea):
    """Points FPL des dernières journées (barres) ; trait si le joueur n'a pas joué."""

    def __init__(self, history):
        super().__init__()
        self.history = history
        self.set_size_request(-1, 96)
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        n = max(len(self.history), 1)
        top, bottom = 16, 30
        vmax = max([10] + [h["pts"] for h in self.history])
        slot = W / n
        bw = min(34, slot * 0.6)
        for i, h in enumerate(self.history):
            cx = slot * i + slot / 2
            base = H - bottom
            if h["min"] == 0:
                cr.set_source_rgba(1, 1, 1, 0.18)
                cr.rectangle(cx - bw / 2, base - 2, bw, 2)
                cr.fill()
                label = "–"
            else:
                bh = max(3, (H - top - bottom) * max(h["pts"], 0) / vmax)
                rounded(cr, cx - bw / 2, base - bh, bw, bh, 4)
                if h["pts"] >= 6:
                    cr.set_source_rgb(*STATUS_RGB["a"])
                elif h["pts"] >= 3:
                    cr.set_source_rgb(0.62, 0.64, 0.85)
                else:
                    cr.set_source_rgba(0.62, 0.64, 0.85, 0.45)
                cr.fill()
                label = str(h["pts"])
                base -= bh
            cr.set_source_rgb(0.91, 0.92, 0.96)
            set_font(cr, 12)
            text_center(cr, label, cx, base - 4)
            cr.set_source_rgba(0.5, 0.52, 0.7, 1)
            set_font(cr, 10)
            text_center(cr, "GW%d" % h["gw"], cx, H - 15)
            set_font(cr, 9, bold=False)
            text_center(cr, "%d'" % h["min"], cx, H - 3)
        return False


class PerfChart(Gtk.DrawingArea):
    """Suivi : points réels (barres) contre xPts prévus (trait) et moyenne FPL (point)."""

    def __init__(self, perf):
        super().__init__()
        self.perf = perf[-12:]
        self.set_size_request(-1, 130)
        self.connect("draw", self.on_draw)

    def on_draw(self, w, cr):
        W, H = w.get_allocated_width(), w.get_allocated_height()
        top, bottom = 16, 18
        vals = [p["actual"] for p in self.perf] + [p["predicted"] for p in self.perf] + \
            [p.get("average") or 0 for p in self.perf]
        vmax = max([40] + vals) * 1.1
        n = max(len(self.perf), 1)
        slot = W / n
        bw = min(30, slot * 0.55)

        def y(v):
            return H - bottom - (H - top - bottom) * v / vmax

        for i, p in enumerate(self.perf):
            cx = slot * i + slot / 2
            good = p["actual"] >= p["predicted"]
            rounded(cr, cx - bw / 2, y(p["actual"]), bw, y(0) - y(p["actual"]), 4)
            cr.set_source_rgba(*(STATUS_RGB["a"] if good else STATUS_RGB["x"]),
                               1 if p["final"] else 0.5)
            cr.fill()
            cr.set_source_rgb(0.91, 0.92, 0.96)
            cr.set_line_width(2)
            cr.move_to(cx - bw / 2 - 4, y(p["predicted"]))
            cr.line_to(cx + bw / 2 + 4, y(p["predicted"]))
            cr.stroke()
            if p.get("average"):
                cr.arc(cx, y(p["average"]), 3, 0, 2 * math.pi)
                cr.set_source_rgb(0.79, 0.65, 1.0)
                cr.fill()
            cr.set_source_rgb(0.91, 0.92, 0.96)
            set_font(cr, 11)
            text_center(cr, str(p["actual"]), cx, y(max(p["actual"], p["predicted"])) - 5)
            cr.set_source_rgba(0.5, 0.52, 0.7, 1)
            set_font(cr, 10)
            text_center(cr, "GW%d" % p["gw"], cx, H - 4)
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
    if "badge" in p:                       # points réels (onglet Managers)
        xp = lbl(p["badge"], "tok-xp", "pts", xalign=0.5)
        if p.get("badge_low"):
            xp.get_style_context().add_class("low")
    else:
        xp = lbl("%.1f" % p["xp"], "tok-xp", None if p["xp"] >= 4.5 else "low", xalign=0.5)
    xp.set_halign(Gtk.Align.END)
    xp.set_valign(Gtk.Align.END)
    ov.add_overlay(xp)
    if p.get("role"):
        b = lbl(p["role"], "badge", "badge-v" if p["role"] == "V" else None, xalign=0.5)
        b.set_halign(Gtk.Align.START)
        b.set_valign(Gtk.Align.START)
        ov.add_overlay(b)
    alert = p.get("price_alert")
    if alert:
        a = lbl("▼" if alert["dir"] == "down" else "▲", "tok-alert",
                "price-down" if alert["dir"] == "down" else "price-up", xalign=0.5)
        a.set_halign(Gtk.Align.END)
        a.set_valign(Gtk.Align.START)
        a.set_tooltip_text(price_text(alert))
        ov.add_overlay(a)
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
