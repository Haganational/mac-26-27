"""Game reports: a real wire-style story for every final (Matthew, Dec 6 2026).

"Can we beef up our game summaries without being too heavy? ... A real game report, runs, etc."

Three parts, and only the middle one is a language model:

  1. fact_sheet()  everything the story may say, worked out here from data we already hold: the
                   box score, ESPN's scoring plays in the book (key "e", see mac/moments.py), each
                   team's earlier games, the schedule (records, what's next) and last season's crowds.
  2. a writer      reads only the fact sheet and writes a headline and six to nine short paragraphs
                   in a beat writer's voice (STYLE below). Claude through the Anthropic API, or the
                   free Gemini key, picked by REPORT_WRITER; "off" (the default) writes nothing.
  3. check()       every number in the draft must be in the fact sheet, and the stock phrases Matthew
                   bans never get through. A draft that fails twice is thrown away, and the page keeps
                   the box-score recap from mac/gamer.py, so a wrong number never goes live.

Reports are written once, right after the final, and kept in data/reports/<game id>.json, so a page
build never waits on a writer and a game is never paid for twice. The crowd line (attendance well
under the arena's average last season) is plain arithmetic and runs with or without a writer.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from . import moments
from .config import SHARED_DIR

ET = ZoneInfo("America/New_York")
REPORTS_DIR = SHARED_DIR / "reports"
CROWDS_PATH = SHARED_DIR / "attendance" / "2025-26.json"
CROWD_FLAG = 0.70  # a crowd under 70% of last season's average gets a line
VERSION = 4  # bump when the fact sheet changes shape enough that old reports should be rewritten
MAX_AGE_DAYS = 3  # never backfill the season: only finals this recent get a report
WAIT_FOR_PBP_DAYS = 1.5  # until then a final without the book's play-by-play waits rather than run without its flow
DEFAULT_MAX_PER_RUN = 12
DEFAULT_MAX_SECONDS = 150  # per process: a run renders 28 editions, so the writer gets a slice of each, not the whole hour

# ---------------------------------------------------------------- the crowd line

_crowds: dict[str, Any] | None = None


def crowds(path: Path = CROWDS_PATH) -> dict[str, dict[str, Any]]:
    global _crowds
    if _crowds is None:
        try:
            _crowds = json.loads(path.read_text()).get("teams", {})
        except (OSError, ValueError):
            _crowds = {}
    return _crowds


def crowd(attendance: Any, home_key: str | None, home_name: str, neutral: bool = False,
          table: dict[str, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """Tonight's announced crowd against the home team's average home crowd last season."""
    if neutral or not home_key:
        return None
    try:
        att = int(attendance)
    except (TypeError, ValueError):
        return None
    avg = ((table if table is not None else crowds()).get(home_key) or {}).get("avg")
    if not avg or att <= 0:
        return None
    pct = round(100 * att / avg)
    r = att / avg
    words = ("well under half of" if r < 0.45 else "about half of" if r < 0.55 else "under two-thirds of" if r < 0.64
             else "about two-thirds of" if r < 0.72 else "below" if r < 0.93 else "about the same as" if r < 1.08
             else "above" if r < 1.4 else "about half again" if r < 1.65 else "nearly twice" if r < 1.95
             else "about twice" if r < 2.2 else "more than twice")
    return {"attendance": att, "last_season_avg": avg, "pct_of_avg": pct, "team": home_name,
            "in_words": f"{words} last season's average", "thin": att < CROWD_FLAG * avg}


def crowd_line(c: dict[str, Any] | None) -> str | None:
    """One plain sentence when the crowd was thin, else None."""
    if not c or not c.get("thin"):
        return None
    pct = c["pct_of_avg"]
    if pct <= 40:
        share = "well under half of"
    elif pct <= 55:
        share = "about half of"
    elif pct <= 62:
        share = "under two-thirds of"
    else:
        share = "about two-thirds of"
    return (f"The announced crowd of {c['attendance']:,} was {share} {c['team']}'s average home crowd last season, "
            f"{c['last_season_avg']:,}.")


# ---------------------------------------------------------------- the fact sheet


def _clock(t: float, per: int) -> str:
    left = max(0.0, moments.period_end(per) - t)
    name = {1: "first half", 2: "second half"}.get(per, "overtime" if per == 3 else f"overtime {per - 2}")
    return f"{int(left // 60)}:{int(left % 60):02d} left in the {name}"


def _left(t: float, end: float) -> str:
    left = max(0.0, end - t)
    return f"{int(left // 60)}:{int(left % 60):02d}" if left >= 60 else f"{int(round(left))} seconds"


def _runs(ev: list[dict[str, Any]], names: dict[str, str], side_of: dict[str, str]) -> list[dict[str, Any]]:
    """Every spurt where one side outscored the other by 8 or more while giving up 3 or fewer."""
    pts = []
    prev = (0, 0)
    for e in ev:
        pts.append((e, e["h"] - prev[0], e["a"] - prev[1]))
        prev = (e["h"], e["a"])
    out = []
    for s in ("home", "away"):
        i = 0
        while i < len(pts):
            first = pts[i][1] if s == "home" else pts[i][2]
            best = None
            us = them = 0
            if first > 0:
                for j in range(i, len(pts)):
                    _, dh, da = pts[j]
                    u, o = (dh, da) if s == "home" else (da, dh)
                    us, them = us + u, them + o
                    if them > 3:
                        break
                    if us - them >= 8 and (best is None or us - them >= best[2] - best[3]):
                        best = (i, j, us, them)
            if best:
                i0, j0, u, o = best
                e0, e1 = pts[i0][0], pts[j0][0]
                before = (ev[i0 - 1]["h"], ev[i0 - 1]["a"]) if i0 else (0, 0)
                who = []
                for k in range(i0, j0 + 1):
                    pid = pts[k][0].get("pid")
                    n = names.get(str(pid)) if pid else None
                    if n and side_of.get(str(pid)) == s and n not in who:
                        who.append(n)
                out.append({"_i": i0, "team": s, "run": f"{u}-{o}", "started": _clock(e0["t"], e0["per"]),
                            "ended": _clock(e1["t"], e1["per"]),
                            "score_before_home_away": f"{before[0]}-{before[1]}",
                            "score_after_home_away": f"{e1['h']}-{e1['a']}", "scorers": who})
                i = j0 + 1
            else:
                i += 1
    out.sort(key=lambda r: r.pop("_i"))
    return out


def _flow(bg: dict[str, Any], names: dict[str, str], side_of: dict[str, str]) -> dict[str, Any] | None:
    ev = bg.get("events") or []
    if len(ev) < 10:
        return None
    last_per = max(e["per"] for e in ev)
    end = moments.period_end(last_per)

    def at(t: float) -> str:
        h = a = 0
        for e in ev:
            if e["t"] <= t:
                h, a = e["h"], e["a"]
        return f"{h}-{a}"

    marks = {"halftime": at(1200)}
    for m in (4, 8, 12, 16):
        marks[f"{20 - m}:00 left in the first half"] = at(m * 60)
        marks[f"{20 - m}:00 left in the second half"] = at(1200 + m * 60)
    for s in (300, 180, 120, 60, 30):
        if end - s > 1200:
            marks[f"{_left(end - s, end)} left in regulation" if last_per == 2 else f"{_left(end - s, end)} left in the last overtime"] = at(end - s)
    if last_per > 2:
        marks["end of regulation"] = at(2400)
    m = moments.analyze(bg) or {}
    closing = []
    for e in ev:
        if end - e["t"] <= 300 or (last_per > 2 and e["per"] > 2):
            pid = str(e.get("pid") or "")
            prev_i = ev.index(e) - 1
            p = ev[prev_i] if prev_i >= 0 else {"h": 0, "a": 0}
            team = "home" if e["h"] > p["h"] else "away"
            closing.append({"time": _clock(e["t"], e["per"]), "team": team, "player": names.get(pid),
                            "play": moments.KINDS.get(e["kind"], "basket"), "score_home_away": f"{e['h']}-{e['a']}"})
    # The loser's last lead, the winner's go-ahead for good, longest scoreless-from-the-field stretches.
    win = m.get("winner")
    last_lead = None
    if win:
        for e in ev:
            d = e["h"] - e["a"]
            if (d < 0 if win == "home" else d > 0):
                last_lead = {"time": _clock(e["t"], e["per"]), "score_home_away": f"{e['h']}-{e['a']}",
                             "player": names.get(str(e.get("pid") or ""))}
    fg = m.get("for_good") or {}
    drought = {s: {"minutes": round(d["secs"] / 60, 1), "where": d["where"]}
               for s, d in (m.get("drought") or {}).items() if d.get("secs", 0) >= 240}
    return {
        "score_by_checkpoint_home_away": marks,
        "lead_changes": m.get("lead_changes"), "ties": m.get("ties"),
        "largest_lead": m.get("max_lead"),
        "ahead_for_good": ({"team": fg.get("side"), "player": fg.get("who"), "play": fg.get("shot"),
                            "time": _clock(fg["t"], fg["per"]), "score_home_away": f"{fg['h']}-{fg['a']}",
                            "was": fg.get("was")} if fg else None),
        "losers_last_lead": last_lead,
        "runs": _runs(ev, names, side_of),
        "field_goal_droughts_4min_plus": drought or None,
        "last_five_minutes": closing,
    }


def _player_rows(players: list[dict[str, Any]], halves: dict[str, list[int]], before: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for p in players:
        if p.get("dnp") or not p.get("min"):
            continue
        pid = str(p.get("espn_id"))
        r = {"name": p["name"], "min": p.get("min"), "pts": p.get("pts"),
             "fg": f"{p.get('fgm')}-{p.get('fga')}", "3pt": f"{p.get('tpm')}-{p.get('tpa')}",
             "ft": f"{p.get('ftm')}-{p.get('fta')}", "reb": p.get("reb"), "oreb": p.get("oreb"),
             "ast": p.get("ast"), "stl": p.get("stl"), "blk": p.get("blk"), "to": p.get("to"), "fouls": p.get("pf"),
             "starter": bool(p.get("starter"))}
        h = halves.get(pid)
        if h:
            r["pts_first_half"], r["pts_second_half_and_ot"], r["pts_last_5_min"] = h
        b = before.get(pid)
        if b and b["games"] >= 3:
            r["season_avg_pts_coming_in"] = b["avg"]
            r["season_high_coming_in"] = b["high"]
            if (p.get("pts") or 0) > b["high"]:
                r["season_high_tonight"] = True
        rows.append(r)
    rows.sort(key=lambda r: -(r["pts"] or 0))
    return rows


def _halves(bg: dict[str, Any] | None) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    ev = (bg or {}).get("events") or []
    if not ev:
        return out
    end = moments.period_end(max(e["per"] for e in ev))
    prev = {"h": 0, "a": 0}
    for e in ev:
        pts = (e["h"] - prev["h"]) + (e["a"] - prev["a"])
        prev = e
        pid = e.get("pid")
        if not pid:
            continue
        row = out.setdefault(str(pid), [0, 0, 0])
        row[0 if e["per"] == 1 else 1] += pts
        if end - e["t"] <= 300:
            row[2] += pts
    return out


_D1: dict[str, str] | None = None


_NUM = {2: "two", 3: "three", 4: "four", 5: "five"}


def _coming_in(form: list[str]) -> str | None:
    """The streak a team carried into tonight, in words, so the model doesn't have to read it off the list."""
    res = [re.search(r": ([WL]) ", f).group(1) for f in form if re.search(r": ([WL]) ", f)]
    if not res:
        return None
    last, n = res[-1], 1
    while n < len(res) and res[-1 - n] == last:
        n += 1
    word = "won" if last == "W" else "lost"
    if n == 1:
        return f"had {word} its last game"
    return f"had {word} {_NUM.get(n, n)} straight"


