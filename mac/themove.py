"""The Move (Desk room, Dec 2026): how each game's line moved open to now, and two paper trades graded honestly.

Built from the line snapshots the collector already takes (every ~30 minutes, ten books including
Pinnacle), plus the CBBD two-season study in data/model/linemove.json (mac/linemove_study.py).

Rules for the two paper trades were fixed on Dec 2 2026 from the line-move study. Games before that
are a backtest and are shown apart; only games tipping after RULES_SET count as the forward record.

- Sharp vs retail: at the last check 3+ hours before tip, a retail book sits 1+ point off Pinnacle's
  spread. Take that retail number on Pinnacle's side.
- Totals drop: the consensus total fell from open to close. Take the under at the close.

Consensus = median of the retail books plus Pinnacle, after dropping any book more than 3 points
(spread) or 6 points (total) off the median, with at least 3 books left.
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Any
from zoneinfo import ZoneInfo

from .analysis import parse_iso
from .config import SHARED_DIR

ET = ZoneInfo("America/New_York")
STUDY = SHARED_DIR / "model" / "linemove.json"
RETAIL = ("draftkings", "fanduel", "betmgm", "espnbet", "betrivers", "hardrockbet", "bovada", "betonlineag")
SHARP = "pinnacle"
RULES_SET = datetime(2026, 12, 2, 5, 0, tzinfo=timezone.utc)  # midnight ET, Dec 2 2026
SHARP_GAP = 1.0
SHARP_HOURS = 3.0
BREAK_EVEN = 0.524


def _paths(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """event -> meta + pregame captures [(capture time, {book: {"s": home spread, "t": total}})]."""
    caps: dict[str, dict[str, dict[str, dict[str, float]]]] = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    meta: dict[str, dict[str, Any]] = {}
    for r in rows:
        ev = r["odds_event_id"]
        if ev not in meta:
            meta[ev] = {"id": ev, "tip": parse_iso(r["commence_time"]), "home": r["home_team"], "away": r["away_team"],
                        "home_key": r.get("home_key"), "away_key": r.get("away_key")}
        if r["point"] is None:
            continue
        if r["market"] == "spreads" and r["outcome"] == r["home_team"]:
            caps[ev][r["captured_at"]][r["book"]]["s"] = float(r["point"])
        elif r["market"] == "totals" and r["outcome"] == "Over":
            caps[ev][r["captured_at"]][r["book"]]["t"] = float(r["point"])
    out = {}
    for ev, m in meta.items():
        tip = m["tip"]
        seq = []
        for cap in sorted(caps.get(ev, {})):
            t = parse_iso(cap)
            if t < tip:
                seq.append((t, caps[ev][cap]))
        if seq:
            out[ev] = {**m, "caps": seq}
    return out


def _cons(books: dict[str, dict[str, float]], f: str, maxdev: float) -> tuple[float | None, dict[str, float]]:
    vals = {b: v[f] for b, v in books.items() if (b in RETAIL or b == SHARP) and f in v}
    if len(vals) < 3:
        return None, {}
    m = median(vals.values())
    good = {b: x for b, x in vals.items() if abs(x - m) <= maxdev}
    if len(good) < 3:
        return None, {}
    return _half(float(median(good.values()))), good


def _series(p: dict[str, Any], f: str, maxdev: float) -> list[tuple[datetime, float, dict[str, float]]]:
    out = []
    for t, books in p["caps"]:
        c, good = _cons(books, f, maxdev)
        if c is not None:
            out.append((t, c, good))
    return out


def _half(x: float) -> float:
    return round(x * 2) / 2


def sharp_call(series: list[tuple[datetime, float, dict[str, float]]], tip: datetime, hours: float = SHARP_HOURS) -> dict[str, Any] | None:
    """Retail off Pinnacle by SHARP_GAP+ at the last check `hours`+ before tip -> {side: +1 home / -1 away, line}."""
    snap = None
    for t, c, good in series:
        if (tip - t).total_seconds() / 3600 >= hours:
            snap = (t, c, good)
    if not snap or SHARP not in snap[2]:
        return None
    pin = snap[2][SHARP]
    ret = [x for b, x in snap[2].items() if b in RETAIL]
    if len(ret) < 2:
        return None
    hi, lo = max(ret), min(ret)
    if hi - pin >= SHARP_GAP and hi - pin >= pin - lo:
        return {"side": 1, "line": hi, "pin": pin, "at": snap[0]}
    if pin - lo >= SHARP_GAP:
        return {"side": -1, "line": lo, "pin": pin, "at": snap[0]}
    return None


def _grade(x: float) -> str:
    return "W" if x > 0 else "L" if x < 0 else "P"


def _rec(items: list[dict[str, Any]]) -> dict[str, Any]:
    w = sum(i["result"] == "W" for i in items)
    lo = sum(i["result"] == "L" for i in items)
    n = w + lo
    clv = [i["clv"] for i in items if i.get("clv") is not None]
    return {"w": w, "l": lo, "p": sum(i["result"] == "P" for i in items), "n": n,
            "pct": w / n if n else None, "units": round(w * 100 / 110 - lo, 2),
            "clv": round(sum(clv) / len(clv), 2) if clv else None}


_ALL_SHORT: dict[str, str] = {}


def _short(name: str, keys: dict[str, str], key: str | None) -> str:
    """Our short name for any team in our 27 leagues; the book's full name for anyone else."""
    if key and keys.get(key):
        return keys[key]
    if name not in _ALL_SHORT:
        from .config import LEAGUES
        hit = ""
        for lg in (LEAGUES.values() if isinstance(LEAGUES, dict) else LEAGUES):
            k = lg.team_for_odds_name(name)
            if k:
                hit = next((t.short for t in lg.teams if t.key == k), "")
                break
        _ALL_SHORT[name] = hit or name
    return _ALL_SHORT[name]


