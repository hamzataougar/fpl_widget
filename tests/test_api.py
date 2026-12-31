"""Tests sur de vraies réponses de l'API FPL enregistrées (aucun accès réseau).

Les réponses sont dans tests/fixtures/api.json.gz ; pour les renouveler :
python3 tests/make_fixtures.py
"""
import json
import os
import shutil
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fpl_core as core  # noqa: E402
from fake_api import OfflineAPI, responses  # noqa: E402

ENTRY = 1


def entry_gw():
    return responses()["entry/%d/" % ENTRY]["current_event"]


class ApiTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = OfflineAPI().__enter__()
        cls.data = core.Data()

    @classmethod
    def tearDownClass(cls):
        cls.api.__exit__(None, None, None)


class TestData(ApiTestCase):
    def test_season_and_gameweeks(self):
        d = self.data
        self.assertRegex(d.season, r"^\d{4}-\d{2}$")
        self.assertIsNotNone(d.next_gw)
        self.assertEqual(d.gws[0], d.next_gw)
        self.assertEqual(len(d.gws), core.EXTRA_GWS)

    def test_every_player_has_xp_for_each_gameweek(self):
        for pid, xs in self.data.xp.items():
            self.assertEqual(len(xs), len(self.data.gws), pid)
            for x in xs:
                self.assertGreater(x, -2.0, pid)      # les cartons peuvent coûter un peu
                self.assertLess(x, 30.0, pid)

    def test_breakdown_matches_xp(self):
        """Le détail affiché dans la fiche joueur reconstitue bien les xPts."""
        checked = 0
        for pid, detail in self.data.breakdown.items():
            if detail:
                # le détail omet les lignes sous 0,05 (11 lignes au plus) et arrondit
                self.assertAlmostEqual(sum(detail.values()), self.data.xp[pid][0], delta=0.6)
                checked += 1
        self.assertGreater(checked, 50)

    def test_unavailable_player_scores_zero_now(self):
        out = [p for p in self.data.players.values()
               if p["status"] in ("i", "u", "n") and p["chance_of_playing_next_round"] in (0, None)]
        for p in out:
            self.assertEqual(self.data.xp[p["id"]][0], 0.0, p["web_name"])

    def test_strong_attackers_beat_backup_goalkeepers(self):
        d = self.data
        fwd = max((p for p in d.players.values() if p["element_type"] == 4),
                  key=lambda p: p["total_points"])
        gk_backup = min((p for p in d.players.values() if p["element_type"] == 1),
                        key=lambda p: p["minutes"])
        self.assertGreater(sum(d.xp[fwd["id"]]), sum(d.xp[gk_backup["id"]]))


