"""Panneau des réglages."""
from gi.repository import Gtk

import fpl_core
from ..common import lbl


class SettingsView:
    def on_settings(self, *_):
        self.settings_open = not self.settings_open
        self.detail = None
        self.render()

    def settings_view(self, state):
        cfg = fpl_core.load_config()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        box.get_style_context().add_class("settings")
        nav = Gtk.Box()
        nav.pack_start(lbl("RÉGLAGES", "section"), False, False, 0)
        box.pack_start(nav, False, False, 0)
        g = Gtk.Grid(column_spacing=12, row_spacing=12)
        row = [0]

        def add(title, hint, control):
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            t.pack_start(lbl(title, "set-k"), False, False, 0)
            h = lbl(hint, "set-h")
            h.set_line_wrap(True)
            h.set_max_width_chars(34)
            t.pack_start(h, False, False, 0)
            t.set_hexpand(True)
            control.set_valign(Gtk.Align.CENTER)
            control.set_halign(Gtk.Align.END)
            g.attach(t, 0, row[0], 1, 1)
            g.attach(control, 1, row[0], 1, 1)
            row[0] += 1

        horizon = Gtk.SpinButton.new_with_range(3, 8, 1)
        horizon.set_value(cfg["horizon"])
        add("Journées anticipées", "Plus long : moins de transferts, mais moins réactif "
            "aux blessures", horizon)
        diff = Gtk.SpinButton.new_with_range(1, 20, 0.5)
        diff.set_digits(1)
        diff.set_value(cfg["diff_max_ownership"])
        add("Seuil des différentiels (%)", "Joueurs sélectionnés par moins de ce "
            "pourcentage de managers", diff)
        freq = Gtk.ComboBoxText()
        for hrs in fpl_core.UPDATE_HOURS_CHOICES:
            freq.append(str(hrs), "toutes les %d h" % hrs)
        freq.set_active_id(str(cfg["update_hours"]))
        add("Mise à jour automatique", "Blessures, prix, résultats et classement", freq)
        notif = Gtk.Switch()
        notif.set_active(cfg["notifications"])
        add("Alerte avant la deadline", "Notification avec le transfert conseillé "
            "et le capitaine", notif)
        before = Gtk.SpinButton.new_with_range(1, 24, 1)
        before.set_value(cfg["notify_hours"])
        add("Prévenir combien d'heures avant", "Entre 1 et 24 h", before)
        price = Gtk.Switch()
        price.set_active(cfg["price_alerts"])
        add("Alertes de prix", "Baisse probable cette nuit d'un joueur de l'équipe", price)
        size = Gtk.ComboBoxText()
        for pct, name in zip(fpl_core.TEXT_SCALES, ("normale", "grande", "très grande")):
            size.append(str(pct), "%s (%d %%)" % (name, pct))
        size.set_active_id(str(cfg["text_scale"]))
        add("Taille du texte", "Le widget s'élargit en proportion", size)
        contrast = Gtk.Switch()
        contrast.set_active(cfg["high_contrast"])
        add("Contraste renforcé", "Textes secondaires plus clairs", contrast)
        box.pack_start(g, False, False, 4)

        def save(*_):
            new = dict(cfg, horizon=int(horizon.get_value()),
                       diff_max_ownership=round(diff.get_value(), 1),
                       update_hours=int(freq.get_active_id() or cfg["update_hours"]),
                       notifications=notif.get_active(), notify_hours=int(before.get_value()),
                       price_alerts=price.get_active(),
                       text_scale=int(size.get_active_id() or cfg["text_scale"]),
                       high_contrast=contrast.get_active())
            fpl_core.save_config(new)
            if (new["text_scale"], new["high_contrast"]) != (cfg["text_scale"],
                                                             cfg["high_contrast"]):
                self.apply_theme(new)
            if new["update_hours"] != cfg["update_hours"]:
                fpl_core.write_timer(new["update_hours"])
            self.settings_open = False
            self.run_update()

        def test(*_):
            fpl_core.send_notification("FPL Widget", "Les notifications fonctionnent ✓")

        btns = Gtk.Box(spacing=6)
        t = Gtk.Button(label="TESTER UNE NOTIFICATION")
        t.get_style_context().add_class("btn-ghost")
        t.connect("clicked", test)
        btns.pack_start(t, False, False, 0)
        ok = Gtk.Button(label="ENREGISTRER")
        ok.get_style_context().add_class("btn-primary")
        ok.connect("clicked", save)
        btns.pack_end(ok, False, False, 0)
        cancel = Gtk.Button(label="ANNULER")
        cancel.get_style_context().add_class("btn-ghost")
        cancel.connect("clicked", self.on_back)
        btns.pack_end(cancel, False, False, 0)
        box.pack_start(btns, False, False, 8)
        box.pack_start(lbl("FPL Widget %s · réglages enregistrés dans "
                           "~/.config/fpl-widget/config.json" % fpl_core.__version__,
                           "legend"), False, False, 0)
        box.pack_start(lbl("Journal : ~/.local/share/fpl-widget/logs/ (update.log, widget.log)",
                           "legend"), False, False, 0)
        box.pack_start(lbl("Clavier : Alt+1…6 onglets · Échap retour · F5 mise à jour · "
                           "Ctrl+, réglages", "legend"), False, False, 0)
        return box
