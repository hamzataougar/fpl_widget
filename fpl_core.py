"""Moteur FPL : points attendus (xPts) calculés avec le barème officiel FPL,
équipe virtuelle optimisée sur plusieurs journées, un transfert par journée,
suivi des performances, alertes (deadline, prix) et réglages."""
import json
import logging
import logging.handlers
import math
import os
import shutil
import subprocess
import time
from datetime import datetime, timezone

import requests

__version__ = "1.0.0"      # voir CHANGELOG.md
API = "https://fantasy.premierleague.com/api/"
HEADERS = {"User-Agent": "Mozilla/5.0 (fpl-widget)"}
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.expanduser("~/.local/share/fpl-widget")
STATE_FILE = os.path.join(DATA_DIR, "state.json")
NOTIFY_FILE = os.path.join(DATA_DIR, "notified.json")
CONFIG_DIR = os.path.expanduser("~/.config/fpl-widget")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
TIMER_FILE = os.path.expanduser("~/.config/systemd/user/fpl-widget-update.timer")
SYSTEM_TIMER_FILE = "/usr/lib/systemd/user/fpl-widget-update.timer"      # paquet .deb
CACHE_DIR = os.path.expanduser("~/.cache/fpl-widget")
PHOTO_DIR = os.path.join(CACHE_DIR, "photos")
BADGE_DIR = os.path.join(CACHE_DIR, "badges")
LIVE_DIR = os.path.join(CACHE_DIR, "live")
API_CACHE_DIR = os.path.join(CACHE_DIR, "api")
LOG_DIR = os.path.join(DATA_DIR, "logs")
log = logging.getLogger("fpl")
BADGE_URL = "https://resources.premierleague.com/premierleague/badges/100/t{code}.png"
PHOTO_URLS = [
    "https://resources.premierleague.com/premierleague25/photos/players/110x140/{code}.png",
    "https://resources.premierleague.com/premierleague/photos/players/110x140/p{code}.png",
]

MODEL_VERSION = 3
SQUAD_SHAPE = {1: 2, 2: 5, 3: 5, 4: 3}            # GK, DEF, MID, FWD
POS_NAME = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}
POS_KEY = {1: "GKP", 2: "DEF", 3: "MID", 4: "FWD"}  # clés du barème FPL
DC_THRESHOLD = {2: 10, 3: 12, 4: 12}               # contributions défensives (règle FPL)
PLAN_STEPS = 4                                     # transferts planifiés affichés
MIN_GAIN = 0.5                                     # gain minimal (xPts pondérés)
MIN_FORCED_GAIN = 0.1                              # gain minimal d'un transfert forcé
HOME_ADV = 1.10
AWAY_PEN = 0.92
RECENT_GWS = 5                                     # journées pour la forme de titularisation
RECENT_WEIGHT = 0.6                                # poids des journées récentes
DIFF_PER_POS = {1: 2, 2: 3, 3: 3, 4: 3}
UPDATE_HOURS_CHOICES = [1, 2, 3, 4, 6, 8, 12]

# ------------------------------------------------------------------- réglages
DEFAULT_CONFIG = {
    "horizon": 5,                # journées anticipées (3 à 8)
    "diff_max_ownership": 5.0,   # seuil des différentiels, en % de sélection
    "update_hours": 2,           # fréquence de mise à jour automatique
    "notifications": True,       # alerte avant la deadline
    "notify_hours": 2,           # combien d'heures avant la deadline
    "price_alerts": True,        # alerte baisse de prix d'un joueur de l'équipe
    "text_scale": 100,           # taille du texte en % (100, 115, 130)
    "high_contrast": False,      # textes secondaires plus clairs
}
TEXT_SCALES = (100, 115, 130)

# Valeurs dérivées des réglages (voir apply_config)
HORIZON = 5
GW_WEIGHTS = [1.0, 0.9, 0.8, 0.7, 0.6]
EXTRA_GWS = HORIZON + PLAN_STEPS
DIFF_MAX_OWNERSHIP = 5.0


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_FILE) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    cfg["horizon"] = int(clamp(int(cfg["horizon"]), 3, 8))
    cfg["diff_max_ownership"] = float(clamp(float(cfg["diff_max_ownership"]), 0.5, 30))
    if int(cfg["update_hours"]) not in UPDATE_HOURS_CHOICES:
        cfg["update_hours"] = 2
    cfg["notify_hours"] = int(clamp(int(cfg["notify_hours"]), 1, 24))
    if int(cfg["text_scale"]) not in TEXT_SCALES:
        cfg["text_scale"] = 100
    cfg["text_scale"] = int(cfg["text_scale"])
    cfg["high_contrast"] = bool(cfg["high_contrast"])
    return cfg


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w") as f:
        json.dump(cfg, f, indent=1)