def _d1_short(espn_id: Any) -> str:
    """School name for any D-I team (the book only carries ESPN's abbreviation): 'Arizona', 'Ohio State'."""
    global _D1
    if _D1 is None:
        from .ncaa import load_d1_teams
        from .config import LEAGUES
        _D1 = {k: re.sub(r" St$", " State", v.get("short") or "") for k, v in load_d1_teams().items()}
        _D1.update({str(t.espn_id): t.short for lg in LEAGUES.values() for t in lg.teams})
    return _D1.get(str(espn_id), "")


def _abbrs() -> set[str]:
    """ESPN abbreviations that aren't how anyone writes the school (ARIZ, PROV; not UCLA, BYU, VCU)."""
    from .ncaa import load_d1_teams
    _d1_short("")
    return {v["abbr"] for k, v in load_d1_teams().items()
            if v.get("abbr") and v["abbr"].lower() != (_D1 or {}).get(k, "").lower()
            and v["abbr"] not in ("UCLA", "USC", "BYU", "VCU", "UAB", "UNLV", "SMU", "LSU", "TCU", "UCF", "UTEP",
                                  "UTSA", "UIC", "UMBC", "NJIT", "FIU", "FAU", "ETSU", "SIUE", "VMI", "MTSU", "FDU",
                                  "UNCW", "UNCG", "UNCA", "UNC", "NC", "SC", "IU", "ME", "MD", "OU", "UK", "UT")}


