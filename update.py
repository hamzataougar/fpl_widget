#!/usr/bin/env python3
"""Mise à jour de l'équipe virtuelle (lancé par le timer systemd ou le bouton ⟳).
En cas d'échec, les dernières données restent affichées et l'erreur est notée
pour que le widget la signale."""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fpl_core  # noqa: E402


def describe(exc):
    import requests
    if isinstance(exc, fpl_core.ApiChanged):
        return str(exc) + " : une mise à jour du widget est sans doute nécessaire"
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


def load_entry(entry_id):
    """update.py --entry ID : charge l'équipe d'un manager pour l'onglet Managers.
    Écrit entries/ID.json (ou une erreur dans ce même fichier)."""
    log = fpl_core.log
    try:
        fpl_core.apply_config(fpl_core.load_config())
        # données de la dernière mise à jour si elles ont moins de 2 h
        view = fpl_core.fetch_entry_view(fpl_core.Data(max_age=2 * 3600), entry_id)
    except fpl_core.EntryNotFound as exc:
        log.info("équipe %d : %s", entry_id, exc)
        fpl_core.save_entry({"id": entry_id, "error": str(exc)})
        print(exc)
        sys.exit(2)
    except Exception as exc:  # noqa: BLE001 - l'erreur est affichée dans le widget
        # Panne réseau : on garde la dernière équipe connue, avec l'erreur en plus
        old = fpl_core.load_entry(entry_id) or {}
        base = old if old.get("name") else {"id": entry_id}
        fpl_core.save_entry(dict(base, error=describe(exc)))
        log.exception("équipe %d : %s", entry_id, describe(exc))
        traceback.print_exc()
        sys.exit(1)
    fpl_core.save_entry(view)
    log.info("équipe %d chargée : %s, GW%d %s pts", entry_id, view["name"], view["gw"],
             view["gw_points"])
    print("%s (%s) · GW%d : %s pts · total %s pts · rang %s" % (
        view["name"], view["manager"], view["gw"], view["gw_points"],
        view["overall_points"], view["overall_rank"]))
    t = view.get("suggestion")
    if t:
        print("Transfert conseillé : %s -> %s (+%.2f)" % (t["out_name"], t["in_name"], t["gain"]))
    print("xPts GW%s : %s · capitaine conseillé : %s" % (
        view.get("next_gw"), view.get("next_xpts"), view.get("next_captain")))


def summary(state, seconds):
    v = state.get("view")
    if not v or state.get("season_over"):
        fpl_core.log.info("mise à jour OK (saison terminée) en %.1f s", seconds)
        return
    nxt = (state.get("plan") or [{}])[0]
    move = ("%s -> %s" % (nxt["out_name"], nxt["in_name"])) if "out" in nxt else "aucun"
    fpl_core.log.info("mise à jour OK en %.1f s · GW%d · %.1f xPts · transfert : %s",
                      seconds, v["gw"], v["xpts"], move)


def show_calibration():
    """update.py --calibration : précision du modèle sur les journées terminées."""
    fpl_core.apply_config(fpl_core.load_config())
    cal = fpl_core.calibration(fpl_core.Data(max_age=2 * 3600))
    if not cal:
        print("Pas encore de journée terminée avec des prédictions enregistrées.\n"
              "Les xPts de tous les joueurs sont notés à chaque mise à jour avant la\n"
              "deadline ; la mesure sera disponible après la prochaine journée.")
        return
    print("Précision sur %d journée(s) (%s), %d performances de joueurs :" % (
        len(cal["gws"]), ", ".join("GW%d" % g for g in cal["gws"]), cal["n"]))
    print("  écart moyen par joueur : modèle %.2f pts · forme seule %.2f pts" % (
        cal["mae_model"], cal["mae_form"]))
    print("  biais (prévu − réel)   : " + " · ".join(
        "%s %+.2f" % kv for kv in cal["bias"].items()))
    mix = round(cal["best_mix"] * 100)
    print("  meilleur mélange       : %d %% xPts + %d %% forme (100 %% = modèle actuel "
          "déjà optimal)" % (mix, 100 - mix))
    print("\n  GW   joueurs  écart modèle  écart forme  top 20 modèle  top 20 forme")
    for g in cal["per_gw"]:
        print("  %-4d %7d  %12.2f  %11.2f  %13.2f  %12.2f" % (
            g["gw"], g["n"], g["mae_model"], g["mae_form"], g["top_model"], g["top_form"]))


def main():
    if "--version" in sys.argv:
        print("FPL Widget %s" % fpl_core.__version__)
        return
    log = fpl_core.setup_logging("update")
    if "--calibration" in sys.argv:
        show_calibration()
        return
    if "--entry" in sys.argv:
        i = sys.argv.index("--entry")
        if i + 1 >= len(sys.argv) or not sys.argv[i + 1].isdigit():
            print("usage : update.py --entry ID")
            sys.exit(64)
        load_entry(int(sys.argv[i + 1]))
        return
    if "--reset" in sys.argv and os.path.exists(fpl_core.STATE_FILE):
        os.remove(fpl_core.STATE_FILE)
    start = time.time()
    try:
        state = fpl_core.update()
    except Exception as exc:  # noqa: BLE001 - toute erreur doit être signalée au widget
        fpl_core.record_error(describe(exc))
        log.exception("trace de l'erreur")
        traceback.print_exc()
        sys.exit(1)
    summary(state, time.time() - start)

    try:
        fpl_core.notify_due(state)
    except Exception:  # noqa: BLE001 - une notification ratée ne doit pas faire échouer
        log.exception("notifications")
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
