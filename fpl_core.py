"""Moteur FPL : points attendus (xPts) calculés avec le barème officiel FPL,
équipe virtuelle optimisée sur plusieurs journées, un transfert par journée."""
import json
import math
import os
import time
from datetime import datetime, timezone

import requests

API = "https://fantasy.premierleague.com/api/"
HEADERS = {"User-Agent": "Mozilla/5.0 (fpl-widget)"}
DATA_DIR = os.path.expanduser("~/.local/share/fpl-widget")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
PHOTO_DIR = os.path.expanduser("~/.cache/fpl-widget/photos")
BADGE_DIR = os.path.expanduser("~/.cache/fpl-widget/badges")
BADGE_URL = "https://resources.premierleague.com/premierleague/badges/100/t{code}.png"
PHOTO_URLS = [
    "https://resources.premierleague.com/premierleague25/photos/players/110x140/{code}.png",
    "https://resources.premierleague.com/premierleague/photos/players/110x140/p{code}.png",
]

MODEL_VERSION = 2
SQUAD_SHAPE = {1: 2, 2: 5, 3: 5, 4: 3}            # GK, DEF, MID, FWD
POS_NAME = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
POS_KEY = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}  # clés du barème FPL
DC_THRESHOLD = {2: 10, 3: 12, 4: 12}               # contributions défensives (règle FPL)
HORIZON = 5                                        # journées prises en compte
GW_WEIGHTS = [1.0, 0.9, 0.8, 0.7, 0.6]
PLAN_STEPS = 4                                     # transferts planifiés affichés
EXTRA_GWS = HORIZON + PLAN_STEPS                   # journées calculées
MIN_GAIN = 0.5                                     # gain minimal (xPts pondérés)
HOME_ADV = 1.10
AWAY_PEN = 0.92


# --------------------------------------------------------------------- outils
def fetch(path):
    for attempt in range(3):
        try:
            r = requests.get(API + path, headers=HEADERS, timeout=20)
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(3)


def pois(k, lam):
    return math.exp(-lam) * lam ** k / math.factorial(k)