def _form(espn_id: str, before: str, games: list[dict[str, Any]], abbr_name: dict[str, str],
          sched: dict[str, dict[str, Any]] | None = None) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Last five results (from the book: D-I games) and each player's scoring coming in."""
    mine = sorted((g for g in games if g["date"] < before and any(str(t["espn_id"]) == espn_id for t in g["teams"])),
                  key=lambda g: g["date"])
    form = []
    for g in mine[-5:]:
        ev = g.get("events") or []
        me = next(t for t in g["teams"] if str(t["espn_id"]) == espn_id)
        op = next((t for t in g["teams"] if str(t["espn_id"]) != espn_id), None)
        if not ev or not op:
            continue
        f = ev[-1]
        us, them = (f["h"], f["a"]) if me["home_away"] == "home" else (f["a"], f["h"])
        try:
            d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET)
            day = f"{d.strftime('%b')}. {d.day}" if d.month != 5 else f"May {d.day}"
        except ValueError:
            day = ""
        sg = (sched or {}).get(str(g.get("game_id"))) or {}
        opp = abbr_name.get(op["abbr"]) or _d1_short(op["espn_id"]) or "a non-Division I opponent"
        for side in ("home", "away"):
            t = sg.get(side) or {}
            if str(t.get("espn_id")) == str(op["espn_id"]) and t.get("name"):
                opp = abbr_name.get(t["name"], t["name"])
        sc = f"{max(us, them)}-{min(us, them)}"  # winner's score first, the way a story writes it
        line = f"{day}: {'W' if us > them else 'L'} {sc} {'vs.' if me['home_away'] == 'home' else 'at'} {opp}"
        if g.get("neutral_site"):
            line = f"{day}: {'W' if us > them else 'L'} {sc} vs. {opp}, neutral site" + (
                f" in {sg['venue_city']}" if sg.get("venue_city") else "")
        form.append(line)
    pts: dict[str, list[int]] = {}
    for g in mine:
        for p in g["players"]:
            if str(p.get("team_espn_id")) == espn_id and not p.get("dnp") and p.get("pts") is not None and p.get("min"):
                pts.setdefault(str(p["espn_id"]), []).append(p["pts"])
    before_ = {pid: {"games": len(v), "avg": round(sum(v) / len(v), 1), "high": max(v)} for pid, v in pts.items()}
    return form, before_


def _record(key: str | None, upto: str, gid: str, schedule: list[dict[str, Any]]) -> dict[str, Any] | None:
    """W-L and conference W-L through this game, from the edition's own schedule (only teams in it)."""
    if not key:
        return None
    w = l = cw = cl = 0
    streak = []
    for g in sorted(schedule, key=lambda x: x.get("date") or ""):
        if not g.get("completed") or (g.get("date") or "") > upto:
            continue
        side = "home" if g["home"].get("key") == key else "away" if g["away"].get("key") == key else None
        if not side:
            continue
        other = "away" if side == "home" else "home"
        us, them = g[side].get("score"), g[other].get("score")
        if us is None or them is None:
            continue
        won = us > them
        w, l = w + won, l + (not won)
        if g.get("conference_game"):
            cw, cl = cw + won, cl + (not won)
        streak.append("W" if won else "L")
        if str(g.get("game_id")) == gid:
            break
    if not streak:
        return None
    before = _coming_in([f": {x} " for x in streak[:-1]]) if len(streak) > 1 else None
    n = 1
    while n < len(streak) and streak[-1 - n] == streak[-1]:
        n += 1
    return {"overall": f"{w}-{l}", "conference": f"{cw}-{cl}" if cw or cl else None,
            "streak": f"{'won' if streak[-1] == 'W' else 'lost'} {n} straight" if n >= 2 else None,
            "coming_in": before}


