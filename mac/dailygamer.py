"""The Daily Gamer (Dec 2026): an on-demand prep kit for play-by-play voices, color analysts and beat writers.

"Build your prep. Own your voice." One page per upcoming game, games/<id>-gamer.html, next to the
preview and the printable notes. The page carries both teams' season as data (game results, every
player's box line per game, rotations from the play-by-play, lines and totals, crowds) and the
browser does the rest: dials for last N games, home or road, D-I or league only, per game, per 40 or
totals; tap a player for his log; a classic score sheet; and a print layout that saves as a PDF.

Everything comes from files the collector already keeps: every edition's schedule.json and
boxscores/ (ESPN), rosters.json, data/coaches.json and data/attendance/<last season>.json. A team
outside our 286 only shows the games it played against ours.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import today
from .leagues import ALL, ROOT

ATT_FILE = ROOT / "data" / "attendance" / "2025-26.json"


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


@lru_cache(maxsize=1)
def _index() -> dict[str, Any]:
    """Every edition's finished games, box scores, rosters and team keys, read once per build."""
    games: dict[str, dict[str, Any]] = {}
    boxes: dict[str, dict[str, Any]] = {}
    rosters: dict[str, list[dict[str, Any]]] = {}
    teams: dict[str, Any] = {}
    leagues: dict[str, str] = {}
    for lg in ALL.values():
        for t in lg.teams:
            teams[t.espn_id] = t
            leagues[t.espn_id] = lg.short
        d = lg.data_dir
        for g in (_read(d / "schedule.json") or {}).get("games", []):
            if g.get("completed") and g["home"].get("score") is not None:
                games[g["game_id"]] = g
        bd = d / "boxscores"
        if bd.exists():
            for p in bd.glob("*.json"):
                b = _read(p)
                # A game between two editions is stored twice; keep the copy that has the rotations.
                if b and not (b["game_id"] in boxes and "rotation" in boxes[b["game_id"]] and "rotation" not in b):
                    boxes[b["game_id"]] = b
        for key, plist in ((_read(d / "rosters.json") or {}).get("rosters") or {}).items():
            rosters[key] = plist
    coaches = (_read(ROOT / "data" / "coaches.json") or {}).get("coaches") or {}
    att = (_read(ATT_FILE) or {}).get("teams") or {}
    by_team: dict[str, list[str]] = {}
    for gid, g in games.items():
        for side in ("home", "away"):
            by_team.setdefault(g[side].get("espn_id"), []).append(gid)
    return {"games": games, "boxes": boxes, "rosters": rosters, "teams": teams, "leagues": leagues,
            "coaches": coaches, "att": att, "by_team": by_team}


def _team_games(tid: str, before: str, ix: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]], dict[str, str]]:
    games, logs, names = [], {}, {}
    for gid in ix["by_team"].get(tid, []):
        g = ix["games"][gid]
        if (g.get("date") or "") >= before:
            continue
        me, op = (g["home"], g["away"]) if g["home"].get("espn_id") == tid else (g["away"], g["home"])
        site = "N" if g.get("neutral_site") else ("H" if me is g["home"] else "A")
        pf, pa = int(me["score"]), int(op["score"])
        ot = ix["teams"].get(op.get("espn_id"))
        row: dict[str, Any] = {"id": gid, "date": g["date"][:10], "opp": ot.short if ot else today.school(op.get("name")),
                               "oppAbbr": op.get("abbr") or "", "site": site, "conf": bool(g.get("conference_game")),
                               "d1": op.get("espn_id") in ix["teams"], "pf": pf, "pa": pa, "wl": "W" if pf > pa else "L"}
        b = ix["boxes"].get(gid)
        if b:
            row["att"] = b.get("attendance") or None
            ln = b.get("espn_line") or {}
            if ln.get("home_spread") is not None:
                sp = float(ln["home_spread"]) if me is g["home"] else -float(ln["home_spread"])
                row["spread"] = sp
                m = pf - pa + sp
                row["ats"] = "W" if m > 0 else ("L" if m < 0 else "P")
                row["d1"] = True  # a posted line means a D-I opponent
            if ln.get("total") is not None:
                row["total"] = float(ln["total"])
                t = pf + pa - row["total"]
                row["ou"] = "O" if t > 0 else ("U" if t < 0 else "P")
            ls = b.get("linescores") or {}
            if ls.get(tid) and ls.get(op.get("espn_id")):
                row["halves"], row["oppHalves"] = ls[tid][:2], ls[op["espn_id"]][:2]
            rot = (b.get("rotation") or {}).get(tid)
            if rot:
                row["rotation"] = rot
            for p in b.get("players", []):
                if p.get("team_espn_id") != tid or p.get("dnp") or not p.get("min"):
                    continue
                names[p["espn_id"]] = p.get("name") or ""
                logs.setdefault(p["espn_id"], []).append({
                    "g": gid, "gs": bool(p.get("starter")), **{k: p.get(k) or 0 for k in
                    ("min", "pts", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "reb", "oreb", "ast", "to", "stl", "blk", "pf")}})
        games.append(row)
    games.sort(key=lambda r: r["date"])
    order = {r["id"]: i for i, r in enumerate(games)}
    for L in logs.values():
        L.sort(key=lambda x: order.get(x["g"], 0))
    return games, logs, names