def apply_config(cfg):
    global HORIZON, GW_WEIGHTS, EXTRA_GWS, DIFF_MAX_OWNERSHIP
    HORIZON = cfg["horizon"]
    GW_WEIGHTS = [round(max(0.3, 1.0 - 0.1 * i), 2) for i in range(HORIZON)]
    EXTRA_GWS = HORIZON + PLAN_STEPS
    DIFF_MAX_OWNERSHIP = cfg["diff_max_ownership"]


def write_timer(hours):
    """Réécrit la fréquence du timer systemd et le recharge. Installé par le paquet
    .deb, le timer est dans /usr/lib : une copie utilisateur le remplace alors."""
    if not os.path.exists(TIMER_FILE):
        if not os.path.exists(SYSTEM_TIMER_FILE):
            return False
        os.makedirs(os.path.dirname(TIMER_FILE), exist_ok=True)
        shutil.copy(SYSTEM_TIMER_FILE, TIMER_FILE)
    with open(TIMER_FILE) as f:
        lines = f.read().splitlines()
    lines = ["OnCalendar=*-*-* 00/%d:00:00" % hours if line.startswith("OnCalendar=") else line
             for line in lines]
    with open(TIMER_FILE, "w") as f:
        f.write("\n".join(lines) + "\n")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=False)
    subprocess.run(["systemctl", "--user", "restart", "fpl-widget-update.timer"], check=False)
    return True


# --------------------------------------------------------------------- journal
def setup_logging(source):
    """Journal tournant par programme (logs/update.log, logs/widget.log : 3 × 512 Ko).
    Sans dossier accessible en écriture, les messages vont sur la sortie d'erreur."""
    if log.handlers:
        return log
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(LOG_DIR, "%s.log" % source), maxBytes=512 * 1024, backupCount=2,
            encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(fmt)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    return log


# --------------------------------------------------------------------- outils
def fetch(path):
    for attempt in range(3):
        try:
            r = requests.get(API + path, headers=HEADERS, timeout=20)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            status = exc.response.status_code if exc.response is not None else None
            if status is not None and 400 <= status < 500:
                raise                       # 404 (ID inconnu)… : réessayer ne changera rien
            if attempt == 2:
                log.error("API %s : échec définitif (%s)", path, exc)
                raise
            log.warning("API %s : %s, nouvel essai dans 3 s", path, exc)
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


