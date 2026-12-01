"""The Conference Shakedown: ten seasons of home court, spreads and totals, by league and gym.

Built from the CollegeBasketballData.com cache (box scores + closing lines, see cbbd.py).
Pregame closing lines only. Writes data/model/shakedown.json: our own aggregates (records,
averages, rates), never CBBD rows, so the no-raw-mirror term holds.

Definitions (all from the HOME team's side, non-neutral games only):
- Home edge (conference games): mean home margin in league games. A league plays a near
  round robin, so team strength mostly washes out and what is left is the home court.
- Line's home edge: mean closing home spread, flipped, over the same games. The gap between
  the two says whether the market priced the home floor too high or too low.
- Gym edge: (home conf margin - road conf margin) / 2 for one team, shrunk toward its
  league's edge by games played (k = 25), so a short sample can't top the board by luck.
- ATS: home cover rate, pushes out. O/U: over rate, pushes out. Both versus the close.

    python -m mac.cbbd shakedown 2017 2026
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timezone
from statistics import mean
from typing import Any

from . import cbbd
from .config import SHARED_DIR

OUT = SHARED_DIR / "model" / "shakedown.json"
SHRINK_K = 25


def _venues(season: int) -> dict[str, str]:
    out = {}
    for g in cbbd.cached("games", season) or []:
        v = g.get("venue")
        if isinstance(v, dict):
            v = v.get("name")
        if g.get("id") is not None and isinstance(v, str) and v:
            out[str(g["id"])] = v
    return out


def season_games(season: int) -> list[dict[str, Any]]:
    games = cbbd.games_from_team_boxes(cbbd.cached("teams", season) or [])
    d1 = cbbd.d1_ids(games)
    lines = cbbd.lines_by_game(cbbd.cached("lines", season) or [])
    venues = _venues(season)
    out = []
    for g in games:
        if g["home"]["id"] not in d1 or g["away"]["id"] not in d1:
            continue
        ln = dict(lines.get(g["id"]) or {})
        margin, total = g["home"]["pts"] - g["away"]["pts"], g["home"]["pts"] + g["away"]["pts"]
        # Some older feeds (teamrankings, numberfire) carry junk numbers: a 40-point miss on a total or a
        # 45-point miss on a spread is a bad line, not a game, so it is dropped rather than counted.
        if ln.get("total") is not None and (not 100 <= ln["total"] <= 200 or abs(total - ln["total"]) > 40):
            ln["total"] = None
        if ln.get("home_spread") is not None and (abs(ln["home_spread"]) > 45 or abs(margin + ln["home_spread"]) > 45):
            ln["home_spread"] = None
        out.append({
            "season": season, "id": g["id"], "neutral": g["neutral"], "conf_game": g["conference_game"],
            "post": (g.get("season_type") or "").lower() == "postseason",
            "h": g["home"]["id"], "a": g["away"]["id"], "hn": g["home"]["name"], "an": g["away"]["name"],
            "hc": g["home"]["conf"], "ac": g["away"]["conf"],
            "margin": g["home"]["pts"] - g["away"]["pts"], "total": g["home"]["pts"] + g["away"]["pts"],
            "spread": ln.get("home_spread"), "ou": ln.get("total"), "ou_book": ln.get("total_book"),
            "venue": venues.get(g["id"]),
        })
    return out


class Tally:
    """Running sums for one bucket (a league, a gym, a season)."""

    def __init__(self) -> None:
        self.n = 0
        self.wins = 0
        self.margin: list[float] = []
        self.line_edge: list[float] = []
        self.ats = [0, 0, 0]  # cover, fail, push
        self.ou = [0, 0, 0]   # over, under, push
        self.total_vs_close: list[float] = []
        self.lined = 0

    def add(self, g: dict[str, Any], sign: int = 1) -> None:
        m = sign * g["margin"]
        self.n += 1
        self.wins += m > 0
        self.margin.append(m)
        if g["spread"] is not None:
            self.lined += 1
            self.line_edge.append(-sign * g["spread"])
            cover = m + sign * g["spread"]
            self.ats[0 if cover > 0 else 1 if cover < 0 else 2] += 1
        if g["ou"] is not None:
            d = g["total"] - g["ou"]
            self.total_vs_close.append(d)
            self.ou[0 if d > 0 else 1 if d < 0 else 2] += 1

    def out(self) -> dict[str, Any]:
        r = lambda xs, k=2: round(mean(xs), k) if xs else None  # noqa: E731
        ats_n, ou_n = self.ats[0] + self.ats[1], self.ou[0] + self.ou[1]
        return {
            "games": self.n, "lined": self.lined, "wins": self.wins,
            "win_pct": round(self.wins / self.n, 3) if self.n else None,
            "edge": r(self.margin), "line_edge": r(self.line_edge),
            "ats": self.ats, "ats_pct": round(self.ats[0] / ats_n, 3) if ats_n else None,
            "ou": self.ou, "over_pct": round(self.ou[0] / ou_n, 3) if ou_n else None,
            "total_vs_close": r(self.total_vs_close),
        }


def build(lo: int, hi: int) -> dict[str, Any]:
    seasons = list(range(lo, hi + 1))
    conf_all: dict[str, Tally] = defaultdict(Tally)
    conf_season: dict[tuple[str, int], Tally] = defaultdict(Tally)
    nat_season: dict[int, Tally] = defaultdict(Tally)
    team_home: dict[str, Tally] = defaultdict(Tally)       # all home games, ATS/O-U at the gym
    team_road: dict[str, Tally] = defaultdict(Tally)
    team_home_conf: dict[str, list[float]] = defaultdict(list)
    team_road_conf: dict[str, list[float]] = defaultdict(list)
    team_meta: dict[str, dict[str, Any]] = {}
    coverage: dict[int, list[int]] = {}
    for s in seasons:
        games = season_games(s)
        diag: dict[str, list[float]] = defaultdict(list)
        for g in games:
            if g["ou"] is not None:
                diag[g["ou_book"] or "?"].append(g["total"] - g["ou"])
        print("totals check", s, {b: (len(x), round(mean(x), 2), sum(abs(v) > 40 for v in x)) for b, x in diag.items()}, flush=True)
        coverage[s] = [len(games), sum(g["spread"] is not None for g in games)]
        for g in games:
            for side, tid, name, conf in (("h", g["h"], g["hn"], g["hc"]), ("a", g["a"], g["an"], g["ac"])):
                m = team_meta.setdefault(tid, {"name": name, "confs": {}, "venues": defaultdict(int)})
                m["name"] = name
                m["confs"][s] = conf
            if g["neutral"]:
                continue
            if g["venue"]:
                team_meta[g["h"]]["venues"][g["venue"]] += 1
            team_home[g["h"]].add(g)
            team_road[g["a"]].add(g, -1)
            nat_season[s].add(g)
            if g["conf_game"] and g["hc"] and g["hc"] == g["ac"] and not g["post"]:
                conf_all[g["hc"]].add(g)
                conf_season[(g["hc"], s)].add(g)
                team_home_conf[g["h"]].append(g["margin"])
                team_road_conf[g["a"]].append(-g["margin"])

    confs = {}
    for c, t in sorted(conf_all.items()):
        row = t.out()
        row["by_season"] = {s: conf_season[(c, s)].out() for s in seasons if conf_season[(c, s)].n}
        confs[c] = row

    gyms = []
    for tid, home in team_home.items():
        meta = team_meta[tid]
        hc, rc = team_home_conf.get(tid, []), team_road_conf.get(tid, [])
        if home.n < 40 or len(hc) < 20 or len(rc) < 20:
            continue
        latest = max(meta["confs"])
        conf = meta["confs"][latest]
        raw = (mean(hc) - mean(rc)) / 2
        n = min(len(hc), len(rc))
        base = (confs.get(conf) or {}).get("edge") or 0.0
        shrunk = (raw * n + base * SHRINK_K) / (n + SHRINK_K)
        venue = max(meta["venues"].items(), key=lambda kv: kv[1])[0] if meta["venues"] else None
        gyms.append({
            "team": meta["name"], "id": tid, "conf": conf, "venue": venue,
            "gym_edge": round(shrunk, 2), "gym_edge_raw": round(raw, 2), "conf_games": [len(hc), len(rc)],
            "home": home.out(), "road": team_road[tid].out(),
            "seasons": sorted(meta["confs"]), "conf_history": {s: meta["confs"][s] for s in sorted(meta["confs"])},
        })
    gyms.sort(key=lambda r: -r["gym_edge"])

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source": cbbd.ATTRIBUTION, "seasons": seasons, "lines": "pregame closing lines",
        "coverage": coverage,
        "national": {s: nat_season[s].out() for s in seasons},
        "conferences": confs, "gyms": gyms,
    }


def main(lo: int, hi: int) -> dict[str, Any]:
    result = build(lo, hi)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1))
    nat = result["national"]
    for s in result["seasons"]:
        print(s, json.dumps({k: nat[s][k] for k in ("games", "edge", "line_edge", "ats_pct", "over_pct")}))
    print("conferences:", len(result["conferences"]), "gyms:", len(result["gyms"]))
    for g in result["gyms"][:10]:
        print(g["team"], g["conf"], g["gym_edge"], g["venue"])
    print("saved:", OUT)
    return result


# ---------------------------------------------------------------- the Desk's Shakedown tab

# Edition key -> the conference name CBBD uses. Power leagues ride along for the "All 32" view.
CBBD_CONF = {"mac": "MAC", "asun": "ASUN", "horizon": "Horizon", "mw": "Mountain West", "metro": "Metro",
             "bigwest": "Big West", "mvc": "MVC", "a10": "A-10", "pac12": "Pac-12", "wcc": "WCC", "american": "American",
             "sunbelt": "Sun Belt", "ivy": "Ivy", "caa": "CAA", "cusa": "CUSA", "socon": "SoCon", "bigsky": "Big Sky",
             "southland": "Southland", "summit": "Summit", "uac": "UAC", "bigsouth": "Big South", "ovc": "OVC",
             "americaeast": "Am. East", "patriot": "Patriot", "nec": "NEC", "meac": "MEAC", "swac": "SWAC"}
POWER = ("ACC", "Big Ten", "Big 12", "SEC", "Big East")
BAD_TOTAL_SEASONS: set[int] = set()  # seasons to leave out of over rates (2020-21 was, until the junk-line filter)


def load() -> dict[str, Any] | None:
    return json.loads(OUT.read_text()) if OUT.exists() else None


def _z(a: int, b: int) -> float:
    return ((a / (a + b)) - 0.5) / (0.25 / (a + b)) ** 0.5 if a + b else 0.0


ALIASES = {"UMass": "Massachusetts", "FGCU": "Florida Gulf Coast", "Queens": "Queens University", "IU Indy": "IU Indianapolis",
           "Cal Baptist": "California Baptist", "CSU Bakersfield": "Cal State Bakersfield", "CS Fullerton": "Cal State Fullerton",
           "CSUN": "Cal State Northridge", "UCSB": "UC Santa Barbara", "LMU": "Loyola Marymount", "FAU": "Florida Atlantic",
           "Penn": "Pennsylvania", "NC A&T": "North Carolina A&T", "FIU": "Florida International", "ETSU": "East Tennessee State",
           "Texas A&M-CC": "Texas A&M-Corpus Christi", "UTRGV": "UT Rio Grande Valley", "St. Thomas": "St. Thomas-Minnesota",
           "USC Upstate": "South Carolina Upstate", "SIUE": "SIU Edwardsville", "SEMO": "Southeast Missouri State",
           "American": "American University", "LIU": "Long Island University", "NC Central": "North Carolina Central",
           "Prairie View": "Prairie View A&M"}


def _norm(name: str) -> str:
    n = name.lower().replace("&", "and").replace("state", "st").replace("saint", "st").replace(".", "")
    return "".join(ch for ch in n if ch.isalnum())


def page_context(league: Any, leagues: list[Any]) -> dict[str, Any] | None:
    """Everything shakedown.html shows for one edition: the league board and this edition's gyms."""
    d = load()
    if not d:
        return None
    seasons = d["seasons"]
    by_conf = {v: lg for lg in leagues if (v := CBBD_CONF.get(lg.key))}
    rows = []
    for k, c in d["conferences"].items():
        lg = by_conf.get(k)
        if not lg and k not in POWER:
            continue
        ou = [0, 0]
        for s, x in c["by_season"].items():
            if int(s) not in BAD_TOTAL_SEASONS:
                ou[0] += x["ou"][0]
                ou[1] += x["ou"][1]
        a, f = c["ats"][0], c["ats"][1]
        rows.append({
            "key": k, "name": lg.short if lg else k, "path": lg.path if lg else None, "power": lg is None,
            "on": lg is not None and lg.key == league.key, "games": c["games"], "edge": c["edge"], "line": c["line_edge"],
            "gap": round(c["edge"] - c["line_edge"], 2), "ats": [a, f], "ats_pct": a / (a + f) if a + f else None,
            "z": _z(a, f), "ou": ou, "over_pct": ou[0] / sum(ou) if sum(ou) else None,
            "years": [c["by_season"].get(str(s), {}).get("edge") for s in seasons],
        })
    rows.sort(key=lambda r: -r["edge"])
    mids = [r for r in rows if not r["power"]]
    games = sum(r["games"] for r in mids)
    pooled = {
        "edge": sum(r["edge"] * r["games"] for r in mids) / games, "line": sum(r["line"] * r["games"] for r in mids) / games,
        "cover": sum(r["ats"][0] for r in mids), "fail": sum(r["ats"][1] for r in mids), "games": games,
    }
    conf_edge = {r["key"]: r["edge"] for r in rows}
    gyms_by_name = {_norm(g["team"]): g for g in d["gyms"]}
    gyms, missing = [], []
    for t in league.teams:
        g = gyms_by_name.get(_norm(ALIASES.get(t.short, t.short))) or gyms_by_name.get(_norm(t.name))
        if not g:
            missing.append(t.short)
            continue
        h = g["home"]
        a, f = h["ats"][0], h["ats"][1]
        gyms.append({"team": t.short, "key": t.key, "venue": g["venue"], "edge": g["gym_edge"], "conf": g["conf"],
                     "conf_edge": conf_edge.get(g["conf"]), "w": h["wins"], "l": h["games"] - h["wins"],
                     "ats": [a, f], "ats_pct": a / (a + f) if a + f else None, "z": _z(a, f), "ou": h["ou"][:2]})
    gyms.sort(key=lambda g: -g["edge"])
    here = next((r for r in rows if r["on"]), None)
    nat = [{"season": int(s), "edge": v["edge"], "line": v["line_edge"]} for s, v in d["national"].items()]
    return {"rows": rows, "pooled": pooled, "here": here, "gyms": gyms, "missing": missing, "national": nat,
            "first": seasons[0], "last": seasons[-1], "coverage": d["coverage"], "source": d["source"]}
