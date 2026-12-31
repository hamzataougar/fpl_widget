"""Fenêtre principale du widget."""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone

from gi.repository import Gdk, Gio, GLib, Gtk

import fpl_core
from .common import (HERE, DATA_DIR, STATE_FILE, POS_FILE, WIDTH, lbl, deadline_info, load_ui,
                     save_ui, ago)
from .drawing import _PIX_CACHE
from .theme import load_css

from .views.team import TeamView
from .views.matches import MatchesView
from .views.diffs import DiffsView
from .views.table import TableView
from .views.player import PlayerView
from .views.perf import PerfView
from .views.managers import ManagersView
from .views.settings import SettingsView

TABS = (("team", "ÉQUIPE"), ("matches", "MATCHS"), ("table", "CLASSEMENT"),
        ("diffs", "DIFFS"), ("perf", "SUIVI"), ("managers", "MANAGERS"))


class FplWidget(TeamView, MatchesView, DiffsView, TableView, PlayerView, PerfView,
                ManagersView, SettingsView, Gtk.ApplicationWindow):
    """Fenêtre du widget ; chaque onglet est un mixin de fplw/views/."""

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

        self.css = None
        self.apply_theme(fpl_core.load_config())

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
        self.card.set_size_request(self.width, -1)
        self.add(self.card)
        self.connect("key-press-event", self.on_key)

        self.ui = load_ui()
        self.updating = False
        self.auto_tried = False
        self.detail = None          # joueur affiché en fiche détaillée
        self.settings_open = False
        self.entry_text = ""        # saisie en cours dans l'onglet Managers
        self.id_entry = None
        self.entry_loading = None   # ID en cours de chargement
        self.entry_error = None
        self.render()
        self.restore_position()

        mon = Gio.File.new_for_path(STATE_FILE).monitor_file(Gio.FileMonitorFlags.NONE, None)
        mon.connect("changed", lambda *a: GLib.timeout_add(300, self._render_once))
        self.monitor = mon
        GLib.timeout_add_seconds(60, self._tick)

    # ------------------------------------------------------------ rendu
    def _render_once(self):
        _PIX_CACHE.clear()
        if not self.settings_open and not self.typing():   # ne pas effacer une saisie
            self.render()
        return False

    def _tick(self):
        try:
            fpl_core.notify_due()
        except Exception:  # noqa: BLE001 - une notification ratée ne doit rien casser
            pass
        if not self.settings_open and not self.typing():
            self.render()
        return True

    def typing(self):
        e = self.id_entry
        return e is not None and e.get_mapped() and e.has_focus() and bool(e.get_text())

    def render(self):
        for c in self.card.get_children():
            self.card.remove(c)
        self.id_entry = None
        try:
            with open(STATE_FILE) as f:
                state = json.load(f)
        except (OSError, ValueError):
            state = None

        if not state or "xpts" not in state.get("view", {}) or state.get("season_over"):
            self.card.pack_start(lbl("FANTASY PL", "brand"), False, False, 0)
            if state and state.get("season_over"):
                msg = "SAISON TERMINÉE"
            elif self.updating or not self.auto_tried:
                msg = "CALCUL DE L'ÉQUIPE…"
            else:
                msg = "PAS DE DONNÉES"
            self.card.pack_start(lbl(msg, "title"), False, False, 6)
            if state and state.get("last_error"):
                self.card.pack_start(self.banner(state), False, False, 4)
            if not self.updating and not self.auto_tried:
                self.auto_tried = True      # une seule tentative auto, ensuite bouton
                self.run_update()
            self.card.show_all()
            self.resize(1, 1)
            return

        v = state["view"]
        self.card.pack_start(self.header(v), False, False, 0)
        banner = self.banner(state)
        if banner:
            self.card.pack_start(banner, False, False, 6)
        self.card.pack_start(self.tab_bar(), False, False, 10)
        if self.settings_open:
            content = self.settings_view(state)
        elif self.detail:
            content = self.player_card(self.detail, v)
        else:
            tab = self.ui.get("tab", "team")
            if tab == "matches":
                content = self.matches_view(state.get("matches", {}))
            elif tab == "table":
                content = self.table_view(state.get("table", []))
            elif tab == "diffs":
                content = self.diffs_view(state.get("differentials", []))
            elif tab == "perf":
                content = self.perf_view(state)
            elif tab == "managers":
                content = self.managers_view()
            else:
                content = self.team_tab(state, v)
        self.card.pack_start(self.scroller(content), False, False, 0)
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
        top = Gtk.Box(spacing=0)
        top.pack_end(self.refresh_button(), False, False, 0)
        gear = Gtk.Button(label="⚙")
        gear.get_style_context().add_class("refresh")
        gear.set_tooltip_text("Réglages")
        gear.connect("clicked", self.on_settings)
        top.pack_end(gear, False, False, 0)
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
        tips = {"team": "Équipe d'inspiration et plan de transferts",
                "matches": "Résultats et prochains matchs",
                "table": "Classement de Premier League",
                "diffs": "Différentiels : joueurs peu sélectionnés à forts xPts",
                "perf": "Suivi : points réels de l'équipe contre xPts prévus",
                "managers": "Voir l'équipe d'un autre manager FPL à partir de son ID"}
        overlay = self.detail is not None or self.settings_open
        for n, (key, text) in enumerate(TABS, 1):
            b = Gtk.Button(label=text)
            b.set_tooltip_text("%s  (Alt+%d)" % (tips[key], n))
            if key == current and not overlay:
                b.get_style_context().add_class("active")
            b.connect("clicked", self.on_tab, key)
            bar.pack_start(b, True, True, 0)
        return bar

    # ----------------------------------------------------------- clavier
    def on_key(self, _w, ev):
        """Alt+1…6 : onglets · Échap : retour · F5 ou Ctrl+R : mise à jour ·
        Ctrl+, : réglages. Tab / Maj+Tab parcourent les boutons."""
        ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
        alt = ev.state & Gdk.ModifierType.MOD1_MASK
        key = Gdk.keyval_name(ev.keyval) or ""
        if alt and key.isdigit() and 1 <= int(key) <= len(TABS):
            self.on_tab(None, TABS[int(key) - 1][0])
            return True
        if key == "Escape" and (self.detail is not None or self.settings_open):
            self.on_back()
            return True
        if key == "F5" or (ctrl and key.lower() == "r"):
            self.run_update()
            return True
        if ctrl and key == "comma":
            self.on_settings()
            return True
        return False

    # ----------------------------------------------------------- thème
    def apply_theme(self, cfg):
        """Taille du texte et contraste ; la largeur suit la taille du texte."""
        scale = cfg.get("text_scale", 100)
        self.width = int(WIDTH * scale / 100)
        self.css = load_css(self.get_screen(), scale, cfg.get("high_contrast", False),
                            previous=self.css)
        if getattr(self, "card", None) is not None:
            self.card.set_size_request(self.width, -1)

    def on_tab(self, _b, key):
        self.detail = None
        self.settings_open = False
        self.ui["tab"] = key
        save_ui(self.ui)
        self.render()

    def refresh_button(self):
        btn = Gtk.Button(label="⟳" if not self.updating else "…")
        btn.get_style_context().add_class("refresh")
        btn.set_tooltip_text("Mettre à jour maintenant")
        btn.connect("clicked", lambda *_: self.run_update())
        return btn

    # -------------------------------------------------- zone défilante
    def scroller(self, content):
        """Le contenu défile si le widget dépasse la hauteur de l'écran."""
        sw = Gtk.ScrolledWindow()
        sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sw.set_propagate_natural_height(True)
        sw.set_overlay_scrolling(True)
        mon = self.get_screen().get_display().get_primary_monitor()
        avail = mon.get_workarea().height if mon else 900
        sw.set_max_content_height(max(320, avail - 260))
        sw.add(content)
        return sw

    # ----------------------------------------------------- bannière
    def banner(self, state):
        """Signale une mise à jour en échec ou des données trop anciennes."""
        err = state.get("last_error")
        updated = state.get("updated")
        age = None
        if updated:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(updated)).total_seconds()
        hours = (state.get("config") or {}).get("update_hours", 2)
        stale = age is not None and age > (hours * 2 + 0.25) * 3600
        if not err and not stale:
            return None
        box = Gtk.Box(spacing=6)
        box.get_style_context().add_class("banner")
        if err:
            txt = "⚠ " + err["message"]
            if age is not None:
                txt += " · données d'il y a %s" % ago(age)
        else:
            box.get_style_context().add_class("warn")
            txt = "⚠ Données d'il y a %s : mise à jour en retard" % ago(age)
        msg = lbl(txt)
        msg.set_line_wrap(True)
        msg.set_max_width_chars(44)
        box.pack_start(msg, True, True, 0)
        btn = Gtk.Button(label="…" if self.updating else "RÉESSAYER")
        btn.connect("clicked", lambda *_: self.run_update())
        box.pack_end(btn, False, False, 0)
        if err:
            box.set_tooltip_text("Échec le %s\n%s" % (
                datetime.fromisoformat(err["time"]).astimezone().strftime("%d/%m %H:%M"),
                err["message"]))
        return box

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
        code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -1
        if code:
            fpl_core.log.warning("mise à jour lancée depuis le widget : code de sortie %d", code)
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
            x = min(max(pos["x"], geo.x), geo.x + geo.width - self.width - 40)
            y = min(max(pos["y"], geo.y), geo.y + geo.height - 200)
            self.move(x, y)
        except (OSError, ValueError, KeyError):
            self.move(geo.x + geo.width - self.width - 60, geo.y + 40)
