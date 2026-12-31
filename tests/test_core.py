"""Tests du moteur (sans réseau) : python3 -m unittest discover -s tests"""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import fpl_core as core  # noqa: E402


class TempDirs(unittest.TestCase):
    """Redirige tous les fichiers du widget vers un dossier temporaire."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.patches = [mock.patch.multiple(
            core, DATA_DIR=d, STATE_FILE=os.path.join(d, "state.json"),
            NOTIFY_FILE=os.path.join(d, "notified.json"), CONFIG_DIR=d,
            CONFIG_FILE=os.path.join(d, "config.json"))]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()


class StubData:
    def __init__(self, season="2026-27", players=(1, 2, 3)):
        self.season = season
        self.players = {i: {} for i in players}


class TestSeasonGuard(TempDirs):
    def _save(self, state):
        core.save_state(state)
        return core.load_state()

    def test_new_season_resets_and_archives(self):
        state = self._save({"season": "2025-26", "squad": [1, 2]})
        self.assertIsNone(core._season_guard(state, StubData("2026-27")))
        self.assertTrue(os.path.exists(os.path.join(core.DATA_DIR, "state-2025-26.json")))

    def test_unknown_player_resets(self):
        state = self._save({"season": "2026-27", "squad": [1, 99]})
        self.assertIsNone(core._season_guard(state, StubData("2026-27")))

    def test_same_season_kept(self):
        state = self._save({"season": "2026-27", "squad": [1, 2]})
        self.assertIs(core._season_guard(state, StubData("2026-27")), state)

    def test_legacy_state_adopts_current_season(self):
        state = self._save({"squad": [1, 2]})
        kept = core._season_guard(state, StubData("2026-27"))
        self.assertEqual(kept["season"], "2026-27")


class TestGwPoints(unittest.TestCase):
    # 1 GK, 3 DEF, 4 MID, 3 FWD + banc : GK2, DEF, MID, FWD
    POS = {1: 1, 2: 2, 3: 2, 4: 2, 5: 3, 6: 3, 7: 3, 8: 3, 9: 4, 10: 4, 11: 4,
           12: 1, 13: 2, 14: 3, 15: 4}

    def snap(self, captain=9, vice=5):
        return {"xi": list(range(1, 12)), "bench": [12, 13, 14, 15],
                "captain": captain, "vice": vice,
                "pos": {str(k): v for k, v in self.POS.items()}}

    def live(self, zero=(), pts=2):
        return {i: {"minutes": 0 if i in zero else 90, "total_points": 0 if i in zero else pts}
                for i in range(1, 16)}

    def test_everyone_plays_captain_doubles(self):
        total, _xi, cap = core.gw_points(self.snap(), self.live())
        self.assertEqual((total, cap), (11 * 2 + 2, 9))

    def test_defender_out_keeps_formation(self):
        # DEF 2 absent : il ne reste que 2 DEF, seul le DEF du banc (13) peut entrer
        total, xi, _ = core.gw_points(self.snap(), self.live(zero=(2,)))
        self.assertIn(13, xi)
        self.assertNotIn(14, xi)
        self.assertEqual(total, 11 * 2 + 2)

    def test_goalkeeper_only_for_goalkeeper(self):
        _t, xi, _ = core.gw_points(self.snap(), self.live(zero=(1,)))
        self.assertIn(12, xi)

    def test_captain_absent_vice_doubles(self):
        live = self.live(zero=(9,))
        live[5]["total_points"] = 10
        total, _xi, cap = core.gw_points(self.snap(), live)
        self.assertEqual(cap, 5)
        # 9 remplacé par 15 (FWD) : 10 titulaires à 2 + vice 10 doublé
        self.assertEqual(total, 9 * 2 + 10 + 2 + 10)


class TestErrorsAndConfig(TempDirs):
    def test_record_error_keeps_data(self):
        core.save_state({"view": {"gw": 17}, "updated": "x"})
        core.record_error("API FPL injoignable")
        s = core.load_state()
        self.assertEqual(s["view"], {"gw": 17})
        self.assertEqual(s["last_error"]["message"], "API FPL injoignable")

    def test_config_is_clamped(self):
        core.save_config({"horizon": 50, "update_hours": 5, "notify_hours": 0,
                          "diff_max_ownership": 99})
        cfg = core.load_config()
        self.assertEqual(cfg["horizon"], 8)
        self.assertEqual(cfg["update_hours"], 2)      # 5 h n'est pas proposé
        self.assertEqual(cfg["notify_hours"], 1)
        self.assertEqual(cfg["diff_max_ownership"], 30)

    def test_apply_config_weights(self):
        core.apply_config(dict(core.DEFAULT_CONFIG, horizon=8))
        self.assertEqual(len(core.GW_WEIGHTS), 8)
        self.assertEqual(core.GW_WEIGHTS[-1], 0.3)
        core.apply_config(core.DEFAULT_CONFIG)


class TestNotifications(TempDirs):
    def state(self, hours_left, price_alert=None):
        dl = (datetime.now(timezone.utc) + timedelta(hours=hours_left)).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
        p = {"id": 7, "name": "Haaland", "team": "MCI", "price": 15.9, "role": "C",
             "price_alert": price_alert}
        return {"season": "2026-27", "pending": None,
                "view": {"gw": 17, "deadline": dl, "xi": [p], "bench": []}}

    def test_deadline_sent_once(self):
        with mock.patch.object(core, "send_notification", return_value=True) as send:
            core.notify_due(self.state(1.5), core.DEFAULT_CONFIG)
            core.notify_due(self.state(1.4), core.DEFAULT_CONFIG)
        self.assertEqual(send.call_count, 1)
        self.assertIn("Capitaine : Haaland", send.call_args[0][1])

    def test_no_deadline_alert_too_early(self):
        with mock.patch.object(core, "send_notification", return_value=True) as send:
            core.notify_due(self.state(10), core.DEFAULT_CONFIG)
        send.assert_not_called()

    def test_price_fall_tonight(self):
        alert = {"dir": "down", "offset": 0, "date": "2026-12-26T00:00:00Z", "pct": -97}
        with mock.patch.object(core, "send_notification", return_value=True) as send:
            core.notify_due(self.state(30, alert), core.DEFAULT_CONFIG)
        self.assertEqual(send.call_count, 1)
        self.assertIn("15.9 M → 15.8 M", send.call_args[0][1])


class TestPriceAlert(unittest.TestCase):
    def test_projection_crossing_minus_100(self):
        d = core.Data.__new__(core.Data)
        d.price_deadlines = ["d0", "d1", "d2"]
        p = {"price_change_percent": "-80",
             "price_change_projections": [{"offset": 0, "projected_percent": "-90"},
                                          {"offset": 1, "projected_percent": "-104"}]}
        self.assertEqual(core.Data.price_alert(d, p),
                         {"dir": "down", "offset": 1, "date": "d1", "pct": -80.0})
        p["price_change_projections"] = [{"offset": 0, "projected_percent": "50"}]
        self.assertIsNone(core.Data.price_alert(d, p))


class TestForcedTransfer(unittest.TestCase):
    """Un joueur indisponible n'est remplacé que si le remplaçant rapporte quelque chose."""

    def data(self, xp_in):
        d = core.Data.__new__(core.Data)
        shape = [1, 1] + [2] * 5 + [3] * 5 + [4] * 3
        d.players = {i: {"id": i, "element_type": pos, "team": i, "now_cost": 50,
                         "can_select": True, "status": "a", "web_name": str(i), "code": i}
                     for i, pos in enumerate(shape, 1)}
        d.players[99] = {"id": 99, "element_type": 1, "team": 99, "now_cost": 40,
                         "can_select": True, "status": "a", "web_name": "99", "code": 99}
        d.gws = [1, 2, 3]
        d.max_club, d.sell_fee = 3, 0.5
        d.xp = {i: [4.0] * 3 for i in d.players}
        d.xp[2] = [0.0] * 3           # gardien remplaçant indisponible
        d.xp[99] = [xp_in] * 3        # candidat de remplacement
        return d

    def test_no_zero_gain_swap(self):
        d = self.data(0.0)
        self.assertIsNone(core.best_transfer(list(range(1, 16)), {}, 0, d))

    def test_useful_forced_swap(self):
        d = self.data(4.0)
        t = core.best_transfer(list(range(1, 16)), {}, 0, d)
        self.assertEqual((t["out"], t["in"], t["forced"]), (2, 99, True))


