#!/usr/bin/env python3
"""Widget de bureau GTK3 : équipe FPL d'inspiration (point d'entrée).

L'interface vit dans le paquet fplw/ : fenêtre (window.py), composants dessinés
(drawing.py), un module par onglet (views/) et la feuille de style (style.css).
"""
import os
import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fpl_core  # noqa: E402
from fplw.window import FplWidget  # noqa: E402


def session_bus_available():
    """Le bus D-Bus de session peut être absent ou bloqué (ex. Docker + AppArmor)."""
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None)
        return True
    except GLib.Error:
        return False


class FplApp(Gtk.Application):
    """Instance unique : relancer l'app ramène le widget au premier plan.
    Sans bus D-Bus de session, l'unicité est impossible : l'app tourne alors seule."""

    def __init__(self):
        flags = Gio.ApplicationFlags.FLAGS_NONE
        if not session_bus_available():
            flags = Gio.ApplicationFlags.NON_UNIQUE
        super().__init__(application_id="net.fplwidget.Widget", flags=flags)
        self.win = None

    def do_activate(self):
        if self.win is None:
            self.win = FplWidget(self)
            self.win.show_all()
        self.win.bring_to_front()


def log_uncaught(kind, value, tb):
    """Les exceptions des rappels GTK n'arrêtent pas le widget : on les journalise."""
    fpl_core.log.error("exception non gérée", exc_info=(kind, value, tb))
    sys.__excepthook__(kind, value, tb)


def main():
    fpl_core.setup_logging("widget")
    sys.excepthook = log_uncaught
    fpl_core.log.info("démarrage du widget %s", fpl_core.__version__)
    # Nom de classe de la fenêtre = StartupWMClass du raccourci : GNOME relie
    # ainsi la fenêtre à l'icône du dock (comme pour le Terminal)
    GLib.set_prgname("fpl-widget")
    Gdk.set_program_class("fpl-widget")
    GLib.set_application_name("FPL Widget")
    app = FplApp()
    # Arrêt propre sur SIGTERM/SIGINT (indispensable en PID 1 dans un conteneur)
    for sig in (signal.SIGTERM, signal.SIGINT):
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, sig, lambda *_: (app.quit(), False)[1])
    app.run(sys.argv)


if __name__ == "__main__":
    main()
