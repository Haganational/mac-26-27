"""The Bricks Index (was the Rankings Room; renamed by Matthew Dec 4 2026): The National Poll (our rating) beside the NET, the AP poll and the coaches poll.

Every team in our 27 editions, one row each: our rank, NET, AP, coaches, and the gap between us and the NET
(or, until the NET is out, between us and the polls). Each big gap gets a one-line reason built from the
games, never a guess:

    NET higher than us   road-tested (2+ road wins) · resume over margin (2+ Q1/Q2 wins) · winning close
    us higher than NET   margin-driven (wins big; the NET caps margin) · close losses · tough schedule
    polls vs computers   poll lag (voters ahead of both computers) · under the radar (computers top 40, no votes)
    any                  small sample (under 6 D-I games)

Read by hub.build into /rankings.html.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from . import atlarge as A
from . import polls as P
from . import quads as Q
from .config import SEASON, SHARED_DIR
from .leagues import ALL

GAP = 25          # rank spots before a gap gets a reason
SMALL = 6         # fewer D-I games than this is a small sample
RADAR = 40        # computers' top-N with no poll votes = under the radar
TOP = 100         # the boards only show gaps where one side has the team in its top 100


def _games(root: Path, now: int) -> list[dict[str, Any]]:
    f = root / "ncaa" / f"games-{now}.json"
    return json.loads(f.read_text()).get("games", []) if f.exists() else []


def _profile(games: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """{ESPN id: road wins, close losses (5 or fewer), games} over finished D-I games."""
    out: dict[str, dict[str, int]] = {}
    for g in games:
        h, a = g.get("home") or {}, g.get("away") or {}
        if h.get("pts") is None or a.get("pts") is None:
            continue
        for me, opp, road in ((h, a, False), (a, h, not g.get("neutral"))):
            p = out.setdefault(str(me["id"]), {"road_w": 0, "close_l": 0, "games": 0})
            p["games"] += 1
            if me["pts"] > opp["pts"] and road:
                p["road_w"] += 1
            if 0 < opp["pts"] - me["pts"] <= 5:
                p["close_l"] += 1
    return out


BUBBLE = 45  # the rating rank a bubble team holds; Wins Above Bubble measures against it


def wab(games: list[dict[str, Any]], ratings: dict[str, Any]) -> dict[str, float]:
    """Wins Above Bubble, the resume number: for every finished D-I game, 1 for a win minus the chance a
    bubble-level team (our {BUBBLE}th-rated) would have won that same game, at that site. Beat a good team on
    the road and you bank most of a win; beat a bad one at home and you bank almost nothing."""
    from .confsim import win_prob
    teams = sorted(ratings.get("teams", []), key=lambda t: t["rk_adj_em"])
    if len(teams) < BUBBLE:
        return {}
    bubble = {"adj_em": teams[BUBBLE - 1]["adj_em"], "adj_t": teams[BUBBLE - 1].get("adj_t", 68.0)}
    by_id = {t["id"]: t for t in teams}
    hca = float(ratings.get("hca") or 0.0)
    out: dict[str, float] = {}
    for g in games:
        h, a = g.get("home") or {}, g.get("away") or {}
        if h.get("pts") is None or a.get("pts") is None:
            continue
        neutral = bool(g.get("neutral"))
        for me, opp, home in ((h, a, True), (a, h, False)):
            o = by_id.get(str(opp.get("id")))
            if not o or str(me.get("id")) not in by_id:
                continue
            p = win_prob(bubble, o, neutral, hca) if home else 1 - win_prob(o, bubble, neutral, hca)
            out[str(me["id"])] = out.get(str(me["id"]), 0.0) + (1.0 if me["pts"] > opp["pts"] else 0.0) - p
    return out


def ladder(games: list[dict[str, Any]], ratings: dict[str, Any]) -> list[dict[str, Any]]:
    """Our 27 leagues, strongest first: average rating, top-100 teams, best team, record against other leagues."""
    by_id = {t["id"]: t for t in ratings.get("teams", [])}
    league_of = {t.espn_id: k for k, lg in ALL.items() for t in lg.teams}
    nc: dict[str, list[int]] = {k: [0, 0] for k in ALL}
    for g in games:
        h, a = g.get("home") or {}, g.get("away") or {}
        if h.get("pts") is None or a.get("pts") is None:
            continue
        lh, la = league_of.get(str(h.get("id"))), league_of.get(str(a.get("id")))
        if lh == la or h.get("conf") and h.get("conf") == a.get("conf"):
            continue  # league games (ours, or two teams sharing an ESPN conference) don't count
        hw = h["pts"] > a["pts"]
        if lh:
            nc[lh][0 if hw else 1] += 1
        if la:
            nc[la][1 if hw else 0] += 1
    out = []
    for k, lg in ALL.items():
        rated = [by_id[t.espn_id] for t in lg.teams if t.espn_id in by_id]
        if not rated:
            continue
        best = min(rated, key=lambda r: r["rk_adj_em"])
        best_t = next(t for t in lg.teams if t.espn_id == best["id"])
        ranks = sorted(r["rk_adj_em"] for r in rated)
        out.append({"conf": k, "short": lg.short, "path": lg.path, "avg": sum(r["adj_em"] for r in rated) / len(rated),
                    "median_rk": ranks[len(ranks) // 2], "top100": sum(1 for x in ranks if x <= 100),
                    "teams": len(rated), "best": best_t.short, "best_rk": best["rk_adj_em"],
                    "nc_w": nc[k][0], "nc_l": nc[k][1]})
    out.sort(key=lambda x: -x["avg"])
    for i, x in enumerate(out, 1):
        x["rank"] = i
    return out


def reason(row: dict[str, Any]) -> tuple[str, str] | None:
    """(tag, one line) for a team whose rankings disagree, or None."""
    if row["games"] < SMALL:
        return ("Small sample", f"Only {row['games']} D-I games. Every ranking moves a lot from here.")
    poll = row["ap"] or row["coaches"]
    comps = [x for x in (row["ours"], row["net"]) if x]
    if poll and comps and min(comps) > poll + GAP:
        return ("Poll lag", f"Voters have them {poll}th; the computers have them {min(comps)}th or worse. Reputation is carrying the vote.")
    if comps and max(comps) <= RADAR and not row["votes"]:
        return ("Under the radar", f"Top {RADAR} by {'both computers' if len(comps) == 2 else 'our numbers'}, and not one poll vote.")
    if not row["net"]:
        return None
    gap = row["ours"] - row["net"]
    if gap >= GAP:  # the NET likes them more than we do
        if row["road_w"] >= 2:
            return ("Road-tested", f"{row['road_w']} road wins. The NET pays extra for winning away; our rating only adjusts for site.")
        if row["q12_w"] >= 2:
            return ("Résumé over margin", f"{row['q12_w']} Quad 1-2 wins, but the margins are thin. The NET counts the wins; we count the points.")
        return ("Winning close", "The record is better than the scoring margin. The NET rewards the wins; we expect the margin to win out.")
    if gap <= -GAP:  # we like them more than the NET does
        if row["margin"] is not None and row["margin"] >= 12:
            return ("Margin-driven", f"Winning by {row['margin']:.0f} a game. Blowouts count in full for us; the NET caps them.")
        if row["close_l"] >= 2:
            return ("Close losses", f"{row['close_l']} losses by five or fewer. The NET counts the L; we count how close it was.")
        return ("Tough schedule", "We credit who they've played more than the NET's record-based parts do.")
    return None


def tone(hex_color: str) -> str:
    """'dark' or 'light' when a school color would sink into the dark or the light page; '' otherwise.

    Uses WCAG relative luminance: VCU's black or Utah State's navy get a thin light outline on the
    dark page, Wyoming's gold or a white get a thin dark outline on the light page.
    """
    h = (hex_color or "").lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    except ValueError:
        return ""
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    return "dark" if lum < 0.05 else "light" if lum > 0.6 else ""


def _day(iso: str) -> str:
    from datetime import date
    try:
        d = date.fromisoformat(iso[:10])
    except ValueError:
        return iso
    return f"{d:%b} {d.day}"


def page_context(root: Path = SHARED_DIR, now: int = SEASON) -> dict[str, Any] | None:
    ratings = A.load_ratings(root)
    if not ratings:
        return None
    raw_net = A.load_net(root / "atlarge" / "net.json")
    net = A.net_ranks(raw_net, now)
    snap = P.load(root / "rankings" / "polls.json")
    ap, co = P.ranks(snap, "ap"), P.ranks(snap, "usa")
    games = _games(root, now)
    prof = _profile(games)
    quads: dict[str, list[list[int]]] = {}
    if net:
        ranks = Q.net_by_espn(raw_net, Q.espn_index(root / "rankings" / "espn_d1.json"), now)
        quads = {k: v["q"] for k, v in Q.records(games, ranks).items()}
    by_id = {t["id"]: t for t in ratings.get("teams", [])}
    wabs = wab(games, ratings)
    wab_rank = {k: i for i, k in enumerate(sorted(wabs, key=lambda k: -wabs[k]), 1)}
    rows = []
    for key, lg in ALL.items():
        for t in lg.teams:
            r = by_id.get(t.espn_id)
            if not r:
                continue
            p = prof.get(t.espn_id, {"road_w": 0, "close_l": 0, "games": r.get("games", 0)})
            q = quads.get(t.espn_id)
            a, c = ap.get(t.key, {}), co.get(t.key, {})
            row = {"key": t.key, "short": t.short, "name": t.name, "tone": tone(t.color), "conf": key, "conf_short": lg.short, "color": t.color,
                   "href": f"{lg.path}teams/{t.key}.html", "ours": r.get("rk_poll") or r["rk_adj_em"], "net": net.get(t.key),
                   "ap": a.get("rank"), "coaches": c.get("rank"), "votes": a.get("points", 0) + c.get("points", 0), "ap_votes": a.get("points", 0), "co_votes": c.get("points", 0),
                   "games": p["games"], "road_w": p["road_w"], "close_l": p["close_l"],
                   "margin": (r["raw_margin"] * r["raw_poss"] / 100) if r.get("raw_margin") is not None and r.get("raw_poss") else None, "sos_rk": r.get("rk_sos"),
                   "q1": f"{q[0][0]}-{q[0][1]}" if q else None, "q1_w": q[0][0] if q else None, "q1_l": q[0][1] if q else None,
                   "wab": round(wabs[t.espn_id], 1) if t.espn_id in wabs else None, "wab_rk": wab_rank.get(t.espn_id), "q12_w": (q[0][0] + q[1][0]) if q else 0}
            ref = row["net"] or row["ap"] or row["coaches"]
            row["gap"] = (row["ours"] - ref) if ref else None  # positive = they rank us lower than the other side
            why = reason(row)
            row["tag"], row["why"] = why if why else (None, None)
            rows.append(row)
    rows.sort(key=lambda x: x["ours"])
    for i, x in enumerate(rows, 1):
        x["rank"] = i
    def best(f):
        return [x for x in rows if f(x)]
    # The boards lead with teams that matter: one side has them in the top 100, biggest gap first.
    over = sorted(best(lambda x: x["net"] and x["ours"] - x["net"] <= -GAP and x["games"] >= SMALL and x["ours"] <= TOP),
                  key=lambda x: x["ours"] - x["net"])
    under = sorted(best(lambda x: x["net"] and x["ours"] - x["net"] >= GAP and x["games"] >= SMALL and x["net"] <= TOP),
                   key=lambda x: x["net"] - x["ours"])
    voted = sorted(best(lambda x: x["votes"]), key=lambda x: -x["votes"])
    radar = best(lambda x: x["tag"] == "Under the radar")
    # Resume vs predictive: the WAB rank against our rating rank, both over all of D-I.
    earned = sorted(best(lambda x: x["wab_rk"] and x["ours"] - x["wab_rk"] >= GAP and x["wab_rk"] <= TOP),
                    key=lambda x: x["wab_rk"] - x["ours"])
    owed = sorted(best(lambda x: x["wab_rk"] and x["wab_rk"] - x["ours"] >= GAP and x["ours"] <= TOP),
                  key=lambda x: x["ours"] - x["wab_rk"])
    ap_p = (snap or {}).get("polls", {}).get("ap", {})
    # One compact record per school for the page's script: the favorites strip, header sorts, search
    # and the two-team receipt all read this instead of scraping the table.
    data = {x["key"]: {"s": x["short"], "c": x["conf_short"], "k": x["color"], "t": x["tone"], "h": x["href"],
                       "o": x["ours"], "n": x["net"], "a": x["ap"], "av": x["ap_votes"], "co": x["coaches"], "cv": x["co_votes"],
                       "g": x["gap"], "q": x["q1"], "qw": x["q1_w"], "ql": x["q1_l"], "w": x["wab"], "wr": x["wab_rk"],
                       "gm": x["games"], "r": x["road_w"], "ss": x["sos_rk"], "m": round(x["margin"], 1) if x["margin"] is not None else None,
                       "f": " ".join(dict.fromkeys([x["short"], x["name"], x["key"].replace("-", " ")]))} for x in rows}
    return {
        "rows": rows, "data": data, "n_teams": len(ratings.get("teams", [])), "net_on": bool(net),
        "net_through": _day((raw_net or {}).get("through", "")) if net else "",
        "poll_week": ap_p.get("headline", "").split(" - ")[-1] if ap_p else "", "poll_date": (snap or {}).get("date", ""),
        "over": over[:4], "earned": earned[:4], "owed": owed[:4], "ladder": ladder(games, ratings), "bubble": BUBBLE, "under": under[:4], "voted": voted[:6], "radar": radar[:6], "gap": GAP, "small": SMALL,
        "as_of": _day(ratings.get("as_of", "")), "n_tagged": sum(1 for x in rows if x["tag"]),
    }