def _next(key: str | None, after: str, schedule: list[dict[str, Any]], names: dict[str, str]) -> str | None:
    if not key:
        return None
    later = sorted((g for g in schedule if (g.get("date") or "") > after and key in (g["home"].get("key"), g["away"].get("key"))),
                   key=lambda g: g["date"])
    if not later:
        return None
    g = later[0]
    home = g["home"].get("key") == key
    opp = g["away"] if home else g["home"]
    try:
        d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET)
        day = d.strftime("%A, %b. ") + str(d.day)
    except ValueError:
        day = ""
    where = "at a neutral site" if g.get("neutral_site") else ("at home" if home else "on the road")
    return f"{names.get(opp.get('name') or '', opp.get('name'))} {where}, {day}"


def _lead_first(x: Any, home: str, away: str) -> Any:
    """Turn the flow's home-away scores ("67-71") into how a story says them, leader first and named
    ("71-67 Providence", "71-71 tied"): Haiku copied home-away order straight into its stories."""
    if isinstance(x, list):
        return [_lead_first(v, home, away) for v in x]
    if not isinstance(x, dict):
        return x
    out = {}
    side = {"home": home, "away": away}
    for k, v in x.items():
        if k in ("team", "side") and v in side:  # the model mixed up which side "home" was
            out[k] = side[v]
            continue
        if k in side and len(x) <= 2 and set(x) <= {"home", "away"}:  # {"home": 11, "away": 13}
            out[side[k]] = _lead_first(v, home, away)
            continue
        if k.endswith("_home_away"):
            k = k[: -len("_home_away")]
            if isinstance(v, dict):
                v = {kk: _say(vv, home, away) for kk, vv in v.items()}
            else:
                v = _say(v, home, away)
        out[k] = _lead_first(v, home, away)
    return out


def _run_story(r: dict[str, Any], home: str, away: str) -> str:
    """The run in words, from the running team's side, so nobody has to work out who led."""
    me, them = (home, away) if r["team"] == "home" else (away, home)
    (h0, a0), (h1, a1) = (map(int, r[k].split("-")) for k in ("score_before_home_away", "score_after_home_away"))
    u0, o0, u1, o1 = (h0, a0, h1, a1) if r["team"] == "home" else (a0, h0, a1, h1)
    was = f"a {o0}-{u0} deficit" if u0 < o0 else (f"a {u0}-{o0} lead" if u0 > o0 else f"a {u0}-{o0} tie")
    if u1 < o1:
        return f"{me}'s {r['run']} run cut {was} to {o1}-{u1} against {them}"
    now = f"a {u1}-{o1} lead" if u1 > o1 else f"a {u1}-{o1} tie"
    return f"{me}'s {r['run']} run turned {was} into {now} over {them}"


def _say(hs: Any, home: str, away: str) -> Any:
    m = re.fullmatch(r"(\d+)-(\d+)", str(hs or ""))
    if not m:
        return hs
    h, a = int(m.group(1)), int(m.group(2))
    return f"{h}-{a} tied" if h == a else f"{max(h, a)}-{min(h, a)} {home if h > a else away}"