def e_floor_div(lam, d, kmax=25):
    """Espérance de floor(X/d) pour X ~ Poisson(lam)."""
    return sum((k // d) * pois(k, lam) for k in range(d, kmax))


def p_at_least(lam, t):
    return max(0.0, 1.0 - sum(pois(k, lam) for k in range(t)))


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# --------------------------------------------------------------------- modèle
class Data:
    def __init__(self):
        bs = fetch("bootstrap-static/")
        fixtures = fetch("fixtures/")
        self.scoring = bs["game_config"]["scoring"]
        self.sell_fee = bs["game_config"]["rules"].get("transfers_sell_on_fee", 0.5)
        self.budget = bs["game_config"]["rules"].get("squad_total_spend", 1000)
        self.max_club = bs["game_config"]["rules"].get("squad_team_limit", 3)
        self.teams = {t["id"]: t for t in bs["teams"]}
        self.players = {p["id"]: p for p in bs["elements"]}
        self.events = bs["events"]
        self.raw_fixtures = fixtures
        cur = next((e for e in bs["events"] if e["is_current"]), None)
        self.current_gw = cur["id"] if cur else None
        nxt = next((e for e in bs["events"] if e["is_next"]), None)
        self.next_gw = nxt["id"] if nxt else None
        self.next_deadline = nxt["deadline_time"] if nxt else None
        self.gws = [self.next_gw + i for i in range(EXTRA_GWS)] if nxt else []

        self.team_games = {}
        self.fixtures = {}   # fixtures[team][gw] = [(adversaire, domicile, fdr)]
        for f in fixtures:
            if f["finished"]:
                for t in (f["team_h"], f["team_a"]):
                    self.team_games[t] = self.team_games.get(t, 0) + 1
            if f["event"] is None or f["finished"]:
                continue
            for team, opp, home, diff in (
                (f["team_h"], f["team_a"], True, f["team_h_difficulty"]),
                (f["team_a"], f["team_h"], False, f["team_a_difficulty"]),
            ):
                self.fixtures.setdefault(team, {}).setdefault(f["event"], []).append(
                    (opp, home, diff))
        self._team_strength()
        self.xp = {}         # xp[pid] = [xPts journée N, N+1, ...]
        self.breakdown = {}  # détail du calcul pour la journée N
        for pid, p in self.players.items():
            self.xp[pid], self.breakdown[pid] = self._player_xp(p)

    # Attaque = xG marqués par match, défense = xG concédés par match
    def _team_strength(self):
        xg, xgc = {}, {}
        for p in self.players.values():
            t = p["team"]
            xg[t] = xg.get(t, 0.0) + float(p["expected_goals"] or 0)
            if p["element_type"] == 1 and p["minutes"] > xgc.get(t, (0, 0))[0]:
                xgc[t] = (p["minutes"], float(p["expected_goals_conceded_per_90"] or 0))
        self.att, self.dfn = {}, {}
        for t in self.teams:
            g = max(self.team_games.get(t, 0), 1)
            self.att[t] = xg.get(t, 0.0) / g or 1.3
            self.dfn[t] = xgc.get(t, (0, 1.3))[1] or 1.3
        self.avg_att = sum(self.att.values()) / len(self.att)
        self.avg_dfn = sum(self.dfn.values()) / len(self.dfn)

    def _availability(self, p):
        st, ch = p["status"], p["chance_of_playing_next_round"]
        if st == "a":
            now = 1.0
        elif st == "d":
            now = (ch if ch is not None else 50) / 100
        else:
            now = (ch or 0) / 100
        later = {"a": 1.0, "d": 1.0, "s": 1.0, "i": 0.5}.get(st, 0.0)
        return now, later

    def _player_xp(self, p):
        empty = [0.0] * len(self.gws)
        if not self.gws or not p.get("can_select", True) or p["minutes"] == 0:
            return empty, {}
        S = self.scoring
        pos = p["element_type"]
        key = POS_KEY[pos]
        tg = max(self.team_games.get(p["team"], 0), 1)
        starts, minutes = p["starts"], p["minutes"]

        # Temps de jeu attendu
        start_rate = clamp(starts / tg, 0, 1)
        mps = clamp(minutes / starts, 0, 90) if starts else 20
        p_sub = 0.25 * (1 - start_rate)
        p_app = clamp(start_rate + p_sub, 0, 1)
        p60 = start_rate * clamp((mps - 30) / 50, 0, 1)
        m = (start_rate * mps + p_sub * 20) / 90          # fraction de match jouée

        xg90 = float(p["expected_goals_per_90"] or 0)
        xa90 = float(p["expected_assists_per_90"] or 0)
        saves90 = float(p["saves_per_90"] or 0)
        dc90 = float(p.get("defensive_contribution_per_90") or 0)
        bonus_ps = p["bonus"] / max(starts, 1)
        yc90 = p["yellow_cards"] * 90 / minutes
        rc90 = p["red_cards"] * 90 / minutes
        form = float(p["form"] or 0)
        avail_now, avail_later = self._availability(p)

        out = []
        detail = {}
        for i, gw in enumerate(self.gws):
            avail = avail_now if i == 0 else avail_later
            total = 0.0
            for opp, home, _fdr in self.fixtures.get(p["team"], {}).get(gw, []):
                att_mult = (self.dfn[opp] / self.avg_dfn) * (HOME_ADV if home else AWAY_PEN)
                opp_att = (self.att[opp] / self.avg_att) * (AWAY_PEN if home else HOME_ADV)
                lam_conc = self.dfn[p["team"]] * opp_att
                d = {
                    "apparition": p60 * S["long_play"] + (p_app - p60) * S["short_play"],
                    "buts": xg90 * m * att_mult * S["goals_scored"][key],
                    "passes": xa90 * m * att_mult * S["assists"],
                    "clean sheet": p60 * math.exp(-lam_conc) * S["clean_sheets"][key],
                    "encaissés": S["goals_conceded"][key] * p_app
                    * e_floor_div(lam_conc * mps / 90, 2),
                    "arrêts": S["saves"] * p_app * e_floor_div(saves90 * mps / 90 * opp_att, 3)
                    if pos == 1 else 0.0,
                    "déf.": S["defensive_contribution"][key] * p_app
                    * p_at_least(dc90 * mps / 90, DC_THRESHOLD[pos]) if pos != 1 else 0.0,
                    "bonus": bonus_ps * start_rate * S["bonus"],
                    "cartons": S["yellow_cards"] * yc90 * m + S["red_cards"] * rc90 * m,
                }
                model = sum(d.values())
                # 80 % modèle + 20 % forme récente (points FPL réels sur 30 jours)
                total += avail * (0.8 * model + 0.2 * form)
                if i == 0:
                    for k, v in d.items():
                        detail[k] = detail.get(k, 0.0) + avail * 0.8 * v
                    detail["forme"] = detail.get("forme", 0.0) + avail * 0.2 * form
            out.append(round(total, 2))
        return out, {k: round(v, 2) for k, v in detail.items() if abs(v) >= 0.05}

    def fixtures_view(self, pid, n=3):
        team = self.players[pid]["team"]
        res = []
        for gw in self.gws[:n]:
            fx = self.fixtures.get(team, {}).get(gw, [])
            res.append([{"opp": self.teams[o]["short_name"], "home": h, "fdr": d}
                        for o, h, d in fx])
        return res


# ------------------------------------------------------------------ sélection
def best_xi(ids, data, gi=0):
    """Meilleur onze pour la journée d'indice gi : 1 GK, >=3 DEF, >=2 MID, >=1 FWD."""
    xp = lambda i: data.xp[i][gi]
    by_pos = {k: sorted((i for i in ids if data.players[i]["element_type"] == k),
                        key=lambda i: -xp(i)) for k in SQUAD_SHAPE}
    xi = [by_pos[1][0]] + by_pos[2][:3] + by_pos[3][:2] + by_pos[4][:1]
    rest = sorted(by_pos[2][3:] + by_pos[3][2:] + by_pos[4][1:], key=lambda i: -xp(i))
    xi += rest[:4]
    return xi, by_pos[1][1:] + rest[4:]


def objective(ids, data, start=0):
    """xPts pondérés sur HORIZON journées : onze + capitaine (+ un peu de banc)."""
    total = 0.0
    for k, w in enumerate(GW_WEIGHTS):
        gi = start + k
        if gi >= len(data.gws):
            break
        xi, bench = best_xi(ids, data, gi)
        pts = [data.xp[i][gi] for i in xi]
        total += w * (sum(pts) + max(pts) + 0.05 * sum(data.xp[i][gi] for i in bench))
    return total


def club_ok(ids, data):
    counts = {}
    for i in ids:
        t = data.players[i]["team"]
        counts[t] = counts.get(t, 0) + 1
        if counts[t] > data.max_club:
            return False
    return True


def squad_cost(ids, data):
    return sum(data.players[i]["now_cost"] for i in ids)


def horizon_value(pid, data, start=0):
    return sum(w * data.xp[pid][start + k] for k, w in enumerate(GW_WEIGHTS)
               if start + k < len(data.gws))


def candidates(data, pos, top=45, cheap=10, start=0):
    pool = [p["id"] for p in data.players.values()
            if p["element_type"] == pos and p.get("can_select", True)
            and p["status"] not in ("u", "n")]
    best = sorted(pool, key=lambda i: -horizon_value(i, data, start))[:top]
    cheapest = sorted(pool, key=lambda i: (data.players[i]["now_cost"],
                                           -horizon_value(i, data, start)))[:cheap]
    return list(dict.fromkeys(best + cheapest))


def _local_search(squad, pools, data):
    while True:
        base = objective(squad, data)
        best = None
        for out in squad:
            pos = data.players[out]["element_type"]
            for inn in pools[pos]:
                if inn in squad:
                    continue
                new = [inn if i == out else i for i in squad]
                if squad_cost(new, data) > data.budget or not club_ok(new, data):
                    continue
                gain = objective(new, data) - base
                if gain > 0.01 and (best is None or gain > best[0]):
                    best = (gain, new)
        if not best:
            return squad, base
        squad = best[1]


def build_squad(data):
    pools = {k: candidates(data, k) for k in SQUAD_SHAPE}

    def fill(order_key):
        squad = []
        for pos, n in SQUAD_SHAPE.items():
            for pid in sorted(pools[pos], key=order_key):
                if sum(data.players[i]["element_type"] == pos for i in squad) >= n:
                    break
                if club_ok(squad + [pid], data):
                    squad.append(pid)
        return squad

    starts = [
        fill(lambda i: data.players[i]["now_cost"]),                       # la moins chère
        fill(lambda i: -horizon_value(i, data) / data.players[i]["now_cost"]),  # rapport qualité/prix
    ]
    results = []
    for s in starts:
        if squad_cost(s, data) <= data.budget:
            results.append(_local_search(s, pools, data))
    return max(results, key=lambda r: r[1])[0]


def sell_price(pid, purchase, data):
    now = data.players[pid]["now_cost"]
    bought = purchase.get(str(pid), now)
    if now <= bought:
        return now
    return bought + int((now - bought) * data.sell_fee)


def best_transfer(squad, purchase, bank, data, start=0):
    base = objective(squad, data, start)
    best = None
    for out in squad:
        pos = data.players[out]["element_type"]
        forced = data.xp[out][start] == 0 and data.xp[out][min(start + 1, len(data.gws) - 1)] == 0
        budget = bank + sell_price(out, purchase, data)
        for inn in candidates(data, pos, top=60, cheap=8, start=start):
            if inn in squad or data.players[inn]["now_cost"] > budget:
                continue
            new = [inn if i == out else i for i in squad]
            if not club_ok(new, data):
                continue
            gain = objective(new, data, start) - base
            if best is None or (forced, gain) > best[0]:
                best = ((forced, gain), out, inn, gain, budget - data.players[inn]["now_cost"])
    if best and (best[0][0] or best[3] >= MIN_GAIN):
        _k, out, inn, gain, new_bank = best
        return {"out": out, "in": inn, "gain": round(gain, 2), "bank_after": new_bank,
                "forced": best[0][0]}
    return None


def plan_transfers(squad, purchase, bank, data, first=0):
    """Plan glouton : un transfert (ou aucun) par journée, de la journée d'indice
    `first` jusqu'à PLAN_STEPS ; chaque choix tient compte des journées suivantes."""
    plan = []
    squad, purchase = list(squad), dict(purchase)
    for k in range(first, PLAN_STEPS):
        t = best_transfer(squad, purchase, bank, data, start=k)
        entry = {"gw": data.gws[k]}
        if t:
            entry.update(t)
            entry.update({"out_name": data.players[t["out"]]["web_name"],
                          "in_name": data.players[t["in"]]["web_name"],
                          "in_price": data.players[t["in"]]["now_cost"] / 10,
                          "in_code": data.players[t["in"]]["code"],
                          "out_code": data.players[t["out"]]["code"]})
            squad = [t["in"] if i == t["out"] else i for i in squad]
            purchase.pop(str(t["out"]), None)
            purchase[str(t["in"])] = data.players[t["in"]]["now_cost"]
            bank = t["bank_after"]
        plan.append(entry)
    return plan


# --------------------------------------------------------------------- photos
def ensure_photo(code):
    os.makedirs(PHOTO_DIR, exist_ok=True)
    path = os.path.join(PHOTO_DIR, "%s.png" % code)
    if os.path.exists(path):
        return
    for url in PHOTO_URLS:
        try:
            r = requests.get(url.format(code=code), headers=HEADERS, timeout=15)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
                with open(path + ".tmp", "wb") as f:
                    f.write(r.content)
                os.replace(path + ".tmp", path)
                return
        except requests.RequestException:
            pass


def ensure_badge(code):
    os.makedirs(BADGE_DIR, exist_ok=True)
    path = os.path.join(BADGE_DIR, "%s.png" % code)
    if os.path.exists(path):
        return
    try:
        r = requests.get(BADGE_URL.format(code=code), headers=HEADERS, timeout=15)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            with open(path + ".tmp", "wb") as f:
                f.write(r.content)
            os.replace(path + ".tmp", path)
    except requests.RequestException:
        pass


# ------------------------------------------------------- matchs & classement
def _team_view(data, tid):
    t = data.teams[tid]
    return {"id": tid, "code": t["code"], "short": t["short_name"].upper(), "name": t["name"]}


def build_matches(data):
    """Matchs de la dernière journée (résultats) et de la prochaine (à venir)."""
    def gw_matches(gw):
        out = []
        for f in sorted((f for f in data.raw_fixtures if f["event"] == gw),
                        key=lambda f: (f["kickoff_time"] or "", f["id"])):
            if f["finished"] or f["finished_provisional"]:
                status = "FT"
            elif f["started"]:
                status = "LIVE"
            else:
                status = "SCHEDULED"
            out.append({"kickoff": f["kickoff_time"], "status": status,
                        "minutes": f["minutes"],
                        "home": _team_view(data, f["team_h"]),
                        "away": _team_view(data, f["team_a"]),
                        "hs": f["team_h_score"], "as": f["team_a_score"]})
        return out

    res = {}
    if data.current_gw:
        res["past"] = {"gw": data.current_gw, "matches": gw_matches(data.current_gw)}
    if data.next_gw:
        res["next"] = {"gw": data.next_gw, "matches": gw_matches(data.next_gw)}
    return res


def build_table(data):
    """Classement calculé à partir de tous les matchs terminés de la saison."""
    rows = {tid: {"team": _team_view(data, tid), "p": 0, "w": 0, "d": 0, "l": 0,
                  "gf": 0, "ga": 0, "pts": 0, "form": []} for tid in data.teams}
    done = sorted((f for f in data.raw_fixtures
                   if (f["finished"] or f["finished_provisional"])
                   and f["team_h_score"] is not None),
                  key=lambda f: f["kickoff_time"] or "")
    for f in done:
        for tid, gf, ga in ((f["team_h"], f["team_h_score"], f["team_a_score"]),
                            (f["team_a"], f["team_a_score"], f["team_h_score"])):
            r = rows[tid]
            r["p"] += 1
            r["gf"] += gf
            r["ga"] += ga
            if gf > ga:
                r["w"] += 1
                r["pts"] += 3
                r["form"].append("W")
            elif gf == ga:
                r["d"] += 1
                r["pts"] += 1
                r["form"].append("D")
            else:
                r["l"] += 1
                r["form"].append("L")
    table = sorted(rows.values(), key=lambda r: (-r["pts"], -(r["gf"] - r["ga"]),
                                                 -r["gf"], r["team"]["name"]))
    for i, r in enumerate(table, 1):
        r["rank"] = i
        r["gd"] = r["gf"] - r["ga"]
        r["form"] = r["form"][-5:]
    return table


# ------------------------------------------------------------- différentiels
DIFF_MAX_OWNERSHIP = 5.0                    # % de managers qui l'ont sélectionné
DIFF_PER_POS = {1: 2, 2: 3, 3: 3, 4: 3}


def build_differentials(data, squad):
    """Joueurs peu sélectionnés (< 5 %) mais avec de forts xPts sur 5 journées."""
    pool = []
    for pid, p in data.players.items():
        own = float(p["selected_by_percent"] or 0)
        ok_status = p["status"] == "a" or (
            p["status"] == "d" and (p["chance_of_playing_next_round"] or 0) >= 75)
        if own < DIFF_MAX_OWNERSHIP and ok_status and p["minutes"] >= 270:
            pool.append(pid)
    out = []
    for pos, n in DIFF_PER_POS.items():
        best = sorted((i for i in pool if data.players[i]["element_type"] == pos),
                      key=lambda i: -horizon_value(i, data))[:n]
        for pid in best:
            v = player_view(pid, data)
            v["ownership"] = float(data.players[pid]["selected_by_percent"])
            v["xp5"] = round(sum(data.xp[pid][:HORIZON]), 1)
            v["in_squad"] = pid in squad
            out.append(v)
            ensure_photo(data.players[pid]["code"])
    return out


# ----------------------------------------------------------------------- état
def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_state(state):
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def player_view(pid, data, role=""):
    p = data.players[pid]
    return {
        "id": pid, "code": p["code"], "name": p["web_name"],
        "team": data.teams[p["team"]]["short_name"], "pos": POS_NAME[p["element_type"]],
        "price": p["now_cost"] / 10, "status": p["status"],
        "chance": p["chance_of_playing_next_round"], "news": p["news"],
        "xp": data.xp[pid][0], "xp_next": data.xp[pid][1:HORIZON],
        "breakdown": data.breakdown[pid], "fixtures": data.fixtures_view(pid),
        "role": role,
    }


def new_state(data):
    squad = build_squad(data)
    return {"version": MODEL_VERSION, "squad": squad,
            "purchase": {str(i): data.players[i]["now_cost"] for i in squad},
            "bank": data.budget - squad_cost(squad, data),
            "created_gw": data.next_gw, "last_transfer_gw": data.next_gw,
            "pending": None, "plan": [], "history": []}


def update():
    data = Data()
    state = load_state()
    now = datetime.now(timezone.utc)

    for t in data.teams.values():
        ensure_badge(t["code"])
    matches, table = build_matches(data), build_table(data)

    if data.next_gw is None:
        state = state or {}
        state.update({"season_over": True, "updated": now.isoformat(),
                      "matches": matches, "table": table})
        save_state(state)
        return state

    # Nouveau modèle : on reconstruit l'équipe tant qu'aucun transfert n'a été joué
    if (not state or "squad" not in state
            or (state.get("version") != MODEL_VERSION and not state.get("history"))):
        state = new_state(data)
    state.setdefault("purchase", {str(i): data.players[i]["now_cost"] for i in state["squad"]})
    state["version"] = MODEL_VERSION

    # Deadline passée : le transfert proposé pour cette journée est validé
    pending = state.get("pending")
    if pending and pending["gw"] < data.next_gw and pending["gw"] > state["last_transfer_gw"]:
        if pending["out"] in state["squad"] and pending["in"] not in state["squad"]:
            state["squad"] = [pending["in"] if i == pending["out"] else i
                              for i in state["squad"]]
            state["purchase"].pop(str(pending["out"]), None)
            state["purchase"][str(pending["in"])] = data.players[pending["in"]]["now_cost"]
            state["bank"] = pending["bank_after"]
            state["history"].append(pending)
        state["last_transfer_gw"] = pending["gw"]
        state["pending"] = None

    # Plan sur les prochaines journées (1 transfert max par journée)
    squad = list(state["squad"])
    if state["last_transfer_gw"] >= data.next_gw:
        # journée de création : pas de transfert en N, le plan commence à N+1
        plan = [{"gw": data.next_gw}] + plan_transfers(
            squad, state["purchase"], state["bank"], data, first=1)
    else:
        plan = plan_transfers(squad, state["purchase"], state["bank"], data)
    state["plan"] = plan
    state["pending"] = plan[0] if plan and "out" in plan[0] else None

    if state["pending"]:
        squad = [state["pending"]["in"] if i == state["pending"]["out"] else i for i in squad]
    xi, bench = best_xi(squad, data, 0)
    ranked = sorted(xi, key=lambda i: -data.xp[i][0])
    captain, vice = ranked[0], ranked[1]
    role = lambda i: "C" if i == captain else "V" if i == vice else ""
    order = lambda i: (data.players[i]["element_type"], -data.xp[i][0])
    xi_pts = sum(data.xp[i][0] for i in xi) + data.xp[captain][0]

    for pid in set(squad) | {e["in"] for e in plan if "in" in e}:
        ensure_photo(data.players[pid]["code"])

    state["view"] = {
        "gw": data.next_gw, "deadline": data.next_deadline,
        "xi": [player_view(i, data, role(i)) for i in sorted(xi, key=order)],
        "bench": [player_view(i, data) for i in bench],
        "xpts": round(xi_pts, 1),
        "value": squad_cost(squad, data) / 10,
        "bank": (state["pending"]["bank_after"] if state["pending"] else state["bank"]) / 10,
    }
    state["matches"] = matches
    state["table"] = table
    state["differentials"] = build_differentials(data, set(squad))
    state["updated"] = now.isoformat()
    save_state(state)
    return state

