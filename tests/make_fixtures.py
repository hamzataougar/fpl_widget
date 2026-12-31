#!/usr/bin/env python3
"""Enregistre de vraies réponses de l'API FPL pour les tests hors ligne.

    python3 tests/make_fixtures.py [ENTRY_ID]

Écrit tests/fixtures/api.json.gz : bootstrap-static, fixtures, journées « live »
récentes et l'équipe publique d'un manager (ID 1 par défaut). Pour garder un
fichier léger, seuls ~8 joueurs par club sont conservés, plus ceux du manager.
À relancer quand l'API change de format ou en début de saison.
"""
import gzip
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fpl_core  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "api.json.gz")
PER_CLUB_TOP, PER_CLUB_CHEAP = 6, 2


def main():
    entry_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    bs = fpl_core.fetch("bootstrap-static/")
    fixtures = fpl_core.fetch("fixtures/")
    info = fpl_core.fetch("entry/%d/" % entry_id)
    # Données publiques, mais inutile de publier l'identité du manager dans le dépôt
    info.update({"name": "Équipe Test", "player_first_name": "Manager",
                 "player_last_name": "Test", "player_region_name": "Testland"})
    for k in ("leagues", "player_region_iso_code_short", "player_region_iso_code_long"):
        info.pop(k, None)
    gw = info["current_event"]
    picks = fpl_core.fetch("entry/%d/event/%d/picks/" % (entry_id, gw))

    keep = {p["element"] for p in picks["picks"]}
    by_team = {}
    for p in bs["elements"]:
        by_team.setdefault(p["team"], []).append(p)
    for team, players in by_team.items():
        played = [p for p in players if p["minutes"] > 0]
        for pos in (1, 2, 3, 4):              # au moins deux joueurs par poste et par club
            keep.update(p["id"] for p in sorted(
                (p for p in played if p["element_type"] == pos),
                key=lambda p: -p["total_points"])[:2])
        best = sorted(played, key=lambda p: -p["total_points"])
        keep.update(p["id"] for p in best[:PER_CLUB_TOP])
        keep.update(p["id"] for p in sorted(played, key=lambda p: p["now_cost"])[:PER_CLUB_CHEAP])
    bs["elements"] = [p for p in bs["elements"] if p["id"] in keep]
    for k in ("element_stats", "chips", "phases", "total_players_details"):
        bs.pop(k, None)

    finished = [e["id"] for e in bs["events"] if e["finished"]][-fpl_core.RECENT_GWS:]
    live = {}
    for g in sorted(set(finished) | {gw}):
        raw = fpl_core.fetch("event/%d/live/" % g)
        live[str(g)] = {"elements": [
            {"id": e["id"], "stats": e["stats"]} for e in raw["elements"] if e["id"] in keep]}

    data = {
        "bootstrap-static/": bs,
        "fixtures/": fixtures,
        "entry/%d/" % entry_id: info,
        "entry/%d/event/%d/picks/" % (entry_id, gw): picks,
    }
    for g, raw in live.items():
        data["event/%s/live/" % g] = raw
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print("%s : %d joueurs, journées live %s, manager %d (GW%d) · %d Ko" % (
        OUT, len(bs["elements"]), ", ".join(sorted(live, key=int)), entry_id, gw,
        os.path.getsize(OUT) // 1024))


if __name__ == "__main__":
    main()