def fact_sheet(gc: dict[str, Any], bg: dict[str, Any] | None, book_games: list[dict[str, Any]],
               schedule: list[dict[str, Any]], short: dict[str, str],
               crowd_table: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Everything a report may say about one final. gc = build.game_page_context(...); bg = the decoded
    book game (or None: no play-by-play, so no flow section); short = full ESPN name -> our short name."""
    g, box = gc["g"], gc.get("box") or {}
    gid = str(g["game_id"])
    hn = short.get(g["home"]["name"], g["home"]["name"])
    an = short.get(g["away"]["name"], g["away"]["name"])
    try:
        d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET)
        day = f"{d.strftime('%A')}, {d.strftime('%b')}. {d.day}"
        night = d.hour >= 17
    except (KeyError, ValueError):
        day, night = "", True
    names: dict[str, str] = {}
    side_of: dict[str, str] = {}
    for s in ("home", "away"):
        for p in gc[s]["players"]:
            names[str(p.get("espn_id"))] = p["name"]
            side_of[str(p.get("espn_id"))] = s
    abbr_name = {g["home"].get("abbr"): hn, g["away"].get("abbr"): an}
    by_id = {str(x.get("game_id")): x for x in schedule}
    halves = _halves(bg)
    teams = {}
    for s, n in (("home", hn), ("away", an)):
        t = gc[s]
        form, before = _form(str(t["espn_id"]), g["date"], book_games, {**short, **abbr_name}, by_id)
        st = t.get("stats") or {}
        rec = _record(t.get("key"), g["date"], gid, schedule)
        teams[s] = {
            "name": n, "score": t.get("score"),
            "record_after_this_game": rec,
            "last_five_before_this_game": form or None,
            "coming_in": (rec or {}).pop("coming_in", None) or _coming_in(form),
            "next_game": _next(t.get("key"), g["date"], schedule, short),
            "team_stats_full_game": {k: st.get(v) for k, v in (
                ("fg", "fieldGoalsMade-fieldGoalsAttempted"), ("fg_pct", "fieldGoalPct"),
                ("3pt", "threePointFieldGoalsMade-threePointFieldGoalsAttempted"), ("3pt_pct", "threePointFieldGoalPct"),
                ("ft", "freeThrowsMade-freeThrowsAttempted"), ("rebounds", "totalRebounds"),
                ("off_rebounds", "offensiveRebounds"), ("assists", "assists"), ("turnovers", "turnovers"),
                ("points_off_turnovers", "turnoverPoints"), ("paint_points", "pointsInPaint"),
                ("fast_break_points", "fastBreakPoints"), ("steals", "steals"), ("blocks", "blocks"))
                if st.get(v) not in (None, "")},
            "players": _player_rows(t["players"], halves, before),
        }
    ot = (g.get("ot") or 0) or box.get("ot") or (bg and any(e["per"] > 2 for e in bg.get("events") or []))
    sheet = {
        "version": VERSION,
        "game_id": gid,
        "when": day, "night_game": night,
        "where": {"venue": g.get("venue"), "city": g.get("venue_city"), "state": g.get("venue_state"),
                  "neutral_site": bool(g.get("neutral_site"))},
        "conference_game": bool(g.get("conference_game")),
        "overtime": bool(ot),
        "final_home_away": f"{g['home']['score']}-{g['away']['score']}",
        "home": teams["home"], "away": teams["away"],
        "crowd": crowd(box.get("attendance"), g["home"].get("key"), hn, bool(g.get("neutral_site")), crowd_table),
        "flow": None,
    }
    fl = _flow(bg, names, side_of) if bg else None
    if fl:
        sheet["halftime_home_away"] = (fl.get("score_by_checkpoint_home_away") or {}).get("halftime")
        for r in fl.get("runs") or []:
            r["what_it_did"] = _run_story(r, hn, an)
        for d in (fl.get("field_goal_droughts_4min_plus") or {}).values():
            m_, s_ = divmod(round(d.pop("minutes") * 60), 60)
            d["length"] = f"{m_} minutes, {s_} seconds without a field goal"
        sheet["flow"] = _lead_first(fl, hn, an)
    return sheet


# ---------------------------------------------------------------- the checker

BANNED = [
    r"here'?s the (?:thing|rub|deal|kicker)", r"tale of two halves", r"when the dust settled",
    r"\bin a game that\b", r"\bnail-?biter\b", r"\bpunched (?:its|their) ticket\b", r"\bstatement win\b",
    r"\bin the end\b", r"\bat the end of the day\b", r"\bmake no mistake\b",
    r"\bto say the least\b", r"\bseesaw\b", r"\bback-and-forth affair\b", r"\bthe rest is history\b",
    r"\b(?:fact )?sheet\b", r"\bnot (?:listed|list|given|available)\b", r"\bdata\b",
    r"\bnot just\b[^.]*\bbut\b", r"\bdelve\b", r"\btestament\b", r"\btapestry\b", r"—",
]
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
         "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20}
FREE = {0, 1, 2, 3}  # "two free throws", "one more", "1 of 2": small counts need no source


def _numbers_in(obj: Any, out: set[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(float(obj))
        out.add(float(round(obj)))
        return
    if isinstance(obj, str):
        for m in re.findall(r"\d+(?:\.\d+)?", obj.replace(",", "")):
            out.add(float(m))
        return
    if isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, out)
        return
    if isinstance(obj, (list, tuple)):
        for v in obj:
            _numbers_in(v, out)


def allowed_numbers(sheet: dict[str, Any]) -> set[float]:
    """Every number the sheet holds, plus the ones a writer fairly derives: margins of any two scores in
    it, percentages of any made-attempted pair, and both teams' halftime and second-half points."""
    out: set[float] = set()
    _numbers_in(sheet, out)
    pairs = []
    for s in re.findall(r"(\d+)-(\d+)", json.dumps(sheet)):
        a, b = int(s[0]), int(s[1])
        pairs.append((a, b))
        out.add(float(abs(a - b)))
        if b and a <= b:
            out.add(float(round(100 * a / b)))
    fl = sheet.get("flow") or {}
    half = sheet.get("halftime_home_away") or (fl.get("score_by_checkpoint_home_away") or {}).get("halftime")
    fin = sheet.get("final_home_away")
    if half and fin:
        (h1, a1), (h2, a2) = (map(int, half.split("-")), map(int, fin.split("-")))
        out.update({float(h2 - h1), float(a2 - a1), float(abs((h2 - h1) - (a2 - a1)))})
    out.update(float(x) for x in FREE)
    return out


def check(headline: str, paragraphs: list[str], sheet: dict[str, Any]) -> list[str]:
    """What's wrong with a draft, or [] if it may run."""
    bad = []
    body = list(paragraphs)
    if body:  # the dateline's dash is the one dash allowed
        body[0] = re.sub(r"^[A-Z][A-Z .'-]+(?:, [A-Za-z. ]+)? — ", "", body[0])  # "PHILADELPHIA —" too
    text = headline + "\n" + "\n".join(body)
    ok = allowed_numbers(sheet)
    for m in re.finditer(r"(?<![\w.])(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)", text):
        v = float(m.group(1).replace(",", ""))
        if v not in ok:
            bad.append(f"number {m.group(1)} is not in the fact sheet")
    for w, v in WORDS.items():
        if re.search(rf"\b{w}\b", text, re.I) and float(v) not in ok:
            bad.append(f"'{w}' is not in the fact sheet")
    for pat in BANNED:
        if re.search(pat, text, re.I):
            bad.append(f"banned phrasing: /{pat}/")
    # every player named must be in tonight's box score
    known = {p["name"] for s in ("home", "away") for p in sheet[s]["players"]}
    surnames = {n.split()[-1] if not n.split()[-1].rstrip(".") in ("Jr", "II", "III", "IV") else n.split()[-2] for n in known}
    for full in re.findall(r"\b([A-Z][a-z'’]+(?:-[A-Z][a-z]+)? [A-Z][A-Za-z'’-]+(?: (?:Jr\.|II|III|IV))?)\b", text):
        last = full.split()[-1] if full.split()[-1] not in ("Jr.", "II", "III", "IV") else full.split()[-2]
        if last in surnames and full not in known and not any(full in k for k in known):
            bad.append(f"name '{full}' doesn't match tonight's box score")
    # a game score reads high-low ("led 71-67", "lost 84-66"); both sides 20+ can't be a W-L record
    for a, b in re.findall(r"(?<![\w.-])(\d{2,3})-(\d{2,3})(?![\w-])", text):
        if int(a) >= 20 and int(b) >= 20 and int(a) < int(b):
            bad.append(f"score {a}-{b} is backwards; write the higher score first")
    for ab in set(re.findall(r"\b([A-Z][A-Z&-]{1,4})\b", text)) & _abbrs():
        bad.append(f"'{ab}' is a team abbreviation; use the school name")
    for w in ("stretch", "answered", "finished with", "carried"):
        k = len(re.findall(rf"\b{w}", text, re.I))
        if k > 2:
            bad.append(f"'{w}' {k} times; use it once")
    n = len(paragraphs)
    if not 5 <= n <= 12:
        bad.append(f"{n} paragraphs; write seven to ten")
    words = len(text.split())
    if words > 800:
        bad.append(f"{words} words; keep it under 650")
    if len(headline.split()) > 16 or "—" in headline:
        bad.append("the first line must be a headline of 6 to 12 words, then a blank line")
    if (sheet.get("home") or {}).get("score") is not None:
        hs, as_ = str(sheet["home"]["score"]), str(sheet["away"]["score"])
        if hs not in headline or as_ not in headline:
            bad.append("the headline must carry the final score")
    return list(dict.fromkeys(bad))


# ---------------------------------------------------------------- the writer

STYLE = """You write game stories for Hardwood Bricks, a college basketball site covering 286 mid-major schools.
Write the gamer a good beat writer files for a metro paper: a story that moves, told in the order the game
happened, that a fan reads to the end because each paragraph pulls into the next. Expansive, readable, warm
toward the game, neutral toward the teams.

You get one game's fact sheet as JSON. Use ONLY facts in it. Every number you write must come from the sheet
(simple differences and percentages of numbers in it are fine). Never mention the sheet or what it lacks; leave out what you don't have. Never invent anything that isn't there: no
injuries, quotes, coaches' thoughts, crowd noise or mood, history, rankings, or reasons the sheet doesn't show.
Only say one thing caused another when the sheet shows both, in that order. Copy facts, don't compute
them: a run's "what_it_did", a drought's "length", a player's points against his "season_avg_pts_coming_in" are already
worked out. A player's points tonight minus his average is not a stat; don't write it.
"final_home_away" and "halftime_home_away" are home-away (for example "45-38" means home 45, away 38). Every
other score in the sheet is written the way a story says it, leader first and named ("71-67 Providence",
"71-71 tied"); "team" fields name the school. A crowd is compared in its "in_words", never as a percent.
In your story, ALWAYS write a score with the higher number
first: "trailed 71-67", "led 45-38", "lost 84-66". Never put a trailing team's score first.

How the story goes:
- Headline, 6 to 12 words: the deciding player or stretch, the winner, the final score winner first.
  e.g. "Parks' late dunk lifts Toledo past Ohio, 85-82".
- Lede: a dateline in capitals (venue city, then the state as AP abbreviates it: "ATHENS, Ohio —"; big
  cities stand alone: "PHILADELPHIA —", "CHICAGO —"; skip it at a neutral site you can't place), then one or two sentences that put the reader at the moment that
  decided the game and say who won and by what score.
- Then tell the game as a story, start to finish. How it opened, who took control and how, the run that
  turned it, the answer, the stretch that settled it. Move through time with the clock and the score as
  signposts ("By halftime...", "Less than four minutes into the second half...", "With 2:12 left...").
  Each paragraph should hand off to the next; a reader should never feel a list.
- Halves vs. game: "team_stats_full_game" and players' fg/3pt/ft are full-game numbers; only fields that
  say first half or second half (points by half, checkpoints) belong to a half. For streaks and form, use
  "coming_in" as written.
- Fold the players into the action. When a player matters, say what he did at the moment he did it, and
  give his full line (points, shooting, rebounds, assists) once, where it lands best, for the two or three
  players who decided the game. Mention others briefly or not at all. Never run down the box score.
- In the last minutes, name only the two or three baskets that swung or sealed it; never log every
  possession or free throw. Errors live in long play logs.
- Use one or two team numbers only where they explain what the reader just saw (a cold half, a rebounding
  edge that fed second chances).
- Texture from the sheet is welcome: a season high, a streak, a scorer well above his average, a team's
  record and recent results, the last time it lost. Weave it in where it belongs instead of saving it all
  for the end. If the sheet's crowd is marked thin, give the crowd in one plain sentence against last
  season's average.
- Close with where both teams stand, then a final line that starts "Up next:" when the sheet has next games.
- 7 to 10 paragraphs, 450 to 650 words. Paragraphs of two to four sentences. Mix sentence lengths: a long
  sentence that carries a stretch of play, then a short one that lands it.

Voice:
- Confident, specific, past tense, active verbs: pulled away, answered, chipped, buried, closed, stalled,
  went cold, found, scored on consecutive trips. Name the play the sheet names (layup, dunk, 3-pointer).
- Vary your words. Use each of "stretch", "answered", "finished with", "carried", "season high" at most
  once in a story, and don't open more than two paragraphs with "The". No figurative flourishes ("feel
  real", "kept swinging", "a formality"); say what happened.
- Full shooting lines (made-attempted) for at most three players in the whole story.
- Don't claim a stat was "the reason" or "the difference" for something else; set numbers side by side
  and let the reader see it. Give a team's record once.
- Never cheer for either side and never sneer at the loser. Describe players only by what they did; no
  comments on character, bodies or personal lives.
- No clichés or stock lines: no "nail-biter", "tale of two halves", "when the dust settled", "statement win",
  "punched its ticket", "in the end", "make no mistake", "seesaw", "here's the thing", "delve", "testament".
- No "from X to Y" flourishes, no sentence fragments for drama, no rhetorical questions, no "not just X but
  Y", no em dashes except in the dateline. Don't start two paragraphs in a row with the same word.
- School names as the sheet gives them; a nickname (Rams, Friars) is fine once the school is named. Write
  "3-pointers" or "threes", "free throws", "rebounds" in full.

A short example of the flow wanted (made-up teams, not a template to copy):
  Riverside led for 31 minutes and still needed one more stop. It didn't get it. Dale Ames caught a kickout
  on the left wing with 1:04 left and buried a 3-pointer, his fifth of the night, and Lakeport held on for a
  64-61 win.

  Riverside had built its lead the hard way, on the offensive glass. It grabbed 9 of its own misses in the
  first half and turned them into 11 second-chance points, and when Marcus Lee scored on consecutive trips
  just before the break, it took a 36-27 lead into the locker room.

  The second half belonged to Ames. ...

Output exactly this, nothing else: the headline on the first line, a blank line, then the paragraphs
separated by blank lines. No markdown."""


def _parse(text: str) -> tuple[str, list[str]]:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
    if not blocks:
        return "", []
    head = blocks[0].strip("#* ").strip()
    return head, [re.sub(r"\s+", " ", b.replace("**", "")) for b in blocks[1:]]


def _anthropic(system: str, user: str, model: str) -> str:
    import anthropic

    client = anthropic.Anthropic()
    # Haiku 5.5 thinks before it writes; 4,000 tokens went entirely to thinking and left no story.
    r = client.with_options(timeout=90.0, max_retries=1).messages.create(model=model, max_tokens=16000, system=system,
                               output_config={"effort": "medium"},
                               messages=[{"role": "user", "content": user}])
    if r.stop_reason in ("refusal", "max_tokens"):
        print(f"report writer stopped: {r.stop_reason}")
        return ""
    return "".join(b.text for b in r.content if b.type == "text")


_gemini_model: str | None = None


def _gemini(system: str, user: str, model: str | None) -> str:
    import requests

    key = os.environ.get("GEMINI_API_KEY", "").strip()
    base = "https://generativelanguage.googleapis.com/v1beta"
    global _gemini_model
    if not model:
        if _gemini_model is None:  # the free tier's model names change often: take the newest plain Flash it lists
            r = requests.get(f"{base}/models", params={"key": key, "pageSize": 200}, timeout=30)
            r.raise_for_status()
            ids = [m["name"].split("/", 1)[1] for m in r.json().get("models", [])
                   if "generateContent" in m.get("supportedGenerationMethods", [])]
            flash = [i for i in ids if "flash" in i and not re.search(r"tts|image|lite|live|audio|exp|preview|thinking", i)]
            _gemini_model = sorted(flash or ids)[-1] if (flash or ids) else ""
        model = _gemini_model
    if not model:
        return ""
    r = requests.post(f"{base}/models/{model}:generateContent", params={"key": key}, timeout=120, json={
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
    })
    r.raise_for_status()
    cands = r.json().get("candidates") or []
    return "".join(p.get("text", "") for p in ((cands[0].get("content") or {}).get("parts") or [])) if cands else ""


def writer() -> tuple[str, str | None] | None:
    """(provider, model) from REPORT_WRITER, or None when reports are off or there's no key."""
    w = os.environ.get("REPORT_WRITER", "off").strip().lower()
    model = os.environ.get("REPORT_MODEL", "").strip() or None
    if w in ("claude", "anthropic", "haiku", "sonnet") and os.environ.get("ANTHROPIC_API_KEY", "").strip():
        default = "claude-sonnet-5-5" if w == "sonnet" else "claude-haiku-5-5"
        return "anthropic", model or default
    if w == "gemini" and os.environ.get("GEMINI_API_KEY", "").strip():
        return "gemini", model
    return None


def draft(sheet: dict[str, Any], call=None, tries: int = 2) -> dict[str, Any] | None:
    """Write and check a report. call(system, user) -> text lets tests (and a dry run) stand in for a model."""
    if call is None:
        w = writer()
        if not w:
            return None
        provider, model = w
        call = (lambda s, u: _anthropic(s, u, model)) if provider == "anthropic" else (lambda s, u: _gemini(s, u, model))
        label = f"{provider}:{model or 'auto'}"
    else:
        label = "test"
    user = "Fact sheet:\n" + json.dumps(sheet, indent=1, ensure_ascii=False)
    notes: list[str] = []
    for _ in range(tries):
        msg = user if not notes else user + "\n\nYour last draft was rejected for these reasons. Fix every one:\n- " + "\n- ".join(notes)
        try:
            text = call(STYLE, msg)
        except Exception as e:  # a writer outage must never break a page build
            if "RateLimit" in type(e).__name__ or "Overloaded" in type(e).__name__:
                raise  # write_queue leaves it queued for the next run without counting a try
            print(f"report {sheet.get('game_id')}: writer failed: {e}")
            note_status(label, f"writer failed: {type(e).__name__}: {str(e)[:300]}")
            return None
        head, paras = _parse(text or "")
        notes = check(head, paras, sheet) if head else ["empty draft"]
        if not notes:
            return {"headline": head, "paragraphs": paras, "writer": label, "version": VERSION,
                    "written_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    print(f"report {sheet.get('game_id')}: rejected: {notes[:4]}")
    note_status(label, f"rejected {sheet.get('game_id')}: {'; '.join(notes[:4])}")
    return None


STATUS_PATH = REPORTS_DIR / "_status.json"


def note_status(writer_label: str, last: str) -> None:
    """The last thing that went wrong, committed with the data so a failing key or model shows up without
    the Actions log. Never holds the key itself."""
    if writer_label == "test":
        return
    for k in ("ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        v = os.environ.get(k, "")
        if v:
            last = last.replace(v, "[key]")
    try:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        STATUS_PATH.write_text(json.dumps({"writer": writer_label, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                           "last_problem": last}, indent=1) + "\n")
    except OSError:
        pass


# ---------------------------------------------------------------- storage and the page


def path_for(gid: str) -> Path:
    return REPORTS_DIR / f"{gid}.json"


def load(gid: str) -> dict[str, Any] | None:
    try:
        r = json.loads(path_for(str(gid)).read_text())
    except (OSError, ValueError):
        return None
    return r if r.get("version") == VERSION and r.get("paragraphs") else None


def save(gid: str, report: dict[str, Any]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    path_for(str(gid)).write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")


class Budget:
    def __init__(self, n: int | None = None, seconds: float | None = None):
        import time
        self.left = n if n is not None else int(os.environ.get("REPORTS_MAX_PER_RUN", DEFAULT_MAX_PER_RUN))
        self.until = time.monotonic() + (seconds if seconds is not None else float(os.environ.get("REPORTS_MAX_SECONDS", DEFAULT_MAX_SECONDS)))

    def spent(self) -> bool:
        import time
        return self.left <= 0 or time.monotonic() > self.until


BUDGET = Budget()


QUEUE_DIR = REPORTS_DIR / "queue"
MAX_TRIES = 3  # a sheet the writer can't get past the checker after this many runs keeps the box-score recap


def for_game(gc: dict[str, Any], schedule: list[dict[str, Any]], short: dict[str, str],
             now: datetime | None = None, budget: Budget = BUDGET) -> dict[str, Any] | None:
    """The stored report for this final, or None (keep the box-score recap). Never calls the writer: a recent
    final without a report has its fact sheet queued in data/reports/queue/, and `python -m mac.report write`
    drafts the queue in parallel later in the run, so a slow model can't hold the site build (Dec 6: it did,
    twice). The report shows up on the next render."""
    g = gc["g"]
    gid = str(g["game_id"])
    have = load(gid)
    if have:
        return have
    if writer() is None:
        w = os.environ.get("REPORT_WRITER", "off").strip().lower()
        if w != "off" and not getattr(budget, "noted", False):
            budget.noted = True
            note_status(w, "no API key reached this run (check the repo secret's name)")
        return None
    now = now or datetime.now(timezone.utc)
    try:
        age = (now - datetime.fromisoformat(g["date"].replace("Z", "+00:00"))).total_seconds() / 86400
    except (KeyError, ValueError):
        return None
    if age > MAX_AGE_DAYS or _gave_up(gid):
        return None
    q = QUEUE_DIR / f"{gid}.json"
    try:
        if json.loads(q.read_text()).get("sheet", {}).get("version") == VERSION:
            return None  # already waiting
    except (OSError, ValueError):
        pass
    bk = moments.shared()
    bg = bk.game(gid, g.get("date"))
    if bg is None and age < WAIT_FOR_PBP_DAYS:  # the book's play-by-play can land a day late: wait for it, the story needs the runs
        return None
    sheet = fact_sheet(gc, bg, bk.all_games(), schedule, short)
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    q.write_text(json.dumps({"sheet": sheet, "tries": 0, "queued_at": now.strftime("%Y-%m-%dT%H:%M:%SZ")},
                            ensure_ascii=False) + "\n")
    return None


def _gave_up(gid: str) -> bool:
    try:
        r = json.loads(path_for(gid).read_text())
    except (OSError, ValueError):
        return False
    return bool(r.get("gave_up")) and r.get("version") == VERSION


def write_queue(workers: int = 5, seconds: float = 360.0) -> tuple[int, int]:
    """Draft every queued sheet, several at a time, for at most `seconds`. Returns (written, still queued)."""
    import time
    from concurrent.futures import ThreadPoolExecutor, wait

    if writer() is None:
        return 0, 0
    jobs = []
    for q in sorted(QUEUE_DIR.glob("*.json")) if QUEUE_DIR.exists() else []:
        try:
            item = json.loads(q.read_text())
        except (OSError, ValueError):
            q.unlink(missing_ok=True)
            continue
        if item.get("sheet", {}).get("version") != VERSION or load(q.stem):
            q.unlink(missing_ok=True)
            continue
        jobs.append((q, item))
    written = 0
    pool = ThreadPoolExecutor(max_workers=workers)
    futs = {pool.submit(draft, item["sheet"]): (q, item) for q, item in jobs}
    done, _ = wait(futs, timeout=seconds)
    for f in done:
        q, item = futs[f]
        if f.exception():  # rate limit or overload: try again next run, no strike
            continue
        rep = f.result()
        if rep:
            save(q.stem, rep)
            q.unlink(missing_ok=True)
            written += 1
        elif item.get("tries", 0) + 1 >= MAX_TRIES:
            save(q.stem, {"version": VERSION, "gave_up": True, "at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
            q.unlink(missing_ok=True)
        else:
            item["tries"] = item.get("tries", 0) + 1
            q.write_text(json.dumps(item, ensure_ascii=False) + "\n")
    left = len(list(QUEUE_DIR.glob("*.json"))) if QUEUE_DIR.exists() else 0
    print(f"reports: {written} written, {left} still queued ({len(jobs)} tried)")
    pool.shutdown(wait=False, cancel_futures=True)
    return written, left


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["write"]:
        write_queue()
        sys.stdout.flush()
        os._exit(0)  # don't wait on drafts still in flight past the deadline; they're queued for next run