def parse_time(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def get_live(season, gw, cacheable):
    """Stats de tous les joueurs pour une journée ({id: stats}). Une journée terminée
    et validée ne change plus : elle est gardée en cache sur disque."""
    path = os.path.join(LIVE_DIR, "%s_gw%d.json" % (season, gw))
    if os.path.exists(path):
        try:
            with open(path) as f:
                return {int(k): v for k, v in json.load(f).items()}
        except (OSError, ValueError):
            pass
    raw = fetch("event/%d/live/" % gw)
    live = {e["id"]: e["stats"] for e in raw.get("elements", [])}
    if cacheable and live:
        os.makedirs(LIVE_DIR, exist_ok=True)
        with open(path + ".tmp", "w") as f:
            json.dump(live, f)
        os.replace(path + ".tmp", path)
    return live


# ------------------------------------------------------------ format de l'API
class ApiChanged(Exception):
    """L'API FPL (non officielle) ne renvoie plus les champs dont le widget a besoin."""


# Champs lus sans valeur par défaut, relevés en instrumentant une mise à jour
# complète : s'il en manque un, mieux vaut un message clair qu'un KeyError.
SCHEMA = {
    "bootstrap-static/": {
        "": ["elements", "teams", "events", "game_config"],
        "elements": ["id", "code", "web_name", "first_name", "second_name", "team",
                     "element_type", "now_cost", "status", "chance_of_playing_next_round",
                     "news", "minutes", "starts", "total_points", "form", "bonus",
                     "yellow_cards", "red_cards", "selected_by_percent", "expected_goals",
                     "expected_goals_per_90", "expected_assists_per_90",
                     "expected_goals_conceded_per_90", "saves_per_90"],
        "teams": ["id", "code", "name", "short_name"],
        "events": ["id", "deadline_time", "finished", "data_checked", "is_current", "is_next"],
        "game_config": ["scoring", "rules", "settings"],
        "game_config.scoring": ["long_play", "short_play", "goals_scored", "assists",
                                "clean_sheets", "goals_conceded", "saves",
                                "defensive_contribution", "bonus", "yellow_cards", "red_cards"],
    },
    "fixtures/": {
        "[]": ["id", "event", "team_h", "team_a", "team_h_difficulty", "team_a_difficulty",
               "team_h_score", "team_a_score", "finished", "finished_provisional", "started",
               "kickoff_time", "minutes"],
    },
    "picks": {
        "": ["picks", "entry_history"],
        "picks": ["element", "position", "multiplier", "is_captain", "is_vice_captain"],
    },
}


def check_schema(name, payload):
    """Lève ApiChanged en listant les champs absents (vérifiés sur le premier élément
    de chaque liste : l'API renvoie des objets homogènes)."""
    missing = []
    for where, keys in SCHEMA[name].items():
        obj = payload
        if where == "[]":
            obj = payload[0] if isinstance(payload, list) and payload else None
        elif where:
            for part in where.split("."):
                obj = obj.get(part) if isinstance(obj, dict) else None
            if isinstance(obj, list):
                obj = obj[0] if obj else {}
        if not isinstance(obj, dict):
            if obj is None and where == "[]" and payload == []:
                continue                        # calendrier vide (intersaison)
            missing.append(where or name)
            continue
        missing += ["%s.%s" % (where, k) if where not in ("", "[]") else k
                    for k in keys if k not in obj]
    if missing:
        log.error("format inattendu pour %s, champs absents : %s", name, ", ".join(missing))
        raise ApiChanged("L'API FPL a changé de format (%s : %s manquant%s)" % (
            name.strip("/"), ", ".join(missing[:5]) + ("…" if len(missing) > 5 else ""),
            "s" if len(missing) > 1 else ""))
    return payload


def fetch_cached(path, max_age):
    """fetch() avec une copie sur disque : réutilisée si elle a moins de max_age
    secondes (0 = toujours télécharger, mais garder la copie pour les suivants)."""
    cache = os.path.join(API_CACHE_DIR, path.strip("/").replace("/", "_") + ".json")
    if max_age:
        try:
            if time.time() - os.path.getmtime(cache) < max_age:
                with open(cache) as f:
                    return json.load(f)
        except (OSError, ValueError):
            pass
    data = fetch(path)
    try:
        os.makedirs(API_CACHE_DIR, exist_ok=True)
        with open(cache + ".tmp", "w") as f:
            json.dump(data, f)
        os.replace(cache + ".tmp", cache)
    except OSError:
        pass
    return data


# --------------------------------------------------------------------- modèle
class Data:
    def __init__(self, max_age=0):
        """max_age > 0 : réutilise les données de moins de max_age secondes déjà
        téléchargées par la dernière mise à jour (chargement d'une équipe)."""
        bs = check_schema("bootstrap-static/", fetch_cached("bootstrap-static/", max_age))
        fixtures = check_schema("fixtures/", fetch_cached("fixtures/", max_age))
        self.scoring = bs["game_config"]["scoring"]
        self.sell_fee = bs["game_config"]["rules"].get("transfers_sell_on_fee", 0.5)
        self.budget = bs["game_config"]["rules"].get("squad_total_spend", 1000)
        self.max_club = bs["game_config"]["rules"].get("squad_team_limit", 3)
        self.price_deadlines = bs["game_config"]["settings"].get("price_change_deadlines", [])
        self.teams = {t["id"]: t for t in bs["teams"]}
        self.players = {p["id"]: p for p in bs["elements"]}
        self.events = bs["events"]
        self.event = {e["id"]: e for e in bs["events"]}
        # Saison : année de la deadline de la GW1 (ex. « 2026-27 »)
        y = parse_time(self.events[0]["deadline_time"]).year if self.events else 0
        self.season = "%d-%02d" % (y, (y + 1) % 100)
        self.raw_fixtures = fixtures
        cur = next((e for e in bs["events"] if e["is_current"]), None)
        self.current_gw = cur["id"] if cur else None
        nxt = next((e for e in bs["events"] if e["is_next"]), None)
        self.next_gw = nxt["id"] if nxt else None
        self.next_deadline = nxt["deadline_time"] if nxt else None
        self.gws = [self.next_gw + i for i in range(EXTRA_GWS)] if nxt else []

        self.team_games = {}
        self.team_gw_games = {}   # matchs terminés par équipe et par journée
        self.fixtures = {}        # fixtures[team][gw] = [(adversaire, domicile, fdr)]
        for f in fixtures:
            if f["finished"]:
                for t in (f["team_h"], f["team_a"]):
                    self.team_games[t] = self.team_games.get(t, 0) + 1
                    if f["event"]:
                        g = self.team_gw_games.setdefault(t, {})
                        g[f["event"]] = g.get(f["event"], 0) + 1
            if f["event"] is None or f["finished"]:
                continue
            for team, opp, home, diff in (
                (f["team_h"], f["team_a"], True, f["team_h_difficulty"]),
                (f["team_a"], f["team_h"], False, f["team_a_difficulty"]),
            ):
                self.fixtures.setdefault(team, {}).setdefault(f["event"], []).append(
                    (opp, home, diff))
        self._load_recent()
        self._team_strength()
        self.xp = {}         # xp[pid] = [xPts journée N, N+1, ...]
        self.breakdown = {}  # détail du calcul pour la journée N
        for pid, p in self.players.items():
            self.xp[pid], self.breakdown[pid] = self._player_xp(p)

    # Journées récentes : titularisations, minutes et points de chaque joueur
    def _load_recent(self):
        done = [e for e in self.events if e["finished"]][-RECENT_GWS:]
        self.recent_gws = [e["id"] for e in done]
        self.recent = {}
        for e in done:
            try:
                live = get_live(self.season, e["id"], cacheable=e["data_checked"])
            except requests.RequestException:
                continue
            for pid, st in live.items():
                r = self.recent.setdefault(pid, {"starts": 0, "history": []})
                r["starts"] += st.get("starts", 0)
                r["history"].append({"gw": e["id"], "pts": st.get("total_points", 0),
                                     "min": st.get("minutes", 0)})

    def recent_team_games(self, team):
        g = self.team_gw_games.get(team, {})
        return sum(g.get(gw, 0) for gw in self.recent_gws)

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

    def start_rate(self, p):
        """Taux de titularisation : saison complète mélangée aux 5 dernières journées."""
        season = clamp(p["starts"] / max(self.team_games.get(p["team"], 0), 1), 0, 1)
        games = self.recent_team_games(p["team"])
        rec = self.recent.get(p["id"])
        if not games or rec is None:
            return season
        recent = clamp(rec["starts"] / games, 0, 1)
        return (1 - RECENT_WEIGHT) * season + RECENT_WEIGHT * recent

    def _player_xp(self, p):
        empty = [0.0] * len(self.gws)
        if not self.gws or not p.get("can_select", True) or p["minutes"] == 0:
            return empty, {}
        S = self.scoring
        pos = p["element_type"]
        key = POS_KEY[pos]
        starts, minutes = p["starts"], p["minutes"]

        # Temps de jeu attendu
        start_rate = self.start_rate(p)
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

    def price_alert(self, p):
        """Variation de prix probable dans les 3 prochaines nuits (±100 % = changement)."""
        for proj in p.get("price_change_projections") or []:
            pct = float(proj.get("projected_percent") or 0)
            off = proj.get("offset", 0)
            if abs(pct) >= 100:
                date = self.price_deadlines[off] if off < len(self.price_deadlines) else None
                return {"dir": "down" if pct < 0 else "up", "offset": off, "date": date,
                        "pct": float(p.get("price_change_percent") or 0)}
        return None


# ------------------------------------------------------------------ sélection
def best_xi(ids, data, gi=0):
    """Meilleur onze pour la journée d'indice gi : 1 GK, >=3 DEF, >=2 MID, >=1 FWD."""
    def xp(i):
        return data.xp[i][gi]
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
        fill(lambda i: -horizon_value(i, data) / data.players[i]["now_cost"]),  # qualité/prix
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
        forced = (data.xp[out][start] == 0
                  and data.xp[out][min(start + 1, len(data.gws) - 1)] == 0)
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
    # Transfert forcé (joueur indisponible) : seulement s'il rapporte vraiment
    # quelque chose, sinon le plan ferait des allers-retours à gain nul.
    if best and ((best[0][0] and best[3] >= MIN_FORCED_GAIN) or best[3] >= MIN_GAIN):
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


# --------------------------------------------------------------------- images
def _download(url, path):
    try:
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image"):
            with open(path + ".tmp", "wb") as f:
                f.write(r.content)
            os.replace(path + ".tmp", path)
            return True
    except requests.RequestException:
        pass
    return False


def ensure_photo(code):
    os.makedirs(PHOTO_DIR, exist_ok=True)
    path = os.path.join(PHOTO_DIR, "%s.png" % code)
    if not os.path.exists(path):
        for url in PHOTO_URLS:
            if _download(url.format(code=code), path):
                return


def ensure_badge(code):
    os.makedirs(BADGE_DIR, exist_ok=True)
    path = os.path.join(BADGE_DIR, "%s.png" % code)
    if not os.path.exists(path):
        _download(BADGE_URL.format(code=code), path)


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
def build_differentials(data, squad):
    """Joueurs peu sélectionnés (< seuil %) mais avec de forts xPts sur l'horizon."""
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
            v["xp5"] = round(sum(data.xp[pid][:HORIZON]), 1)
            v["in_squad"] = pid in squad
            out.append(v)
            ensure_photo(data.players[pid]["code"])
    return out


# --------------------------------------------------------------- performance
def gw_points(snap, live):
    """Points FPL réels d'un onze figé à la deadline, avec remplacements
    automatiques (banc dans l'ordre, formation valide) et capitaine → vice."""
    def mins(pid):
        return live.get(pid, {}).get("minutes", 0)

    def pts(pid):
        return live.get(pid, {}).get("total_points", 0)

    pos = snap["pos"]
    xi = list(snap["xi"])
    bench = list(snap["bench"])
    for out in [p for p in xi if mins(p) == 0]:
        for sub in bench:
            if mins(sub) == 0:
                continue
            if (pos[str(out)] == 1) != (pos[str(sub)] == 1):
                continue                     # gardien uniquement contre gardien
            new = [sub if p == out else p for p in xi]
            counts = {k: sum(pos[str(p)] == k for p in new) for k in (2, 3, 4)}
            if counts[2] >= 3 and counts[3] >= 2 and counts[4] >= 1:
                xi = new
                bench.remove(sub)
                break
    cap = snap["captain"] if mins(snap["captain"]) > 0 else snap["vice"]
    total = sum(pts(p) for p in xi) + (pts(cap) if cap in xi else 0)
    return total, xi, cap


def update_performance(state, data):
    perf = {str(p["gw"]): p for p in state.get("performance", [])}
    for gw_s, snap in state.get("snapshots", {}).items():
        gw = int(gw_s)
        ev = data.event.get(gw)
        if not ev or (gw == data.next_gw) or (perf.get(gw_s, {}).get("final")):
            continue
        if parse_time(ev["deadline_time"]) > datetime.now(timezone.utc):
            continue
        try:
            live = get_live(data.season, gw, cacheable=ev["finished"] and ev["data_checked"])
        except requests.RequestException:
            continue
        if not live:
            continue
        total, xi, cap = gw_points(snap, live)
        top = max(xi, key=lambda p: live.get(p, {}).get("total_points", 0))
        perf[gw_s] = {
            "gw": gw, "predicted": snap["predicted"], "actual": total,
            "final": bool(ev["finished"] and ev["data_checked"]),
            "captain": snap["names"].get(str(cap), "?"),
            "captain_pts": live.get(cap, {}).get("total_points", 0) * 2,
            "top": snap["names"].get(str(top), "?"),
            "top_pts": live.get(top, {}).get("total_points", 0),
            "average": ev.get("average_entry_score"),
        }
    state["performance"] = sorted(perf.values(), key=lambda p: p["gw"])


# ------------------------------------------------------- équipes de managers
ENTRIES_DIR = os.path.join(DATA_DIR, "entries")
UI_FILE = os.path.join(DATA_DIR, "ui.json")
MAX_SAVED_ENTRIES = 8
CHIPS = {"wildcard": "Wildcard", "freehit": "Free Hit", "bboost": "Bench Boost",
         "3xc": "Triple Captain", "manager": "Assistant Manager"}


# ------------------------------------------------------- précision du modèle
# L'API ne donne que l'état actuel des joueurs : impossible de rejouer honnêtement
# les journées passées. On enregistre donc, jusqu'à chaque deadline, les xPts de
# TOUS les joueurs et leur forme FPL (référence naïve), puis on les compare aux
# points réels une fois la journée terminée.
PRED_DIR = os.path.join(DATA_DIR, "predictions")
POS_NAME = {1: "GK", 2: "DEF", 3: "MID", 4: "FWD"}


def record_predictions(data):
    """Réécrit à chaque mise à jour, donc figé de fait à la deadline."""
    if not data.next_gw:
        return
    preds = {str(pid): [round(data.xp[pid][0], 2), round(float(p["form"] or 0), 1),
                        p["element_type"]]
             for pid, p in data.players.items() if p["minutes"] > 0 or data.xp[pid][0] > 0}
    d = os.path.join(PRED_DIR, data.season)
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, "gw%d.json" % data.next_gw)
    with open(path + ".tmp", "w") as f:
        json.dump({"gw": data.next_gw, "recorded": datetime.now(timezone.utc).isoformat(),
                   "players": preds}, f, separators=(",", ":"))
    os.replace(path + ".tmp", path)


