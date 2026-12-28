#!/usr/bin/env python3
"""Service de mise à jour pour Docker (remplace le timer systemd).

- lance update.py tout de suite, puis toutes les `update_hours` heures
  (relu à chaque minute dans les réglages : un changement est pris en compte sans
  redémarrer le conteneur) ;
- vérifie chaque minute si une alerte est due (deadline, prix), même si le widget
  n'est pas ouvert.

  python3 docker/updater.py           boucle de service
  python3 docker/updater.py --check   healthcheck : 0 si les données sont fraîches
"""
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import fpl_core  # noqa: E402


def log(msg):
    print("%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)


def check():
    """Sain si la dernière mise à jour réussie date de moins de 3 intervalles."""
    state = fpl_core.load_state() or {}
    if not state.get("updated"):
        return 1
    age = (datetime.now(timezone.utc)
           - datetime.fromisoformat(state["updated"])).total_seconds()
    hours = fpl_core.load_config()["update_hours"]
    return 0 if age < 3 * hours * 3600 + 600 else 1


def run_update():
    log("mise à jour…")
    r = subprocess.run([sys.executable, os.path.join(APP, "update.py")],
                       capture_output=True, text=True)
    if r.returncode == 0:
        log("mise à jour OK")
    else:
        log("échec de la mise à jour (code %d) : %s" % (r.returncode, r.stderr.strip()[-300:]))
    return r.returncode == 0


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    last_run = 0.0
    while True:
        hours = fpl_core.load_config()["update_hours"]
        if time.time() - last_run >= hours * 3600:
            run_update()
            last_run = time.time()
        else:
            try:
                fpl_core.notify_due()
            except Exception as exc:  # noqa: BLE001 - une alerte ratée ne doit pas arrêter le service
                log("alerte non envoyée : %s" % exc)
        time.sleep(60)


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(check())
    main()
