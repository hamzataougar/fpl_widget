#!/usr/bin/env python3
"""Mise à jour de l'équipe virtuelle (lancé par le timer systemd ou le bouton ↻)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fpl_core  # noqa: E402


def main():
    if "--reset" in sys.argv and os.path.exists(fpl_core.STATE_FILE):
        os.remove(fpl_core.STATE_FILE)
    state = fpl_core.update()
    v = state.get("view")
    if not v:
        print("Saison terminée, rien à faire.")
        return
    print("GW%d · deadline %s" % (v["gw"], v["deadline"]))
    for p in v["xi"]:
        print("  %-3s %-16s %-4s %5.1f  xPts %4.1f %s" % (
            p["pos"], p["name"], p["team"], p["price"], p["xp"], p["role"]))
    print("  banc :", ", ".join(p["name"] for p in v["bench"]))
    print("xPts de l'équipe (capitaine compris) : %.1f" % v["xpts"])
    for e in state.get("plan", []):
        if "out" in e:
            print("  GW%d : %s -> %s (+%.2f)" % (e["gw"], e["out_name"], e["in_name"], e["gain"]))
        else:
            print("  GW%d : aucun transfert" % e["gw"])
    print("Valeur %.1f M · banque %.1f M" % (v["value"], v["bank"]))


if __name__ == "__main__":
    main()