def _mae(pairs):
    return sum(abs(a - b) for a, b in pairs) / len(pairs) if pairs else None


def calibration(data):
    """Compare les prédictions enregistrées aux points réels des journées terminées.

    Pour chaque joueur ayant joué : écart moyen (MAE) du modèle et de la forme seule,
    biais par poste, points réels des 20 joueurs les mieux notés par chaque méthode,
    et le mélange modèle/forme qui aurait le mieux prédit (pour régler les poids)."""
    d = os.path.join(PRED_DIR, data.season)
    rows, per_gw = [], []
    for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        try:
            with open(os.path.join(d, name)) as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        gw = rec["gw"]
        ev = data.event.get(gw, {})
        if not ev.get("finished"):
            continue
        live = get_live(data.season, gw, cacheable=bool(ev.get("data_checked")))
        gw_rows = []
        for pid, (xp, form, pos) in rec["players"].items():
            st = live.get(int(pid))
            if st and st.get("minutes", 0) > 0:
                gw_rows.append((xp, form, st.get("total_points", 0), pos))
        if not gw_rows:
            continue
        rows += gw_rows
        top_m = sorted(gw_rows, key=lambda r: -r[0])[:20]
        top_f = sorted(gw_rows, key=lambda r: -r[1])[:20]
        per_gw.append({"gw": gw, "n": len(gw_rows),
                       "mae_model": round(_mae([(r[0], r[2]) for r in gw_rows]), 2),
                       "mae_form": round(_mae([(r[1], r[2]) for r in gw_rows]), 2),
                       "top_model": round(sum(r[2] for r in top_m) / len(top_m), 2),
                       "top_form": round(sum(r[2] for r in top_f) / len(top_f), 2)})
    if not rows:
        return None
    mixes = {a / 10: _mae([(a / 10 * r[0] + (1 - a / 10) * r[1], r[2]) for r in rows])
             for a in range(11)}
    bias = {}
    for pos in (1, 2, 3, 4):
        sub = [r for r in rows if r[3] == pos]
        if sub:
            bias[POS_NAME[pos]] = round(sum(r[0] - r[2] for r in sub) / len(sub), 2)
    return {
        "gws": [g["gw"] for g in per_gw], "n": len(rows),
        "mae_model": round(_mae([(r[0], r[2]) for r in rows]), 2),
        "mae_form": round(_mae([(r[1], r[2]) for r in rows]), 2),
        "bias": bias,
        "best_mix": min(mixes, key=mixes.get),
        "per_gw": per_gw,
    }