def page_context(rows: list[dict[str, Any]], games: list[dict[str, Any]], mapping: dict[str, str], now: datetime,
                 league: Any, short_names: dict[str, str]) -> dict[str, Any]:
    paths = _paths(rows)
    ev_to_game = {ev: gid for gid, ev in mapping.items()}
    by_gid = {g["game_id"]: g for g in games}
    board, ledger_sharp, ledger_drop, season = [], [], [], defaultdict(int)
    for ev, p in paths.items():
        sp = _series(p, "s", 3.0)
        tt = _series(p, "t", 6.0)
        if not sp and not tt:
            continue
        tip = p["tip"]
        home = _short(p["home"], short_names, p["home_key"])
        away = _short(p["away"], short_names, p["away_key"])
        g = by_gid.get(ev_to_game.get(ev, ""))
        final = bool(g and g.get("completed") and g["home"].get("score") is not None and g["away"].get("score") is not None)
        # odds home may be ESPN away on a few neutral games; trust team keys when both sides match
        margin = total = None
        if final:
            hs, as_ = g["home"]["score"], g["away"]["score"]
            flip = bool(p["home_key"] and p["home_key"] == g["away"].get("key")) or bool(p["away_key"] and p["away_key"] == g["home"].get("key"))
            margin = (as_ - hs) if flip else (hs - as_)
            total = hs + as_
        # season tallies (final games with an open and a close)
        if final and len(sp) >= 2:
            mv = sp[-1][1] - sp[0][1]
            fav = 1 if sp[0][1] < 0 else -1 if sp[0][1] > 0 else 0
            if mv and fav:
                season["sp_moved"] += 1
                season["to_fav"] += ((mv < 0) == (fav == 1))
            c = margin + sp[-1][1]
            if fav and c:
                season["fav_n"] += 1
                season["fav_cov"] += (c > 0) == (fav == 1)
        if final and len(tt) >= 2:
            mv = tt[-1][1] - tt[0][1]
            if mv:
                season["t_moved"] += 1
                season["t_up"] += mv > 0
        # paper trade 1: sharp vs retail
        call = sharp_call(sp, tip)
        if call and final:
            x = call["side"] * (margin + call["line"])
            close = sp[-1][1]
            ledger_sharp.append({
                "tip": tip, "game": f"{away} at {home}", "pick": f"{home if call['side'] == 1 else away} {call['line'] * call['side']:+g}",
                "pin": call["pin"] * call["side"], "result": _grade(x), "clv": round((call["line"] - close) * call["side"], 1) + 0.0,
                "forward": tip >= RULES_SET, "score": f"{g['away']['score']}-{g['home']['score']}"})
        # paper trade 2: under after the total dropped
        if len(tt) >= 2 and tt[-1][1] < tt[0][1] and final:
            x = tt[-1][1] - total
            ledger_drop.append({
                "tip": tip, "game": f"{away} at {home}", "pick": f"Under {tt[-1][1]:g}", "open": tt[0][1],
                "result": _grade(x), "clv": None, "forward": tip >= RULES_SET, "score": f"{g['away']['score']}-{g['home']['score']}"})
        # tonight's board: not yet tipped, tip within 36 hours
        hrs = (tip - now).total_seconds() / 3600
        if -0.25 < hrs <= 36:
            s0, s1 = (sp[0][1], sp[-1][1]) if sp else (None, None)
            t0, t1 = (tt[0][1], tt[-1][1]) if tt else (None, None)
            pin_s = sp[-1][2].get(SHARP) if sp else None
            pin_t = tt[-1][2].get(SHARP) if tt else None
            live_call = sharp_call(sp, tip, hours=0) if sp else None
            mv = (s1 - s0) if sp else None
            toward = None
            if mv:
                toward = home if mv < 0 else away
            spark = None
            if len(sp) >= 2:
                xs = [(t - sp[0][0]).total_seconds() for t, _, _ in sp]
                span = max(xs[-1], 1)
                vals = [c for _, c, _ in sp]
                lo, hi = min(vals) - 0.5, max(vals) + 0.5
                pts = " ".join(f"{'M' if i == 0 else 'L'}{2 + x / span * 92:.1f} {2 + (v - lo) / (hi - lo) * 20:.1f}"
                               for i, (x, v) in enumerate(zip(xs, vals)))
                spark = pts
            board.append({
                "tip": tip, "tip_et": tip.astimezone(ET).strftime("%a %-I:%M %p"), "home": home, "away": away,
                "s_open": s0, "s_now": s1, "s_move": round(mv, 1) if mv is not None else None, "toward": toward,
                "t_open": t0, "t_now": t1, "t_move": round(t1 - t0, 1) if tt else None,
                "pin_s": pin_s, "pin_t": pin_t, "spark": spark,
                "flag": ({"team": home if live_call["side"] == 1 else away, "line": live_call["line"] * live_call["side"],
                          "pin": live_call["pin"] * live_call["side"]} if live_call else None),
                "drop": bool(tt and tt[-1][1] < tt[0][1]),
                "first_h": round((tip - (sp or tt)[0][0]).total_seconds() / 3600),
            })
    board.sort(key=lambda b: (b["tip"], -(abs(b["s_move"] or 0))))
    for lg in (ledger_sharp, ledger_drop):
        lg.sort(key=lambda i: i["tip"], reverse=True)
        for i in lg:
            i["date"] = i["tip"].astimezone(ET).strftime("%b %-d")

    def split(items: list[dict[str, Any]]) -> dict[str, Any]:
        fwd = [i for i in items if i["forward"]]
        back = [i for i in items if not i["forward"]]
        return {"forward": _rec(fwd), "backtest": _rec(back), "recent": items[:12]}

    study = json.loads(STUDY.read_text()) if STUDY.exists() else None
    from .shakedown import CBBD_CONF
    conf = CBBD_CONF.get(league.key)
    lg_rows, teams, here, pooled = [], [], None, None
    if study:
        pooled = {"sp": study["spreads"].get("our27"), "tt": study["totals"].get("our27"), "seasons": study["seasons"]}
        by_conf = {v: k for k, v in CBBD_CONF.items()}
        for c, x in study["by_league"].items():
            s, t = x["spreads"], x["totals"] or {}
            row = {"conf": c, "key": by_conf.get(c), "games": s["games"], "to_fav": s["to_fav_pct"], "move": s["avg_abs_move"],
                   "fav": s["fav_cover_close"], "up": t.get("up_pct"), "follow_t": t.get("follow_at_close"),
                   "on": c == conf}
            lg_rows.append(row)
            if c == conf:
                here = row
        lg_rows.sort(key=lambda r: r["fav"]["pct"] or 0.5)
        teams = sorted((t for t in study["teams"] if t["conf"] == conf), key=lambda t: -t["avg_toward"])
    return {
        "board": board, "sharp": split(ledger_sharp), "drop": split(ledger_drop), "rules_set": "Dec 2, 2026",
        "season": dict(season), "leagues": lg_rows, "here": here, "teams": teams, "pooled": pooled,
        "break_even": BREAK_EVEN, "conf": conf,
    }
