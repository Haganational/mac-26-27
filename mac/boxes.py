"""All-Conference Watch (Mondays) and Elevators (Fridays): Matthew's twice-weekly data boxes (Dec 6 2026).

Matthew, Dec 6 2026: "a twice weekly smaller column, publishing on the days our newsletter doesn't. Mainly a data
and visual box. All conference watch one day and elevators the other day. We never highlight the same team twice
in a row. Elevators can be streaking, playing above expectation, or rising in conference or national rankings."
Monday is All-Conference Watch, Friday is Elevators (his pick, Dec 6).

Each edition is two files that land together, on a dispatch/ draft branch his desk lists:

    data/boxes/<kind>/<YYYY-MM-DD>.json   the box: numbers only, written by `python -m mac.boxes sheet`
    notes/dispatches/<date>-<kind>.md     the column: his byline, a short lead and one line per team, with
                                          `box: <kind>/<date>` so the article page draws the box above the words

    python -m mac.boxes sheet elevators [YYYY-MM-DD]   # writes the box file and prints it (the facts sheet)
    python -m mac.boxes sheet watch [YYYY-MM-DD]
    python -m mac.boxes check <kind> <YYYY-MM-DD>      # box + column: no repeats, numbers from the box, banned phrases

How a run drafts them: data/boxes/WRITING.md.

No repeats, for teams only: an Elevator sits out the next Elevators box. The player watch has no repeat rule
(Matthew, Dec 7 2026: "No repeat only reply to team stuff. Players stay.").

The floor is a team's rank among all D-I teams in The National Poll (our ratings, rk_poll), as on the site.
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import replace
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import ROOT, SHARED_DIR

DIR = SHARED_DIR / "boxes"
NOTES = ROOT / "notes" / "dispatches"
KINDS = ("watch", "elevators")
LANES = {"streak": "Streaking", "beat": "Above expectation", "league": "Rising in the league", "national": "Rising nationally"}
FIRST_WATCH = date(2026, 12, 14)  # the rotation counts weeks from here
PER_WATCH = 6
ELEVATORS = 5
MAX_PER_CONF = 2
BANNED = ("here's the thing", "here's the rub", "here's the part", "only time will tell", "in fairness", "from x to y",
          "make no mistake", "it's not just", "not just a", "let that sink in", "!",
          "last word: matthew's")  # the old placeholder; it published by accident through Dec 25 2026


# ---------------------------------------------------------------- shared pieces


def _et():
    from .schedule_view import ET
    return ET


def _leagues() -> list[Any]:
    from .leagues import ALL
    return list(ALL.values())


def rotation_order() -> list[str]:
    from .weekly import ROTATION
    return [k for day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun") for k in ROTATION[day]]


def watch_leagues(day: date) -> list[str]:
    order = rotation_order()
    week = max(0, (day - FIRST_WATCH).days // 7)
    start = (week * PER_WATCH) % len(order)
    return [order[(start + i) % len(order)] for i in range(PER_WATCH)]


def _through(day: date) -> str:
    return (day - timedelta(days=1)).strftime("%b %-d")


def _cutoff(day: date) -> datetime:
    """A box written for `day` counts games through the night before (Eastern)."""
    return datetime.combine(day, time(5, 0), tzinfo=_et()).astimezone(timezone.utc)


def _ratings(as_of: datetime) -> tuple[dict[str, dict[str, Any]], float, list[dict[str, Any]], Any, Any]:
    """Every D-I team's ratings row as of a moment, with rk_poll, as the site computes them."""
    from . import model, ratings as R
    _, prior, rows, names = model.current_ratings(as_of)
    r = R.fit(rows, as_of, model.PARAMS, prior)
    table = R.team_table(r, [x for x in rows if x["date"] < as_of], names)
    model.add_poll(table, R.fit(rows, as_of, replace(model.PARAMS, half_life=model.POLL_HALF_LIFE), prior))
    return {t["id"]: t for t in table}, r.hca, rows, prior, names


def _floor(t: dict[str, Any] | None) -> int | None:
    if not t or not t.get("games"):
        return None
    return t.get("rk_poll") or t.get("rk_adj_em")


