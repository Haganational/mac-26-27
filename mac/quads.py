"""Quad records: the selection committee's sorting tool (Matthew, Dec 1 2026).

Every D-I game is sorted by the opponent's current NET rank and where it was played:

    Quad 1   home 1-30     neutral 1-50     away 1-75
    Quad 2   home 31-75    neutral 51-100   away 76-135
    Quad 3   home 76-160   neutral 101-200  away 136-240
    Quad 4   everything below that

Quads move with the NET, so they are recomputed from the current NET every run. Needs this season's NET
(mac.atlarge); until it's out, nothing is shown. NET school names ("Southern Ill.", "LMU (CA)") are matched to
ESPN team ids through data/rankings/espn_d1.json.

    python -m mac.quads          # write data/rankings/quads.json
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .config import SEASON, SHARED_DIR

ESPN_D1 = SHARED_DIR / "rankings" / "espn_d1.json"
OUT = SHARED_DIR / "rankings" / "quads.json"

# (home, neutral, away) upper bounds for quads 1-3; anything past the Q3 bound is Q4.
CUTS = ((30, 50, 75), (75, 100, 135), (160, 200, 240))
SITE = {"home": 0, "neutral": 1, "away": 2}

_ABBR = {"fla": "florida", "tenn": "tennessee", "mich": "michigan", "ky": "kentucky", "ill": "illinois",
         "colo": "colorado", "ark": "arkansas", "caro": "carolina", "wash": "washington", "mo": "missouri",
         "la": "louisiana", "ga": "georgia", "ariz": "arizona", "ala": "alabama", "ind": "indiana",
         "conn": "connecticut", "val": "valley", "col": "college"}

# NET name (normalized) -> ESPN id, where the spellings are too far apart to match.
ALIASES = {
    "stjohnsny": "2599", "stmarysca": "2608", "miamifl": "2390", "miamioh": "193", "southerncalifornia": "30",
    "stthomasmn": "2900", "utrgv": "292", "collegeofcharleston": "232", "lmuca": "2351", "aandmcorpuschristi": "357",
    "queensnc": "2511", "neworleans": "2443", "sanjosest": "23", "centralconnecticutst": "2115",
    "southeasternlouisiana": "2545", "uscupst": "2908", "csubakersfield": "2934", "armywestpoint": "349",
    "alcorn": "2016", "mississippivalley": "2400", "lamar": "2320", "southern": "2582",
}


def norm(s: str) -> str:
    s = re.sub(r"\b([a-z]+)\.", lambda m: _ABBR.get(m.group(1), m.group(1)), s.lower())
    s = (s.replace("&", "and").replace("saint ", "st ").replace("state", "st")
          .replace(" university", "").replace("southern u", "southern"))
    return re.sub(r"[^a-z0-9]", "", s)


def espn_index(path: Path = ESPN_D1) -> dict[str, str]:
    teams = json.loads(path.read_text())["teams"] if path.exists() else {}
    idx: dict[str, str] = {}
    for eid, t in teams.items():
        for k in (t["location"], t["short"], t["abbr"]):
            idx.setdefault(norm(k), eid)
    return idx


def net_by_espn(net: dict[str, Any] | None, idx: dict[str, str] | None = None, now: int = SEASON) -> dict[str, int]:
    """{ESPN team id: NET rank} for this season's NET, all of D-I."""
    if not net or net.get("season") != now:
        return {}
    idx = idx if idx is not None else espn_index()
    out = {}
    for row in net.get("teams", []):
        n = norm(row["school"])
        eid = ALIASES.get(n) or idx.get(n)
        if eid:
            out[eid] = row["rank"]
    return out


def quad(opp_net: int, site: str) -> int:
    i = SITE[site]
    for q, cut in enumerate(CUTS, 1):
        if opp_net <= cut[i]:
            return q
    return 4


def records(games: list[dict[str, Any]], net: dict[str, int]) -> dict[str, dict[str, Any]]:
    """{ESPN id: {"q": [[w, l] x4], "games": [...]}} over finished games against ranked D-I opponents."""
    out: dict[str, dict[str, Any]] = {}
    for g in games:
        h, a = g.get("home") or {}, g.get("away") or {}
        if h.get("pts") is None or a.get("pts") is None or h["pts"] == a["pts"]:
            continue
        for me, opp, site in ((h, a, "neutral" if g.get("neutral") else "home"),
                              (a, h, "neutral" if g.get("neutral") else "away")):
            rank = net.get(str(opp.get("id")))
            if rank is None:
                continue
            q = quad(rank, site)
            rec = out.setdefault(str(me["id"]), {"q": [[0, 0] for _ in range(4)], "games": []})
            won = me["pts"] > opp["pts"]
            rec["q"][q - 1][0 if won else 1] += 1
            rec["games"].append({"date": (g.get("date") or "")[:10], "opp": opp.get("name", ""), "opp_net": rank,
                                 "site": site, "q": q, "w": won, "score": f"{me['pts']}-{opp['pts']}"})
    return out


def fmt(q: list[int]) -> str:
    return f"{q[0]}-{q[1]}"


def build(net: dict[str, Any] | None = None, games_path: Path | None = None, out: Path = OUT) -> str:
    from .atlarge import load_net
    net = net if net is not None else load_net()
    ranks = net_by_espn(net)
    if not ranks:
        return "quads: no NET for this season yet"
    games_path = games_path or SHARED_DIR / "ncaa" / f"games-{SEASON}.json"
    games = json.loads(games_path.read_text()).get("games", []) if games_path.exists() else []
    recs = records(games, ranks)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"season": SEASON, "net_through": net.get("through", ""), "matched": len(ranks),
                               "teams": recs}, indent=0) + "\n")
    return f"quads: {len(recs)} teams, NET matched {len(ranks)}/{len(net.get('teams', []))}"


def load(path: Path = OUT) -> dict[str, list[list[int]]]:
    """{ESPN id: [[w, l] x4]} for this season, or {}."""
    if not path.exists():
        return {}
    d = json.loads(path.read_text())
    return {k: v["q"] for k, v in d.get("teams", {}).items()} if d.get("season") == SEASON else {}


if __name__ == "__main__":
    print(build())