class EntryNotFound(Exception):
    pass


def entry_file(entry_id):
    return os.path.join(ENTRIES_DIR, "%d.json" % int(entry_id))


def fetch_entry_view(data, entry_id):
    """Équipe publique d'un manager FPL : composition et points de la dernière
    journée jouée, xPts de la prochaine et meilleur transfert conseillé."""
    entry_id = int(entry_id)
    try:
        info = fetch("entry/%d/" % entry_id)
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            raise EntryNotFound("Aucune équipe avec l'ID %d" % entry_id)
        raise
    gw = info.get("current_event") or data.current_gw
    if not gw:
        raise EntryNotFound("Cette équipe n'a encore joué aucune journée")
    picks = check_schema("picks", fetch("entry/%d/event/%d/picks/" % (entry_id, gw)))
    ev = data.event.get(gw, {})
    live = get_live(data.season, gw, cacheable=bool(ev.get("finished") and ev.get("data_checked")))

    # Remplacements automatiques déjà appliqués par FPL
    order = {p["element"]: p for p in picks["picks"]}
    for sub in picks.get("automatic_subs", []):
        a, b = order.get(sub["element_out"]), order.get(sub["element_in"])
        if a and b:
            a["position"], b["position"] = b["position"], a["position"]
            b["multiplier"], a["multiplier"] = max(a["multiplier"], 1), 0

    players = []
    for pk in sorted(picks["picks"], key=lambda p: p["position"]):
        pid = pk["element"]
        if pid not in data.players:
            continue
        role = "C" if pk["is_captain"] else "V" if pk["is_vice_captain"] else ""
        v = player_view(pid, data, role)
        st = live.get(pid, {})
        v.update({"slot": pk["position"], "multiplier": pk["multiplier"],
                  "gw_points": st.get("total_points", 0) * max(pk["multiplier"], 1),
                  "gw_minutes": st.get("minutes", 0)})
        players.append(v)

    squad = [p["id"] for p in players]
    hist = picks["entry_history"]
    out = {
        "id": entry_id, "name": info.get("name"),
        "manager": "%s %s" % (info.get("player_first_name", ""), info.get("player_last_name", "")),
        "region": info.get("player_region_name"),
        "overall_points": info.get("summary_overall_points"),
        "overall_rank": info.get("summary_overall_rank"),
        "gw": gw, "gw_points": hist.get("points"), "gw_rank": hist.get("rank"),
        "gw_finished": bool(ev.get("finished")),
        "transfers_cost": hist.get("event_transfers_cost", 0),
        "bench_points": hist.get("points_on_bench", 0),
        "chip": CHIPS.get(picks.get("active_chip"), picks.get("active_chip")),
        "bank": hist.get("bank", 0) / 10, "value": hist.get("value", 0) / 10,
        "xi": [p for p in players if p["slot"] <= 11],
        "bench": [p for p in players if p["slot"] > 11],
        "fetched": datetime.now(timezone.utc).isoformat(),
    }

    # Prochaine journée : meilleur onze, capitaine et transfert conseillé
    if data.next_gw and len(squad) == 15:
        xi, _bench = best_xi(squad, data, 0)
        cap = max(xi, key=lambda i: data.xp[i][0])
        out["next_gw"] = data.next_gw
        out["next_xpts"] = round(sum(data.xp[i][0] for i in xi) + data.xp[cap][0], 1)
        out["next_captain"] = data.players[cap]["web_name"]
        # Prix d'achat inconnus (non publics) : revente estimée au prix actuel
        t = best_transfer(squad, {}, hist.get("bank", 0), data)
        if t:
            t.update({"out_name": data.players[t["out"]]["web_name"],
                      "in_name": data.players[t["in"]]["web_name"],
                      "in_price": data.players[t["in"]]["now_cost"] / 10,
                      "in_code": data.players[t["in"]]["code"],
                      "out_code": data.players[t["out"]]["code"]})
            ensure_photo(data.players[t["in"]]["code"])
        out["suggestion"] = t
    for p in players:
        ensure_photo(p["code"])
    return out