class TestSquad(ApiTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.squad = core.build_squad(cls.data)

    def test_squad_follows_fpl_rules(self):
        d, s = self.data, self.squad
        self.assertEqual(len(set(s)), 15)
        shape = {k: sum(d.players[i]["element_type"] == k for i in s) for k in (1, 2, 3, 4)}
        self.assertEqual(shape, core.SQUAD_SHAPE)
        self.assertLessEqual(core.squad_cost(s, d), d.budget)
        self.assertTrue(core.club_ok(s, d))

    def test_best_xi_is_a_valid_formation(self):
        xi, bench = core.best_xi(self.squad, self.data)
        self.assertEqual(len(xi), 11)
        self.assertEqual(len(bench), 4)
        pos = [self.data.players[i]["element_type"] for i in xi]
        self.assertEqual(pos.count(1), 1)
        self.assertGreaterEqual(pos.count(2), 3)
        self.assertGreaterEqual(pos.count(3), 2)
        self.assertGreaterEqual(pos.count(4), 1)

    def test_transfer_keeps_budget_position_and_clubs(self):
        # équipe réelle d'un manager : contrairement à l'équipe optimisée, elle a
        # toujours un transfert rentable à proposer
        d = self.data
        picks = responses()["entry/%d/event/%d/picks/" % (ENTRY, entry_gw())]
        squad = [p["element"] for p in picks["picks"]]
        bank = picks["entry_history"]["bank"]
        t = core.best_transfer(squad, {}, bank, d)
        self.assertIsNotNone(t)
        self.assertEqual(d.players[t["out"]]["element_type"], d.players[t["in"]]["element_type"])
        self.assertGreaterEqual(t["bank_after"], 0)
        new = [t["in"] if i == t["out"] else i for i in squad]
        self.assertTrue(core.club_ok(new, d))
        self.assertGreater(t["gain"], 0)

    def test_plan_has_one_entry_per_gameweek(self):
        plan = core.plan_transfers(self.squad, {}, 0, self.data)
        self.assertEqual([e["gw"] for e in plan], self.data.gws[:core.PLAN_STEPS])


class TestEntry(ApiTestCase):
    def test_entry_view(self):
        v = core.fetch_entry_view(self.data, ENTRY)
        self.assertEqual(v["name"], "Équipe Test")
        self.assertEqual(v["gw"], entry_gw())
        self.assertEqual(len(v["xi"]), 11)
        self.assertEqual(len(v["bench"]), 4)
        self.assertEqual(sum(p["role"] == "C" for p in v["xi"] + v["bench"]), 1)

    def test_entry_points_match_official_total(self):
        """Points recalculés (auto-subs, capitaine) = total officiel de la journée."""
        v = core.fetch_entry_view(self.data, ENTRY)
        if v["chip"] == core.CHIPS.get("bboost"):
            self.skipTest("Bench Boost : le banc compte aussi")
        live = responses()["event/%d/live/" % v["gw"]]["elements"]
        missing = {p["id"] for p in v["xi"]} - {e["id"] for e in live}
        if missing:
            self.skipTest("joueurs absents des données enregistrées")
        self.assertEqual(sum(p["gw_points"] for p in v["xi"]), v["gw_points"])

    def test_entry_suggestion_is_affordable(self):
        v = core.fetch_entry_view(self.data, ENTRY)
        t = v.get("suggestion")
        if t:
            budget = v["bank"] + self.data.players[t["out"]]["now_cost"] / 10
            self.assertLessEqual(t["in_price"], budget)

    def test_unknown_entry_raises(self):
        with self.assertRaises(core.EntryNotFound):
            core.fetch_entry_view(self.data, 999999999)

    def test_saved_entries_roundtrip(self):
        v = core.fetch_entry_view(self.data, ENTRY)
        core.save_entry(v)
        self.assertEqual(core.load_entry(ENTRY)["name"], v["name"])
        self.assertIsNone(core.load_entry(424242))


class TestSchema(unittest.TestCase):
    def test_recorded_responses_pass(self):
        core.check_schema("bootstrap-static/", responses()["bootstrap-static/"])
        core.check_schema("fixtures/", responses()["fixtures/"])

    def test_missing_player_field_is_reported(self):
        bs = json.loads(json.dumps(responses()["bootstrap-static/"]))
        del bs["elements"][0]["expected_goals_per_90"]
        with self.assertRaises(core.ApiChanged) as ctx:
            core.check_schema("bootstrap-static/", bs)
        self.assertIn("elements.expected_goals_per_90", str(ctx.exception))

    def test_missing_scoring_rule_is_reported(self):
        bs = json.loads(json.dumps(responses()["bootstrap-static/"]))
        del bs["game_config"]["scoring"]["saves"]
        with self.assertRaisesRegex(core.ApiChanged, "scoring.saves"):
            core.check_schema("bootstrap-static/", bs)

    def test_renamed_fixture_field_is_reported(self):
        fx = json.loads(json.dumps(responses()["fixtures/"]))
        fx[0]["home_team"] = fx[0].pop("team_h")
        with self.assertRaisesRegex(core.ApiChanged, "team_h"):
            core.check_schema("fixtures/", fx)

    def test_update_reports_api_change_clearly(self):
        import update
        msg = update.describe(core.ApiChanged("L'API FPL a changé de format (x manquant)"))
        self.assertIn("API FPL a changé", msg)


class TestApiCache(unittest.TestCase):
    def test_recent_copy_is_reused(self):
        with OfflineAPI():
            core.fetch_cached("bootstrap-static/", 0)
            self.assertEqual(core.fetch.call_count, 1)
            core.fetch_cached("bootstrap-static/", 3600)       # copie récente
            self.assertEqual(core.fetch.call_count, 1)
            core.fetch_cached("bootstrap-static/", 0)           # mise à jour : toujours frais
            self.assertEqual(core.fetch.call_count, 2)

    def test_old_copy_is_refreshed(self):
        with OfflineAPI():
            core.fetch_cached("fixtures/", 0)
            path = os.path.join(core.API_CACHE_DIR, "fixtures.json")
            os.utime(path, (time.time() - 7200, time.time() - 7200))
            core.fetch_cached("fixtures/", 3600)
            self.assertEqual(core.fetch.call_count, 2)


class TestCalibration(ApiTestCase):
    def setUp(self):
        shutil.rmtree(core.PRED_DIR, ignore_errors=True)

    def test_no_finished_prediction_yet(self):
        core.record_predictions(self.data)          # journée à venir : pas encore jouée
        self.assertIsNone(core.calibration(self.data))

    def test_compares_predictions_with_real_points(self):
        core.record_predictions(self.data)
        d = os.path.join(core.PRED_DIR, self.data.season)
        src = os.path.join(d, "gw%d.json" % self.data.next_gw)
        with open(src) as f:
            rec = json.load(f)
        # on fait comme si ces prédictions dataient d'une journée terminée enregistrée
        gw = max(g for g in self.data.recent_gws)
        rec["gw"] = gw
        with open(os.path.join(d, "gw%d.json" % gw), "w") as f:
            json.dump(rec, f)
        cal = core.calibration(self.data)
        self.assertEqual(cal["gws"], [gw])
        self.assertGreater(cal["n"], 50)
        self.assertGreater(cal["mae_model"], 0)
        self.assertGreater(cal["mae_form"], 0)
        self.assertEqual(set(cal["bias"]), {"GK", "DEF", "MID", "FWD"})
        self.assertTrue(0 <= cal["best_mix"] <= 1)


class TestUpdate(unittest.TestCase):
    def test_full_update_offline(self):
        with OfflineAPI():
            state = core.update()
            self.assertEqual(len(state["squad"]), 15)
            self.assertEqual(len(state["view"]["xi"]), 11)
            self.assertEqual(state["plan"][0]["gw"], state["view"]["gw"])
            self.assertTrue(state["matches"])
            self.assertEqual(len(state["table"]), 20)
            self.assertNotIn("last_error", state)
            self.assertIn("calibration", state)
            self.assertTrue(os.listdir(os.path.join(core.PRED_DIR, state["season"])))
            # une deuxième mise à jour garde la même équipe (pas de reconstruction)
            again = core.update()
            self.assertEqual(sorted(again["squad"]), sorted(state["squad"]))


if __name__ == "__main__":
    unittest.main()
