"""Line movement study: which way do spreads and totals move from open to close, and does it pay?

Two sources, one set of tests (analyze() takes plain rows, so both feed it):
- CollegeBasketballData.com cache: one opener and one closer per provider, for the seasons
  CBBD carries openers. Open and close always come from the SAME provider here (the
  Shakedown's lines_by_game can mix them, which is fine for a close but not for a move).
- Our own Odds API snapshots (data/book/<season>/odds), every game, ten books, several
  times a day: run separately by the thread's scratch script for the timing questions.

Pregame lines only. Junk lines are dropped, the Shakedown way plus two move checks:
- spreads: |line| > 45, a 45-point miss, a move of more than 8 points, or a favorite flip
  where both numbers are 4+ (a home/away swap, not a market move);
- totals: outside 100-200, a 40-point miss, or a move of more than 15 points.

Writes data/model/linemove.json: our own aggregates (records, rates, averages), never
CBBD rows, so the no-raw-mirror term holds.

    python -m mac.cbbd linemove 2014 2026
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from statistics import mean
from typing import Any, Iterable

from . import cbbd
from .config import SHARED_DIR

OUT = SHARED_DIR / "model" / "linemove.json"
PROVIDERS = ("ESPN BET", "DraftKings", "Bovada", "William Hill (New Jersey)", "consensus")
OUR_CONFS = {"MAC", "ASUN", "Horizon", "Mountain West", "Metro", "Big West", "MVC", "A-10", "Pac-12", "WCC", "American",
             "Sun Belt", "Ivy", "CAA", "CUSA", "SoCon", "Big Sky", "Southland", "Summit", "UAC", "Big South", "OVC",
             "Am. East", "Patriot", "NEC", "MEAC", "SWAC"}
POWER = {"ACC", "Big Ten", "Big 12", "SEC", "Big East"}
SPREAD_BUCKETS = ((0.5, 1.0, "0.5-1"), (1.5, 2.5, "1.5-2.5"), (3.0, 4.5, "3-4.5"), (5.0, 99, "5+"))
TOTAL_BUCKETS = ((0.5, 1.5, "0.5-1.5"), (2.0, 3.5, "2-3.5"), (4.0, 6.5, "4-6.5"), (7.0, 99, "7+"))


def clean_spread(so: Any, sc: Any, margin: float | None) -> tuple[float, float] | None:
    if not isinstance(so, (int, float)) or not isinstance(sc, (int, float)):
        return None
    if abs(so) > 45 or abs(sc) > 45 or abs(sc - so) > 8:
        return None
    if so * sc < 0 and min(abs(so), abs(sc)) >= 4:
        return None
    if margin is not None and (abs(margin + sc) > 45 or abs(margin + so) > 45):
        return None
    return float(so), float(sc)


def clean_total(to: Any, tc: Any, total: float | None) -> tuple[float, float] | None:
    if not isinstance(to, (int, float)) or not isinstance(tc, (int, float)):
        return None
    if not (100 <= to <= 200 and 100 <= tc <= 200) or abs(tc - to) > 15:
        return None
    if total is not None and (abs(total - tc) > 40 or abs(total - to) > 40):
        return None
    return float(to), float(tc)


# ---------------------------------------------------------------- tallies


def rec(w: int, l: int) -> dict[str, Any]:
    n = w + l
    return {"w": w, "l": l, "pct": round(w / n, 4) if n else None,
            "roi": round((w * 100 / 110 - l) / n, 4) if n else None,
            "z": round(((w / n) - 0.5) / (0.25 / n) ** 0.5, 2) if n else None}


def _cover(margin: float, home_line: float) -> int:
    """+1 home covers, -1 away covers, 0 push."""
    x = margin + home_line
    return 1 if x > 0 else -1 if x < 0 else 0


class Spread:
    def __init__(self) -> None:
        self.n = self.moved = self.to_fav = self.away_fav = self.to_home = self.flips = 0
        self.abs_move: list[float] = []
        self.closer = self.farther = 0
        self.err_open: list[float] = []
        self.err_close: list[float] = []
        self.follow_open = [0, 0]    # side the line moved to, graded at the OPEN number
        self.follow_close = [0, 0]   # same side, graded at the CLOSE (what a late bettor gets)
        self.fav_close_when_to = [0, 0]    # favorite (at open) covers the close, when money came to it
        self.fav_close_when_away = [0, 0]
        self.fav_close_still = [0, 0]      # no move
        self.fav_close_all = [0, 0]
        self.bucket: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])  # follow@open w,l, follow@close w,l

    def add(self, margin: float, so: float, sc: float) -> None:
        self.n += 1
        mv = sc - so
        self.err_open.append(abs(margin + so))
        self.err_close.append(abs(margin + sc))
        fav = 1 if so < 0 else -1 if so > 0 else 0  # +1 home fav, -1 away fav (at the open)
        cc = _cover(margin, sc)
        if fav and cc:
            won = cc == fav
            self.fav_close_all[0 if won else 1] += 1
            tgt = self.fav_close_still if mv == 0 else (self.fav_close_when_to if (mv < 0) == (fav == 1) else self.fav_close_when_away)
            tgt[0 if won else 1] += 1
        if mv == 0:
            return
        self.moved += 1
        self.abs_move.append(abs(mv))
        side = 1 if mv < 0 else -1  # the side the money went to
        self.to_home += side == 1
        if fav:
            self.to_fav += side == fav
            self.away_fav += side != fav
        self.flips += so * sc < 0
        e0, e1 = abs(margin + so), abs(margin + sc)
        self.closer += e1 < e0
        self.farther += e1 > e0
        co = _cover(margin, so)
        if co:
            self.follow_open[0 if co == side else 1] += 1
        if cc:
            self.follow_close[0 if cc == side else 1] += 1
        for lo, hi, name in SPREAD_BUCKETS:
            if lo <= abs(mv) <= hi:
                b = self.bucket[name]
                if co:
                    b[0 if co == side else 1] += 1
                if cc:
                    b[2 if cc == side else 3] += 1

    def out(self) -> dict[str, Any]:
        m = self.moved
        favm = self.to_fav + self.away_fav
        return {
            "games": self.n, "moved": m, "moved_pct": round(m / self.n, 3) if self.n else None,
            "avg_abs_move": round(mean(self.abs_move), 2) if self.abs_move else None,
            "to_fav_pct": round(self.to_fav / favm, 3) if favm else None, "to_fav": [self.to_fav, self.away_fav],
            "to_home_pct": round(self.to_home / m, 3) if m else None, "fav_flips": self.flips,
            "close_closer": [self.closer, self.farther],
            "close_closer_pct": round(self.closer / (self.closer + self.farther), 3) if self.closer + self.farther else None,
            "mae_open": round(mean(self.err_open), 2) if self.err_open else None,
            "mae_close": round(mean(self.err_close), 2) if self.err_close else None,
            "follow_at_open": rec(*self.follow_open), "follow_at_close": rec(*self.follow_close),
            "fade_at_close": rec(self.follow_close[1], self.follow_close[0]),
            "fav_cover_close": rec(*self.fav_close_all),
            "fav_cover_close_money_to_fav": rec(*self.fav_close_when_to),
            "fav_cover_close_money_to_dog": rec(*self.fav_close_when_away),
            "fav_cover_close_no_move": rec(*self.fav_close_still),
            "by_move": {k: {"follow_at_open": rec(v[0], v[1]), "follow_at_close": rec(v[2], v[3])}
                        for k, v in sorted(self.bucket.items(), key=lambda kv: [b[2] for b in SPREAD_BUCKETS].index(kv[0]))},
        }


class Total:
    def __init__(self) -> None:
        self.n = self.moved = self.up = 0
        self.move: list[float] = []
        self.closer = self.farther = 0
        self.err_open: list[float] = []
        self.err_close: list[float] = []
        self.follow_open = [0, 0]
        self.follow_close = [0, 0]
        self.over_close = [0, 0]
        self.bucket: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
        self.dir_bucket: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # up/down: over@close w,l

    def add(self, total: float, to: float, tc: float) -> None:
        self.n += 1
        mv = tc - to
        self.err_open.append(abs(total - to))
        self.err_close.append(abs(total - tc))
        oc = 1 if total > tc else -1 if total < tc else 0
        if oc:
            self.over_close[0 if oc == 1 else 1] += 1
            d = "up" if mv > 0 else "down" if mv < 0 else "flat"
            self.dir_bucket[d][0 if oc == 1 else 1] += 1
        if mv == 0:
            return
        self.moved += 1
        self.move.append(mv)
        self.up += mv > 0
        side = 1 if mv > 0 else -1
        e0, e1 = abs(total - to), abs(total - tc)
        self.closer += e1 < e0
        self.farther += e1 > e0
        oo = 1 if total > to else -1 if total < to else 0
        if oo:
            self.follow_open[0 if oo == side else 1] += 1
        if oc:
            self.follow_close[0 if oc == side else 1] += 1
        for lo, hi, name in TOTAL_BUCKETS:
            if lo <= abs(mv) <= hi:
                b = self.bucket[name]
                if oo:
                    b[0 if oo == side else 1] += 1
                if oc:
                    b[2 if oc == side else 3] += 1

    def out(self) -> dict[str, Any]:
        m = self.moved
        return {
            "games": self.n, "moved": m, "moved_pct": round(m / self.n, 3) if self.n else None,
            "up_pct": round(self.up / m, 3) if m else None, "up_down": [self.up, m - self.up],
            "avg_move": round(mean(self.move), 2) if self.move else None,
            "avg_abs_move": round(mean(abs(x) for x in self.move), 2) if self.move else None,
            "close_closer": [self.closer, self.farther],
            "close_closer_pct": round(self.closer / (self.closer + self.farther), 3) if self.closer + self.farther else None,
            "mae_open": round(mean(self.err_open), 2) if self.err_open else None,
            "mae_close": round(mean(self.err_close), 2) if self.err_close else None,
            "follow_at_open": rec(*self.follow_open), "follow_at_close": rec(*self.follow_close),
            "fade_at_close": rec(self.follow_close[1], self.follow_close[0]),
            "over_at_close": rec(*self.over_close),
            "over_at_close_by_direction": {k: rec(*v) for k, v in self.dir_bucket.items()},
            "by_move": {k: {"follow_at_open": rec(v[0], v[1]), "follow_at_close": rec(v[2], v[3])}
                        for k, v in sorted(self.bucket.items(), key=lambda kv: [b[2] for b in TOTAL_BUCKETS].index(kv[0]))},
        }


class TeamMoney:
    """Per team: how far the line moved toward them (points, + = toward) and how they did at the close."""

    def __init__(self) -> None:
        self.moves: list[float] = []
        self.ats_close = [0, 0]
        self.ats_open = [0, 0]

    def add(self, mv_toward: float, cover_close: int, cover_open: int) -> None:
        self.moves.append(mv_toward)
        if cover_close:
            self.ats_close[0 if cover_close > 0 else 1] += 1
        if cover_open:
            self.ats_open[0 if cover_open > 0 else 1] += 1

    def out(self) -> dict[str, Any]:
        return {"games": len(self.moves), "avg_toward": round(mean(self.moves), 2),
                "toward_n": sum(m > 0 for m in self.moves), "against_n": sum(m < 0 for m in self.moves),
                "ats_close": rec(*self.ats_close), "ats_open": rec(*self.ats_open)}


def analyze(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """rows: {group keys..., margin, total, so, sc, to, tc, h, a, hn, an, hc, ac} -> aggregates."""
    groups = ("all", "our27", "our27_conf", "power_only")
    sp: dict[str, Spread] = defaultdict(Spread)
    tt: dict[str, Total] = defaultdict(Total)
    league_sp: dict[str, Spread] = defaultdict(Spread)
    league_tt: dict[str, Total] = defaultdict(Total)
    season_sp: dict[str, Spread] = defaultdict(Spread)
    season_tt: dict[str, Total] = defaultdict(Total)
    teams: dict[str, TeamMoney] = defaultdict(TeamMoney)
    team_meta: dict[str, dict[str, Any]] = {}
    for r in rows:
        ours = r["hc"] in OUR_CONFS or r["ac"] in OUR_CONFS
        tags = ["all"]
        if ours:
            tags.append("our27")
        if r.get("conf_game") and r["hc"] == r["ac"] and r["hc"] in OUR_CONFS:
            tags.append("our27_conf")
        if r["hc"] in POWER and r["ac"] in POWER:
            tags.append("power_only")
        leagues = {c for c in (r["hc"], r["ac"]) if c in OUR_CONFS}
        if r.get("so") is not None:
            for t in tags:
                sp[t].add(r["margin"], r["so"], r["sc"])
            if ours:
                season_sp[str(r.get("season", ""))].add(r["margin"], r["so"], r["sc"])
            for lg in leagues:
                league_sp[lg].add(r["margin"], r["so"], r["sc"])
            mv = r["sc"] - r["so"]
            for tid, name, conf, sign in ((r["h"], r["hn"], r["hc"], 1), (r["a"], r["an"], r["ac"], -1)):
                if conf in OUR_CONFS:
                    teams[tid].add(-sign * mv, sign * _cover(r["margin"], r["sc"]), sign * _cover(r["margin"], r["so"]))
                    team_meta[tid] = {"name": name, "conf": conf}
        if r.get("to") is not None:
            for t in tags:
                tt[t].add(r["total"], r["to"], r["tc"])
            if ours:
                season_tt[str(r.get("season", ""))].add(r["total"], r["to"], r["tc"])
            for lg in leagues:
                league_tt[lg].add(r["total"], r["to"], r["tc"])
    team_rows = []
    for tid, tm in teams.items():
        if len(tm.moves) >= 10:
            team_rows.append({"id": tid, **team_meta[tid], **tm.out()})
    team_rows.sort(key=lambda x: -x["avg_toward"])
    return {
        "spreads": {g: sp[g].out() for g in groups if g in sp},
        "totals": {g: tt[g].out() for g in groups if g in tt},
        "by_league": {lg: {"spreads": league_sp[lg].out(), "totals": league_tt[lg].out() if lg in league_tt else None}
                      for lg in sorted(league_sp)},
        "by_season": {s: {"spreads": season_sp[s].out(), "totals": season_tt[s].out() if s in season_tt else None}
                      for s in sorted(season_sp)},
        "teams": team_rows,
    }


# ---------------------------------------------------------------- CBBD source


def season_rows(season: int, coverage: dict[str, Any]) -> list[dict[str, Any]]:
    games = cbbd.games_from_team_boxes(cbbd.cached("teams", season) or [])
    d1 = cbbd.d1_ids(games)
    by_id = {g["id"]: g for g in games if g["home"]["id"] in d1 and g["away"]["id"] in d1}
    prov_open: dict[str, int] = defaultdict(int)
    out = []
    dropped = [0, 0]
    for ln in cbbd.cached("lines", season) or []:
        g = by_id.get(str(ln.get("gameId")))
        if not g:
            continue
        books = {b.get("provider"): b for b in ln.get("lines") or []}
        for p, b in books.items():
            if isinstance(b.get("spreadOpen"), (int, float)) or isinstance(b.get("overUnderOpen"), (int, float)):
                prov_open[p or "?"] += 1
        margin = g["home"]["pts"] - g["away"]["pts"]
        total = g["home"]["pts"] + g["away"]["pts"]
        order = [p for p in PROVIDERS if p in books] + [p for p in books if p not in PROVIDERS]
        spread = tot = None
        sbook = tbook = None
        for p in order:
            b = books[p]
            if spread is None and b.get("spreadOpen") is not None and b.get("spread") is not None:
                spread = clean_spread(b.get("spreadOpen"), b.get("spread"), margin)
                sbook = p
                if spread is None:
                    dropped[0] += 1
            if tot is None and b.get("overUnderOpen") is not None and b.get("overUnder") is not None:
                tot = clean_total(b.get("overUnderOpen"), b.get("overUnder"), total)
                tbook = p
                if tot is None:
                    dropped[1] += 1
        if spread is None and tot is None:
            continue
        out.append({
            "season": season, "conf_game": g["conference_game"], "neutral": g["neutral"],
            "h": g["home"]["id"], "a": g["away"]["id"], "hn": g["home"]["name"], "an": g["away"]["name"],
            "hc": g["home"]["conf"], "ac": g["away"]["conf"], "margin": margin, "total": total,
            "so": spread[0] if spread else None, "sc": spread[1] if spread else None,
            "to": tot[0] if tot else None, "tc": tot[1] if tot else None, "sbook": sbook, "tbook": tbook,
        })
    coverage[str(season)] = {"d1_games": len(by_id), "with_open": len(out),
                             "spread_pairs": sum(r["so"] is not None for r in out),
                             "total_pairs": sum(r["to"] is not None for r in out),
                             "junk_dropped": dropped, "providers_with_open": dict(prov_open),
                             "spread_book": dict(_count(r["sbook"] for r in out if r["sbook"]))}
    print("season", season, coverage[str(season)], flush=True)
    return out


def _count(xs: Iterable[Any]) -> dict[Any, int]:
    c: dict[Any, int] = defaultdict(int)
    for x in xs:
        c[x] += 1
    return c


def main(lo: int, hi: int) -> None:
    coverage: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for s in range(lo, hi + 1):
        rows += season_rows(s, coverage)
    result = {"generated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "source": "CollegeBasketballData.com",
              "seasons": [lo, hi], "coverage": coverage, **analyze(rows)}
    # Same tests split by the provider whose open/close pair was used: CBBD's Bovada "close" is often
    # hours before tip (see linemove_check.json), so a stale close would flatter "follow the move".
    by_book: dict[str, Any] = {}
    for key, bk in (("spreads", "sbook"), ("totals", "tbook")):
        for b in sorted({r[bk] for r in rows if r[bk]}):
            sub = [r if r[bk] == b else {**r, "so": None, "to": None} for r in rows]
            sub = [{**r, "so": r["so"] if key == "spreads" else None, "to": r["to"] if key == "totals" else None} for r in sub]
            by_book[f"{key}|{b}"] = analyze(sub)[key]
    result["by_book"] = by_book
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=1))
    print(json.dumps({k: result[k] for k in ("spreads", "totals")}, indent=1))


# ---------------------------------------------------------------- when are CBBD's "open" and "close" taken?


def _nm(n: str) -> str:
    n = (n or "").lower().replace("&", "and").replace("saint ", "st ").replace("state", "st").replace("'", "").replace(".", "")
    return "".join(ch for ch in n if ch.isalnum())


def check_timing() -> None:
    """Fetch CBBD lines for Nov 9-30 2026 (a few calls, NOT cached, so the live season's cache stays clean) and
    compare each provider's open and close with our own half-hourly Odds API path for the same game.
    Answers: is CBBD's 'close' the real close, and how long before tip is its 'open'? Aggregates only."""
    from datetime import date
    from statistics import median
    from . import book
    import requests
    with requests.Session() as s:
        rows = cbbd.fetch_window(cbbd.KINDS["lines"], 2027, date(2026, 11, 9), date(2026, 11, 30),
                                 lambda path, params: cbbd.get(path, params, s))
    print("cbbd 2027 line rows", len(rows), flush=True)
    retail = ("draftkings", "fanduel", "betmgm", "espnbet", "betrivers", "hardrockbet", "bovada", "betonlineag", "pinnacle")
    paths: dict[str, list[tuple[float, float | None, float | None, dict[str, Any]]]] = defaultdict(list)
    meta: dict[str, tuple[datetime, str, str]] = {}
    for snap in book.load_odds(2027):
        cap = datetime.fromisoformat(snap["captured_at"])
        for eid, com, h, a, books in snap["events"]:
            c = datetime.fromisoformat(com.replace("Z", "+00:00"))
            if cap >= c:
                continue
            meta[eid] = (c, h, a)
            sp = [v[0] for k, v in books.items() if k in retail and v and v[0] is not None]
            tt = [v[2] for k, v in books.items() if k in retail and v and v[2] is not None]
            paths[eid].append(((c - cap).total_seconds() / 3600, median(sp) if len(sp) >= 3 else None,
                               median(tt) if len(tt) >= 3 else None, books))
    by_day: dict[str, list[str]] = defaultdict(list)
    for eid, (c, h, a) in meta.items():
        by_day[c.date().isoformat()].append(eid)
    stats: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    matched = 0
    for r in rows:
        try:
            c = datetime.fromisoformat(str(r.get("startDate")).replace("Z", "+00:00"))
        except ValueError:
            continue
        hn, an = _nm(r.get("homeTeam")), _nm(r.get("awayTeam"))
        eid = None
        for d in {c.date().isoformat(), (c - timedelta(hours=8)).date().isoformat(), (c + timedelta(hours=8)).date().isoformat()}:
            for e in by_day.get(d, []):
                mc, mh, ma = meta[e]
                if abs((mc - c).total_seconds()) < 6 * 3600 and _nm(mh).startswith(hn) and _nm(ma).startswith(an):
                    eid = e
        if not eid or len(paths[eid]) < 5:
            continue
        matched += 1
        p = paths[eid]
        for b in r.get("lines") or []:
            prov = b.get("provider") or "?"
            for key, idx, opn in (("spread", 1, "spreadOpen"), ("overUnder", 2, "overUnderOpen")):
                close, op = b.get(key), b.get(opn)
                pts = [(x[0], x[idx]) for x in p if x[idx] is not None]
                if not pts:
                    continue
                if isinstance(close, (int, float)):
                    stats[f"{prov}|{key}|close"]["diff_vs_true_close"].append(close - pts[-1][1])
                    # hours-before-tip of the last time our consensus equalled CBBD's close
                    eq = [h for h, v in pts if v == close]
                    if eq:
                        stats[f"{prov}|{key}|close"]["last_match_hrs"].append(min(eq))
                if isinstance(op, (int, float)):
                    stats[f"{prov}|{key}|open"]["diff_vs_first_seen"].append(op - pts[0][1])
                    eq = [h for h, v in pts if v == op]
                    if eq:
                        stats[f"{prov}|{key}|open"]["first_match_hrs"].append(max(eq))
    out: dict[str, Any] = {"cbbd_rows": len(rows), "matched_games": matched, "by": {}}
    for k, d in stats.items():
        o = {}
        for name, xs in d.items():
            if not xs:
                continue
            o[name] = {"n": len(xs), "mean": round(mean(xs), 2), "median": round(median(xs), 2),
                       "exact_pct": round(sum(x == 0 for x in xs) / len(xs), 3) if name.startswith("diff") else None,
                       "within_half_pct": round(sum(abs(x) <= 0.5 for x in xs) / len(xs), 3) if name.startswith("diff") else None,
                       "abs_mean": round(mean(abs(x) for x in xs), 2)}
        out["by"][k] = o
    path = SHARED_DIR / "model" / "linemove_check.json"
    path.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