def save_entry(view):
    os.makedirs(ENTRIES_DIR, exist_ok=True)
    path = entry_file(view["id"])
    with open(path + ".tmp", "w") as f:
        json.dump(view, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def load_entry(entry_id):
    try:
        with open(entry_file(entry_id)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def saved_entry_ids():
    try:
        with open(UI_FILE) as f:
            return [int(m["id"]) for m in json.load(f).get("managers", [])][:MAX_SAVED_ENTRIES]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def refresh_saved_entries(data):
    """Met à jour les équipes enregistrées dans l'onglet Managers."""
    for entry_id in saved_entry_ids():
        try:
            save_entry(fetch_entry_view(data, entry_id))
        except (EntryNotFound, requests.RequestException, KeyError, ValueError) as exc:
            log.warning("équipe %s non rafraîchie : %s", entry_id, exc)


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


def record_error(message):
    """Garde les dernières données affichables et note l'échec pour le widget."""
    log.error("mise à jour en échec : %s", message)
    state = load_state() or {}
    state["last_error"] = {"time": datetime.now(timezone.utc).isoformat(),
                           "message": message[:300]}
    save_state(state)


def player_view(pid, data, role=""):
    p = data.players[pid]
    rec = data.recent.get(pid, {})
    games = data.recent_team_games(p["team"])
    return {
        "id": pid, "code": p["code"], "name": p["web_name"],
        "full_name": "%s %s" % (p["first_name"], p["second_name"]),
        "team": data.teams[p["team"]]["short_name"], "team_name": data.teams[p["team"]]["name"],
        "pos": POS_NAME[p["element_type"]],
        "price": p["now_cost"] / 10, "status": p["status"],
        "chance": p["chance_of_playing_next_round"], "news": p["news"],
        "ownership": float(p["selected_by_percent"] or 0),
        "total_points": p["total_points"], "form": float(p["form"] or 0),
        "xp": data.xp[pid][0], "xp_next": data.xp[pid][1:HORIZON],
        "xp_all": data.xp[pid][:HORIZON], "gws": data.gws[:HORIZON],
        "breakdown": data.breakdown[pid], "fixtures": data.fixtures_view(pid),
        "fixtures_all": data.fixtures_view(pid, HORIZON),
        "history": rec.get("history", []),
        "recent_starts": "%d/%d" % (rec.get("starts", 0), games) if games else None,
        "price_alert": data.price_alert(p),
        "role": role,
    }


def new_state(data):
    squad = build_squad(data)
    return {"version": MODEL_VERSION, "season": data.season, "squad": squad,
            "purchase": {str(i): data.players[i]["now_cost"] for i in squad},
            "bank": data.budget - squad_cost(squad, data),
            "created_gw": data.next_gw, "last_transfer_gw": data.next_gw,
            "pending": None, "plan": [], "history": [],
            "snapshots": {}, "performance": []}


def _season_guard(state, data):
    """Nouvelle saison (les identifiants des joueurs changent) ou équipe invalide :
    on archive l'ancien état et on repart de zéro."""
    if not state or "squad" not in state:
        return None
    old = state.get("season")
    if old is None:
        state["season"] = data.season          # état antérieur au suivi de saison
        old = data.season
    invalid = any(int(pid) not in data.players for pid in state["squad"])
    if old != data.season or invalid:
        os.makedirs(DATA_DIR, exist_ok=True)
        tag = old if old != data.season else old + "-invalide"
        shutil.copy(STATE_FILE, os.path.join(DATA_DIR, "state-%s.json" % tag))
        return None
    return state


def update():
    cfg = load_config()
    apply_config(cfg)
    data = Data()
    state = load_state()
    now = datetime.now(timezone.utc)

    for t in data.teams.values():
        ensure_badge(t["code"])
    matches, table = build_matches(data), build_table(data)
    state = _season_guard(state, data) if state and "squad" in state else state

    if data.next_gw is None:
        state = state or {}
        state.update({"season_over": True, "updated": now.isoformat(), "season": data.season,
                      "matches": matches, "table": table})
        state.pop("last_error", None)
        save_state(state)
        return state

    # Nouveau modèle : on reconstruit l'équipe tant qu'aucun transfert n'a été joué
    if (not state or "squad" not in state
            or (state.get("version") != MODEL_VERSION and not state.get("history"))):
        keep = {k: state[k] for k in ("snapshots", "performance")
                if state and state.get("season") == data.season and k in state}
        state = new_state(data)
        state.update(keep)
    state.setdefault("purchase", {str(i): data.players[i]["now_cost"] for i in state["squad"]})
    state.setdefault("snapshots", {})
    state.setdefault("performance", [])
    state["version"] = MODEL_VERSION
    state.pop("season_over", None)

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

    def role(i):
        return "C" if i == captain else "V" if i == vice else ""

    def order(i):
        return (data.players[i]["element_type"], -data.xp[i][0])
    xi_pts = sum(data.xp[i][0] for i in xi) + data.xp[captain][0]

    # Onze figé pour la prochaine journée (réécrit jusqu'à la deadline)
    state["snapshots"][str(data.next_gw)] = {
        "xi": xi, "bench": bench, "captain": captain, "vice": vice,
        "predicted": round(xi_pts, 1),
        "pos": {str(i): data.players[i]["element_type"] for i in xi + bench},
        "names": {str(i): data.players[i]["web_name"] for i in xi + bench},
    }
    update_performance(state, data)
    record_predictions(data)
    state["calibration"] = calibration(data)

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
    state["season"] = data.season
    state["matches"] = matches
    state["table"] = table
    state["differentials"] = build_differentials(data, set(squad))
    state["config"] = cfg
    state["updated"] = now.isoformat()
    state.pop("last_error", None)
    save_state(state)
    refresh_saved_entries(data)
    return state


# ------------------------------------------------------------- notifications
def _load_notified():
    try:
        with open(NOTIFY_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def send_notification(title, body):
    icon = os.path.join(HERE, "icon.svg")
    try:
        r = subprocess.run(["notify-send", "-a", "FPL Widget", "-i", icon, title, body],
                           check=False, timeout=10, capture_output=True)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("notification « %s » impossible : %s", title, exc)
        return False
    if r.returncode != 0:                 # échec (pas de bus D-Bus…) : on réessaiera
        log.warning("notification « %s » refusée : %s", title,
                    r.stderr.decode(errors="replace").strip() or r.returncode)
        return False
    log.info("notification envoyée : %s", title)
    return True


def notify_due(state=None, cfg=None):
    """Envoie les alertes dues (une seule fois chacune) : deadline proche et
    baisse de prix probable cette nuit pour un joueur de l'équipe."""
    state = state or load_state()
    cfg = cfg or load_config()
    if not state or "view" not in state:
        return
    sent = _load_notified()
    changed = False
    v = state["view"]
    now = datetime.now(timezone.utc)

    if cfg["notifications"] and v.get("deadline"):
        left = (parse_time(v["deadline"]) - now).total_seconds()
        key = "deadline-%s-%d" % (state.get("season", ""), v["gw"])
        if 0 < left <= cfg["notify_hours"] * 3600 and key not in sent:
            h, m = divmod(int(left // 60), 60)
            t = state.get("pending")
            transfer = ("Transfert conseillé : %s → %s" % (t["out_name"], t["in_name"])
                        if t else "Aucun transfert conseillé")
            cap = next((p["name"] for p in v["xi"] if p.get("role") == "C"), "?")
            vice = next((p["name"] for p in v["xi"] if p.get("role") == "V"), "?")
            if send_notification("FPL · GW%d : deadline dans %dh%02d" % (v["gw"], h, m),
                                 "%s\nCapitaine : %s · Vice : %s" % (transfer, cap, vice)):
                sent[key] = now.isoformat()
                changed = True

    if cfg["price_alerts"]:
        falls = []
        for p in v["xi"] + v["bench"]:
            a = p.get("price_alert")
            if a and a["dir"] == "down" and a["offset"] == 0:
                key = "price-%s-%s" % (p["id"], a.get("date"))
                if key not in sent:
                    falls.append((key, p))
        if falls and send_notification(
                "FPL · baisse de prix probable cette nuit",
                "\n".join("%s (%s) : %.1f M → %.1f M"
                          % (p["name"], p["team"], p["price"], p["price"] - 0.1)
                          for _k, p in falls)):
            for key, _p in falls:
                sent[key] = now.isoformat()
            changed = True

    if changed:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(NOTIFY_FILE, "w") as f:
            json.dump(sent, f, indent=1)