if __name__ == "__main__":
    unittest.main()


class TestLogging(TempDirs):
    def setUp(self):
        super().setUp()
        self.log_patch = mock.patch.object(core, "LOG_DIR", os.path.join(self.tmp.name, "logs"))
        self.log_patch.start()
        self.saved = core.log.handlers[:]
        core.log.handlers.clear()

    def tearDown(self):
        for h in core.log.handlers:
            h.close()
        core.log.handlers[:] = self.saved
        self.log_patch.stop()
        super().tearDown()

    def read(self):
        for h in core.log.handlers:
            h.flush()
        with open(os.path.join(core.LOG_DIR, "update.log"), encoding="utf-8") as f:
            return f.read()

    def test_errors_go_to_the_log_file(self):
        core.setup_logging("update")
        core.record_error("API FPL injoignable")
        self.assertIn("mise à jour en échec : API FPL injoignable", self.read())

    def test_setup_is_idempotent(self):
        core.setup_logging("update")
        core.setup_logging("update")
        self.assertEqual(len(core.log.handlers), 1)

    def test_api_retries_are_logged(self):
        import requests
        core.setup_logging("update")
        down = requests.ConnectionError("down")
        with mock.patch.object(core.requests, "get", side_effect=down), \
                mock.patch.object(core.time, "sleep"):
            with self.assertRaises(requests.ConnectionError):
                core.fetch("bootstrap-static/")
        text = self.read()
        self.assertEqual(text.count("nouvel essai"), 2)
        self.assertIn("échec définitif", text)