def _when(g: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(g["date"].replace("Z", "+00:00"))


def _schedule(lg: Any) -> list[dict[str, Any]]:
    try:
        return json.loads((lg.data_dir / "schedule.json").read_text()).get("games", [])
    except (OSError, ValueError):
        return []


def _records(lg: Any, games: list[dict[str, Any]], before: datetime) -> dict[str, dict[str, Any]]:
    """Overall and league W-L and the active streak for each of a league's teams, from its own schedule."""
    rec = {t.key: {"w": 0, "l": 0, "cw": 0, "cl": 0, "run": []} for t in lg.teams}
    for g in sorted(games, key=_when):
        if not g.get("completed") or g["home"].get("score") is None or _when(g) >= before:
            continue
        for s, o in (("home", "away"), ("away", "home")):
            k = g[s].get("key")
            if k not in rec:
                continue
            won = g[s]["score"] > g[o]["score"]
            r = rec[k]
            r["w" if won else "l"] += 1
            if g.get("conference_game"):
                r["cw" if won else "cl"] += 1
            r["run"].append("W" if won else "L")
    for r in rec.values():
        run = r.pop("run")
        n = 0
        for x in reversed(run):
            if x != run[-1]:
                break
            n += 1
        r["streak"] = f"{run[-1]}{n}" if run else ""
        r["streak_n"] = n if run else 0
        r["streak_w"] = bool(run) and run[-1] == "W"
    return rec


def _sim_places(lg: Any, games: list[dict[str, Any]], table: dict[str, dict[str, Any]], hca: float,
                before: datetime) -> dict[str, float]:
    """Projected league finish (1 = first) from the 10,000-run league sim, with only games before `before` played."""
    from . import confsim
    keys = [t.key for t in lg.teams]
    cut = []
    for g in games:
        if g.get("completed") and _when(g) >= before:
            g = {**g, "completed": False}
        cut.append(g)
    sim = confsim.simulate(keys, cut, {"hca": hca, "teams": list(table.values())}, runs=4000)
    exp = {k: v["exp_w"] for k, v in sim.items()}
    return {k: 1 + sum(1 for o in exp.values() if o > w + 1e-9) for k, w in exp.items()}


def previous(kind: str, day: date, root: Path = DIR) -> dict[str, Any] | None:
    """The newest Elevators box dated before `day`. The no-repeat rule is for teams only (Matthew, Dec 7 2026:
    "No repeat only reply to team stuff. Players stay."), so the player watch neither sits anyone out nor is barred."""
    if kind != "elevators":
        return None
    best = None
    for k in ("elevators",):
        for f in (root / k).glob("*.json") if (root / k).exists() else []:
            try:
                d = date.fromisoformat(f.stem)
            except ValueError:
                continue
            if d < day and (best is None or d > best[0]):
                best = (d, f)
    return json.loads(best[1].read_text()) if best else None


def highlighted(box: dict[str, Any] | None) -> set[str]:
    if not box:
        return set()
    if box.get("kind") == "elevators":
        return {t["key"] for t in box.get("teams", [])}
    return set()  # player watch: players may repeat


# ---------------------------------------------------------------- the sheet


def _context(day: date) -> dict[str, Any]:
    now = _cutoff(day)
    then = now - timedelta(days=7)
    table_now, hca, rows, prior, names = _ratings(now)
    table_then, hca_then, _, _, _ = _ratings(then)
    from . import model, ratings as R
    proj = R.walk_forward([x for x in rows if x["date"] < now], model.PARAMS, prior)
    _SHORTS.update({k: v.get("short") for k, v in table_now.items() if v.get("short")})
    return {"now": now, "then": then, "tn": table_now, "tt": table_then, "hca": hca, "hca_then": hca_then, "proj": proj}


def _team_rows(ctx: dict[str, Any], leagues: list[Any]) -> dict[str, dict[str, Any]]:
    now, then = ctx["now"], ctx["then"]
    out: dict[str, dict[str, Any]] = {}
    by_id: dict[str, list[dict[str, Any]]] = {}
    for g in ctx["proj"]:
        for s in ("home", "away"):
            by_id.setdefault(g[s], []).append(g)
    for lg in leagues:
        games = _schedule(lg)
        rec = _records(lg, games, now)
        try:
            p_now = _sim_places(lg, games, ctx["tn"], ctx["hca"], now)
            p_then = _sim_places(lg, games, ctx["tt"], ctx["hca_then"], then)
        except Exception as e:  # noqa: BLE001 - the other lanes still work
            print(f"{lg.key}: league sim skipped ({e!r})", file=sys.stderr)
            p_now = p_then = {}
        for t in lg.teams:
            last = sorted(by_id.get(t.espn_id, []), key=lambda g: g["date"])[-4:]
            beat = []
            for g in last:
                home = g["home"] == t.espn_id
                margin = (g["pts_h"] - g["pts_a"]) * (1 if home else -1)
                exp = g["proj"]["margin"] * (1 if home else -1)
                opp = g["away_name"] if home else g["home_name"]
                beat.append({"date_et": g["date"].astimezone(_et()).strftime("%b %-d"), "opp": opp, "site": "vs" if home else "at",
                             "score": f"{max(g['pts_h'], g['pts_a'])}-{min(g['pts_h'], g['pts_a'])}", "won": margin > 0,
                             "margin": margin, "model_margin": round(exp, 1), "beat_by": round(margin - exp, 1)})
            r = rec.get(t.key, {})
            out[t.key] = {
                "key": t.key, "team": t.short, "conf": lg.short, "conf_key": lg.key, "color": t.color,
                "href": f"{lg.path}teams/{t.key}.html",
                "record": f"{r.get('w', 0)}-{r.get('l', 0)}", "conf_record": f"{r.get('cw', 0)}-{r.get('cl', 0)}",
                "cw": r.get("cw", 0), "cl": r.get("cl", 0), "w": r.get("w", 0), "l": r.get("l", 0),
                "streak": r.get("streak", ""), "streak_n": r.get("streak_n", 0), "streak_w": r.get("streak_w", False),
                "floor": _floor(ctx["tn"].get(t.espn_id)), "floor_last_week": _floor(ctx["tt"].get(t.espn_id)),
                "net_per_100": round((ctx["tn"].get(t.espn_id) or {}).get("adj_em", 0.0), 1),
                "last4": beat, "beat_total": round(sum(b["beat_by"] for b in beat), 1) if len(beat) >= 3 else None,
                "proj_place": p_now.get(t.key), "proj_place_last_week": p_then.get(t.key),
            }
    return out


def _lane_lists(teams: dict[str, dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    rows = list(teams.values())
    nat = [r for r in rows if r["floor"] and r["floor_last_week"] and r["floor_last_week"] - r["floor"] >= 15]
    lea = [r for r in rows if r["proj_place"] and r["proj_place_last_week"] and r["proj_place_last_week"] - r["proj_place"] >= 2]
    return {
        "streak": sorted((r for r in rows if r["streak_w"] and r["streak_n"] >= 4), key=lambda r: (-r["streak_n"], r["floor"] or 999)),
        "beat": sorted((r for r in rows if (r["beat_total"] or 0) >= 15), key=lambda r: -r["beat_total"]),
        "league": sorted(lea, key=lambda r: (-(r["proj_place_last_week"] - r["proj_place"]), r["proj_place"])),
        "national": sorted(nat, key=lambda r: -(r["floor_last_week"] - r["floor"])),
    }


def _move(r: dict[str, Any], lane: str) -> str:
    if lane == "streak":
        return f"{r['streak_n']} straight wins"
    if lane == "beat":
        return f"beat our model by {r['beat_total']:g} points over its last {len(r['last4'])} games"
    if lane == "league":
        return f"projected league finish up from {r['proj_place_last_week']} to {r['proj_place']}"
    return f"up from {r['floor_last_week']} to {r['floor']} among all D-I teams"


def elevators(day: date) -> dict[str, Any]:
    ctx = _context(day)
    teams = _team_rows(ctx, _leagues())
    barred = highlighted(previous("elevators", day))
    lanes = _lane_lists(teams)
    picked: list[dict[str, Any]] = []
    per_conf: dict[str, int] = {}

    def ok(r: dict[str, Any]) -> bool:
        return r["key"] not in barred and r["key"] not in {p["key"] for p in picked} and per_conf.get(r["conf_key"], 0) < MAX_PER_CONF

    order = ["streak", "national", "beat", "league"]
    pos = {k: 0 for k in order}
    while len(picked) < ELEVATORS and any(pos[k] < len(lanes[k]) for k in order):
        for lane in order:
            if len(picked) >= ELEVATORS:
                break
            while pos[lane] < len(lanes[lane]) and not ok(lanes[lane][pos[lane]]):
                pos[lane] += 1
            if pos[lane] < len(lanes[lane]):
                r = lanes[lane][pos[lane]]
                pos[lane] += 1
                picked.append({**r, "lane": lane, "lane_label": LANES[lane], "move": _move(r, lane)})
                per_conf[r["conf_key"]] = per_conf.get(r["conf_key"], 0) + 1
    bench = {lane: [{"team": r["team"], "conf": r["conf"], "move": _move(r, lane)} for r in lst if r["key"] not in barred][:8]
             for lane, lst in lanes.items()}
    return {"kind": "elevators", "date": day.isoformat(), "through": _through(day),
            "built_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "sat_out": sorted(barred), "teams": picked, "also_qualified": bench,
            "note": "floor = rank among all D-I teams in The National Poll (rk_poll). beat = final margin minus our model's "
                    "pregame margin, last 4 D-I games. league = projected finish from the league sim, now vs 7 days ago."}


def _line_game(g: dict[str, Any]) -> str:
    h, a = g["home"], g["away"]
    win, lose = (h, a) if h["score"] > a["score"] else (a, h)
    return f"{_short(win)} {win['score']}, {_short(lose)} {lose['score']}"


_SHORTS: dict[str, str] = {}  # every D-I team's short name by ESPN id, filled by _context


def _short(side: dict[str, Any]) -> str:
    from .leagues import ALL
    for lg in ALL.values():
        for t in lg.teams:
            if t.key == side.get("key") or t.espn_id == side.get("espn_id"):
                return t.short
    return _SHORTS.get(side.get("espn_id") or "") or side.get("name") or ""


def _tv(g: dict[str, Any]) -> str:
    b = g.get("broadcasts") or []
    return b[0].get("name", "") if b else ""


def _gmsc(p: dict[str, Any]) -> float:
    """Hollinger's Game Score for one box-score line."""
    g = lambda k: p.get(k) or 0  # noqa: E731
    return (g("pts") + 0.4 * g("fgm") - 0.7 * g("fga") - 0.4 * (g("fta") - g("ftm")) + 0.7 * g("oreb") + 0.3 * g("dreb")
            + g("stl") + 0.7 * g("ast") + 0.7 * g("blk") - 0.4 * g("pf") - g("to"))


def _players(lg: Any, before: datetime) -> list[dict[str, Any]]:
    """Every regular in a league, ranked by average Game Score in games before `before`.
    A regular has played at least 60% of his team's games and 20 minutes a game."""
    ours = {t.espn_id: t for t in lg.teams}
    team_games: dict[str, int] = {}
    acc: dict[str, dict[str, Any]] = {}
    d = lg.data_dir / "boxscores"
    for f in sorted(d.glob("*.json")) if d.exists() else []:
        try:
            box = json.loads(f.read_text())
        except ValueError:
            continue
        when = box.get("date")
        if not when or datetime.fromisoformat(when.replace("Z", "+00:00")) >= before:
            continue
        for tid in {p["team_espn_id"] for p in box.get("players", [])} & set(ours):
            team_games[tid] = team_games.get(tid, 0) + 1
        for p in box.get("players", []):
            t = ours.get(p.get("team_espn_id"))
            if not t or p.get("dnp") or not p.get("min"):
                continue
            a = acc.setdefault(p["espn_id"], {"id": p["espn_id"], "name": p["name"], "pos": p.get("position"), "team": t.short,
                                               "key": t.key, "tid": t.espn_id, "color": t.color, "href": f"{lg.path}teams/{t.key}.html",
                                               "gp": 0, "min": 0, "pts": 0, "reb": 0, "ast": 0, "gs": 0.0})
            a["gp"] += 1
            for k in ("min", "pts", "reb", "ast"):
                a[k] += p.get(k) or 0
            a["gs"] += _gmsc(p)
    out = []
    for a in acc.values():
        tg = team_games.get(a["tid"], 0)
        if not tg or a["gp"] < 0.6 * tg or a["min"] / a["gp"] < 20:
            continue
        n = a["gp"]
        out.append({k: a[k] for k in ("id", "name", "pos", "team", "key", "color", "href", "gp")} |
                   {"mpg": round(a["min"] / n, 1), "ppg": round(a["pts"] / n, 1), "rpg": round(a["reb"] / n, 1),
                    "apg": round(a["ast"] / n, 1), "gmsc": round(a["gs"] / n, 1)})
    out.sort(key=lambda r: (-r["gmsc"], -r["ppg"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


def watch(day: date) -> dict[str, Any]:
    """All-Conference Watch: who would make each league's first team today (Matthew, Dec 6 2026: "all conference
    i meant a player watch"). Six leagues a week, all 27 in turn."""
    from .leagues import ALL
    now = _cutoff(day)
    then = now - timedelta(days=7)
    lgs = [ALL[k] for k in watch_leagues(day) if k in ALL]
    cards = []
    for lg in lgs:
        cur = _players(lg, now)
        old = {r["id"]: r["rank"] for r in _players(lg, then)}
        try:
            net = {p["id"]: p.get("net") for p in json.loads((lg.data_dir / "model" / "players.json").read_text()).get("players", [])}
        except (OSError, ValueError):
            net = {}
        for r in cur:
            r["rank_last_week"] = old.get(r["id"])
            r["move"] = (r["rank_last_week"] - r["rank"]) if r["rank_last_week"] else None
            r["box_rating"] = net.get(r["id"])
        top = cur[:7]
        pool = top
        pick = max(pool, key=lambda r: (r["move"] if r["move"] is not None else 99 if r["rank"] <= 7 else -99, -r["rank"]), default=None)
        nxt = None
        if pick:
            for g in sorted(_schedule(lg), key=_when):
                if not g.get("completed") and _when(g) >= now and pick["key"] in (g["home"].get("key"), g["away"].get("key")):
                    home = g["home"].get("key") == pick["key"]
                    opp = _short(g["away"] if home else g["home"]) or (g["away"] if home else g["home"]).get("name")
                    nxt = {"text": f"{'vs.' if home or g.get('neutral_site') else 'at'} {opp}",
                           "when_et": _when(g).astimezone(_et()).strftime("%a %b %-d, %-I:%M %p ET"), "tv": _tv(g)}
                    break
        cards.append({"key": lg.key, "short": lg.short, "name": lg.name, "href": f"{lg.path}index.html",
                      "first_team": top[:5], "knocking": top[5:7],
                      "watch": ({k: pick[k] for k in ("id", "name", "team", "key", "href", "ppg", "rpg", "apg", "gmsc", "rank",
                                                       "rank_last_week", "move", "box_rating", "gp")} | {"next": nxt}) if pick else None})
    return {"kind": "watch", "date": day.isoformat(), "through": _through(day),
            "built_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"), "leagues": cards,
            "note": "First team = the five regulars (60% of team games, 20+ minutes) with the best average Game Score "
                    "(Hollinger). rank_last_week = same ranking a week ago; move > 0 = climbing. box_rating = our player "
                    "rating, points per 100 better than an average D-I player (+5 is all-conference). The Watch player "
                    "may be swapped for another of the seven. Players may repeat week to week."}


# ---------------------------------------------------------------- the page


def load(ref: str | None, root: Path = DIR) -> dict[str, Any] | None:
    """`box: elevators/2026-12-11` on a dispatch -> the box, ready for templates/_box.html."""
    if not ref:
        return None
    m = re.fullmatch(r"\s*(watch|elevators)/(\d{4}-\d{2}-\d{2})\s*", ref)
    if not m:
        return None
    f = root / m.group(1) / f"{m.group(2)}.json"
    try:
        box = json.loads(f.read_text())
    except (OSError, ValueError):
        return None
    if box.get("kind") == "elevators":
        for t in box.get("teams", []):
            t["dial"] = dial(t.get("floor"), t.get("floor_last_week"))
    return box


def dial(now: int | None, then: int | None, n: int = 365) -> dict[str, Any]:
    """The floor dial's geometry (viewBox 0 0 150 84): the basement (rank 365) at far left, the penthouse (1) at far right.
    Needles: this week solid, last week dashed."""
    import math
    cx, cy, r = 75.0, 70.0, 58.0

    def pt(rank: int, rad: float) -> tuple[float, float]:
        a = math.radians(180.0 * (n - min(max(rank, 1), n)) / (n - 1))
        a = math.pi - a  # 365 -> 180 deg (left), 1 -> 0 deg (right)
        return round(cx + rad * math.cos(a), 1), round(cy - rad * math.sin(a), 1)

    ticks = []
    for rk in (365, 300, 200, 100, 1):
        (x1, y1), (x2, y2), (lx, ly) = pt(rk, r - 2), pt(rk, r + 6), pt(rk, r - 13)
        ticks.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2, "lx": lx, "ly": round(ly + 3.5, 1), "label": rk})
    out: dict[str, Any] = {"cx": cx, "cy": cy, "face": f"M {cx - r - 8} {cy} A {r + 8} {r + 8} 0 0 1 {cx + r + 8} {cy} Z", "ticks": ticks}
    if now:
        out["now"] = dict(zip(("x", "y"), pt(now, r - 4)))
    if then:
        out["then"] = dict(zip(("x", "y"), pt(then, r - 6)))
    return out


# ---------------------------------------------------------------- the check


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?", text))


def check(kind: str, day: date, root: Path = DIR, notes: Path = NOTES) -> list[str]:
    errs = []
    f = root / kind / f"{day.isoformat()}.json"
    if not f.exists():
        return [f"no box file {f}"]
    box = json.loads(f.read_text())
    barred = highlighted(previous(kind, day, root))
    mine = highlighted(box)
    if mine & barred:
        errs.append(f"repeats from the last edition: {sorted(mine & barred)}")
    if kind == "elevators":
        if len(box.get("teams", [])) != ELEVATORS:
            errs.append(f"{len(box.get('teams', []))} elevators, want {ELEVATORS}")
        confs: dict[str, int] = {}
        for t in box.get("teams", []):
            confs[t["conf_key"]] = confs.get(t["conf_key"], 0) + 1
        if any(v > MAX_PER_CONF for v in confs.values()):
            errs.append("more than two elevators from one conference")
    md = notes / f"{day.isoformat()}-{'elevators' if kind == 'elevators' else 'all-conference-watch'}.md"
    if not md.exists():
        errs.append(f"no column file {md}")
        return errs
    text = md.read_text()
    if f"box: {kind}/{day.isoformat()}" not in text:
        errs.append("column is missing its box: line")
    body = text.split("---", 2)[-1]
    low = body.lower().replace("’", "'")
    errs += [f"banned phrase: {b!r}" for b in BANNED if b in low]
    facts = _numbers(json.dumps(box)) | _numbers(day.strftime("%Y %m %d %B")) | {"1", "2", "3", "4", "5", "6", "7", "10", "27", "286"}
    stray = sorted(_numbers(body) - facts, key=lambda s: float(s))
    if stray:
        errs.append(f"numbers not in the box: {stray}")
    if len(body.split()) > 260:
        errs.append(f"{len(body.split())} words; keep it near 150")
    return errs


def main() -> None:
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "sheet" and a[1] in KINDS:
        day = date.fromisoformat(a[2]) if len(a) > 2 else datetime.now(_et()).date()
        box = elevators(day) if a[1] == "elevators" else watch(day)
        (DIR / a[1]).mkdir(parents=True, exist_ok=True)
        (DIR / a[1] / f"{day.isoformat()}.json").write_text(json.dumps(box, indent=1, default=str) + "\n")
        json.dump(box, sys.stdout, indent=1, default=str)
        print()
        return
    if len(a) == 3 and a[0] == "check" and a[1] in KINDS:
        errs = check(a[1], date.fromisoformat(a[2]))
        print("\n".join(errs) if errs else "ok")
        sys.exit(1 if errs else 0)
    if a[:1] == ["rotation"]:
        day = date.fromisoformat(a[1]) if len(a) > 1 else FIRST_WATCH
        for i in range(6):
            d = day + timedelta(days=7 * i)
            print(d, ", ".join(watch_leagues(d)))
        return
    print(__doc__)
    sys.exit(2)


if __name__ == "__main__":
    main()
