#!/usr/bin/env python3
"""Mise à jour de l'équipe virtuelle (lancé par le timer systemd ou le bouton ⟳).
En cas d'échec, les dernières données restent affichées et l'erreur est notée
pour que le widget la signale."""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fpl_core  # noqa: E402


def describe(exc):
    import requests
    if isinstance(exc, requests.ConnectionError):
        return "API FPL injoignable (pas de connexion ?)"
    if isinstance(exc, requests.Timeout):
        return "L'API FPL ne répond pas (délai dépassé)"
    if isinstance(exc, requests.HTTPError):
        code = exc.response.status_code if exc.response is not None else "?"
        if code == 503:
            return "API FPL en maintenance (mise à jour des données par FPL)"
        return "Erreur de l'API FPL (HTTP %s)" % code
    return "%s : %s" % (type(exc).__name__, exc)


def main():
    if "--reset" in sys.argv and os.path.exists(fpl_core.STATE_FILE):
        os.remove(fpl_core.STATE_FILE)
    try:
        state = fpl_core.update()
    except Exception as exc:  # noqa: BLE001 - toute erreur doit être signalée au widget
        fpl_core.record_error(describe(exc))
        traceback.print_exc()
        sys.exit(1)

    try:
        fpl_core.notify_due(state)
    except Exception:  # noqa: BLE001 - une notification ratée ne doit pas faire échouer
        traceback.print_exc()

    v = state.get("view")
    if not v or state.get("season_over"):
        print("Saison terminée, rien à faire.")
        return
    print("Saison %s · GW%d · deadline %s" % (state.get("season"), v["gw"], v["deadline"]))
    for p in v["xi"]:
        alert = p.get("price_alert")
        print("  %-3s %-16s %-4s %5.1f  xPts %4.1f %-1s %s" % (
            p["pos"], p["name"], p["team"], p["price"], p["xp"], p["role"],
            ("prix %s" % ("▼" if alert["dir"] == "down" else "▲")) if alert else ""))
    print("  banc :", ", ".join(p["name"] for p in v["bench"]))
    print("xPts de l'équipe (capitaine compris) : %.1f" % v["xpts"])
    for e in state.get("plan", []):
        if "out" in e:
            print("  GW%d : %s -> %s (+%.2f)" % (e["gw"], e["out_name"], e["in_name"], e["gain"]))
        else:
            print("  GW%d : aucun transfert" % e["gw"])
    for p in state.get("performance", []):
        print("  suivi GW%d : %d pts réels / %.1f prévus%s" % (
            p["gw"], p["actual"], p["predicted"], "" if p["final"] else " (provisoire)"))
    print("Valeur %.1f M · banque %.1f M" % (v["value"], v["bank"]))


if __name__ == "__main__":
    main()