def side(t: dict[str, Any], before: str) -> dict[str, Any]:
    ix = _index()
    tid = t.get("espn_id")
    team = ix["teams"].get(tid)
    games, logs, names = _team_games(tid, before, ix)
    roster = {}
    for p in ix["rosters"].get(team.key, []) if team else []:
        roster[p["espn_id"]] = {"name": p.get("name"), "jersey": p.get("jersey"), "cl": p.get("class"),
                                "ht": p.get("height"), "pos": p.get("position"), "home": p.get("hometown")}
    for pid, n in names.items():
        roster.setdefault(pid, {"name": n})
    att = None
    if team:
        last = ix["att"].get(team.key) or {}
        home = [{"date": g["date"], "opp": g["opp"], "att": g["att"]} for g in games if g["site"] == "H" and g.get("att")]
        att = {"arena": last.get("arena"), "last_avg": last.get("avg"), "last_n": last.get("games"), "this": home}
    return {"id": tid, "ours": bool(team), "name": team.short if team else (t.get("name") or ""), "abbr": t.get("abbr") or "",
            "color": team.color if team else "#555555", "league": ix["leagues"].get(tid, ""),
            "coach": (ix["coaches"].get(team.key) or {}).get("name") if team else None,
            "games": games, "logs": logs, "roster": roster, "attendance": att}


def town_photo(espn_id: str | None) -> dict[str, Any] | None:
    """The home team's town photo from the newsstand covers (public domain or free-licensed, credited), for a faint underlay."""
    from . import covers, towns
    team = _index()["teams"].get(espn_id)
    tl = towns.team_link(team.key) if team else None
    if not tl:
        return None
    slug = tl["href"].rsplit("/", 1)[-1][:-5]
    ph = covers.load().get(slug)
    if not ph or not ph.get("file"):
        return None
    return {"src": f"static/covers/{ph['file']}", "title": ph.get("title"), "year": ph.get("year"), "credit": ph.get("credit"),
            "source": ph.get("source"), "town": tl["label"], "href": tl["href"]}


def context(g: dict[str, Any], league_short: str) -> dict[str, Any]:
    """What games/<id>-gamer.html needs: the game, and both sides' seasons up to tip."""
    before = g.get("date") or "9999"
    away, home = side(g["away"], before), side(g["home"], before)
    photo = town_photo(g["home"].get("espn_id"))
    data = {"photo": photo, "game": {"id": g["game_id"], "date": g.get("date"), "venue": g.get("venue"), "city": g.get("venue_city"),
                     "state": g.get("venue_state"), "neutral": bool(g.get("neutral_site")), "conf": bool(g.get("conference_game")),
                     "tv": ", ".join(b["name"] for b in (g.get("broadcasts") or [])[:3]), "league": league_short},
            "away": away, "home": home}
    return {"data": data, "json": json.dumps(data, separators=(",", ":")).replace("</", "<\\/"),
            "has_any": bool(away["games"] or home["games"])}