class TestFetchRetries(unittest.TestCase):
    def _response(self, status):
        import requests
        r = requests.Response()
        r.status_code = status
        r.url = core.API + "x/"
        return r

    def test_client_error_is_not_retried(self):
        import requests
        with mock.patch.object(core.requests, "get", return_value=self._response(404)) as get, \
                mock.patch.object(core.time, "sleep") as sleep:
            with self.assertRaises(requests.HTTPError):
                core.fetch("entry/999999999/")
        self.assertEqual(get.call_count, 1)
        sleep.assert_not_called()

    def test_server_error_is_retried(self):
        import requests
        with mock.patch.object(core.requests, "get", return_value=self._response(503)) as get, \
                mock.patch.object(core.time, "sleep"):
            with self.assertRaises(requests.HTTPError):
                core.fetch("bootstrap-static/")
        self.assertEqual(get.call_count, 3)


class TestWriteTimer(TempDirs):
    def test_copies_system_timer_installed_by_the_deb(self):
        system = os.path.join(self.tmp.name, "system.timer")
        user = os.path.join(self.tmp.name, "user", "fpl-widget-update.timer")
        with open(system, "w") as f:
            f.write("[Timer]\nOnCalendar=*-*-* 00/2:00:00\nPersistent=true\n")
        with mock.patch.multiple(core, TIMER_FILE=user, SYSTEM_TIMER_FILE=system), \
                mock.patch.object(core.subprocess, "run") as run:
            self.assertTrue(core.write_timer(6))
        with open(user) as f:
            self.assertIn("OnCalendar=*-*-* 00/6:00:00", f.read())
        with open(system) as f:
            self.assertIn("00/2:00:00", f.read())          # le fichier système est intact
        self.assertEqual(run.call_count, 2)

    def test_no_timer_at_all(self):
        with mock.patch.multiple(core, TIMER_FILE="/nonexistent/a",
                                 SYSTEM_TIMER_FILE="/nonexistent/b"):
            self.assertFalse(core.write_timer(6))
