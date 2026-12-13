"""The national mid awards (Matthew, Dec 13 2026): the All-National-American Team, the Mid-National Player of the
Year race and the National-Mid Coach of the Year race, across all 286 schools in our 27 editions.

The conference version is All-Conference Watch (mac/boxes.py, Mondays): same Game Score lens, one league at a time.
This is the national ballot. Data is ours and public: ESPN box scores, our team ratings and our player ratings
(mac/player_ratings.py). No KenPom, no Torvik.

Player of the Year ballot (one score per player, regulars only: 60% of his team's games, 20+ minutes, 5+ games)
    55%  Value      player rating (points per 100 better than an average D-I player, tied to his team's rating)
                    above a replacement level of -2, times his share of the team's minutes
    30%  Production average Game Score (Hollinger) per game
    15%  Winning    his team's rating in The National Poll
Each part is a z-score across the national pool; the board shows the ballot as a share of the leader's (leader = 100).

All-National-American Team: the top of that ballot, three fives. Each five carries at least two guards and two
forwards/centers when the pool allows, and no school puts two men on the same five.

Coach of the Year ballot (teams with 5+ D-I games)
    45%  Climb      rating now minus where the team started (last season's end, regressed: the model's preseason)
    35%  Wins over expected   actual wins minus the wins the preseason ratings expected, game by game
    20%  Standing   rank in The National Poll
The coach is whoever data/coaches.json names (ESPN plus hand-checked overrides).

    python -m mac.awards build [YYYY-MM-DD]   # data/awards/<date>.json + data/awards/latest.json
"""
from __future__ import annotations

import json
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import SHARED_DIR

DIR = SHARED_DIR / "awards"
REPLACEMENT = -2.0
POY_W = {"value": 0.55, "prod": 0.30, "team": 0.15}
COY_W = {"climb": 0.45, "woe": 0.35, "stand": 0.20}
MIN_GP = 5
BACKS = {"G", "PG", "SG"}


def _z(xs: list[float]) -> list[float]:
    if len(xs) < 2:
        return [0.0 for _ in xs]
    m, s = statistics.fmean(xs), statistics.pstdev(xs) or 1.0
    return [(x - m) / s for x in xs]


def _leagues() -> list[Any]:
    from .leagues import ALL
    return list(ALL.values())


def _player_ratings(lg: Any) -> dict[str, dict[str, Any]]:
    try:
        return {p["id"]: p for p in json.loads((lg.data_dir / "model" / "players.json").read_text()).get("players", [])}
    except (OSError, ValueError):
        return {}


def _href(lg: Any, p: dict[str, Any], team_key: str) -> str:
    from .player_pages import path
    f = lg.site_dir / path({"name": p["name"], "espn_id": p["id"]})
    return f"{lg.path}{path({'name': p['name'], 'espn_id': p['id']})}" if f.exists() else f"{lg.path}teams/{team_key}.html"


def players(now: datetime, table: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """The national Player of the Year ballot, best first."""
    from .boxes import _players
    pool = []
    for lg in _leagues():
        rated = _player_ratings(lg)
        teams = {t.key: t for t in lg.teams}
        for b in _players(lg, now):
            pr = rated.get(b["id"])
            t = teams.get(b["key"])
            if not pr or not t or b["gp"] < MIN_GP or pr.get("net") is None:
                continue
            team = table.get(t.espn_id) or {}
            pool.append({
                "id": b["id"], "name": b["name"], "pos": (b.get("pos") or pr.get("pos") or "").upper(),
                "team": t.short, "team_key": t.key, "color": t.color, "conf": lg.short, "conf_key": lg.key,
                "href": _href(lg, b, t.key), "team_href": f"{lg.path}teams/{t.key}.html",
                "gp": b["gp"], "mpg": b["mpg"], "ppg": b["ppg"], "rpg": b["rpg"], "apg": b["apg"], "gmsc": b["gmsc"],
                "ts": pr.get("ts"), "usage": pr.get("usage"), "rating": round(pr["net"], 1),
                "value": round((pr["net"] - REPLACEMENT) * b["mpg"] / 40, 2),
                "team_em": team.get("poll_em") or 0.0, "team_rank": team.get("rk_poll"),
            })
    if not pool:
        return []
    zs = {k: _z([p[f] for p in pool]) for k, f in (("value", "value"), ("prod", "gmsc"), ("team", "team_em"))}
    for i, p in enumerate(pool):
        p["score"] = sum(POY_W[k] * zs[k][i] for k in POY_W)
        p["parts"] = {k: round(zs[k][i], 2) for k in POY_W}
    pool.sort(key=lambda p: -p["score"])
    top = pool[0]["score"]
    floor = pool[min(len(pool) - 1, 99)]["score"]
    for i, p in enumerate(pool, 1):
        p["rank"] = i
        # share of the leader, with the 100th man at 0: readable, and it moves when the gap moves
        p["ballot"] = round(100 * (p["score"] - floor) / (top - floor), 1) if top > floor else 0.0
        p["score"] = round(p["score"], 3)
        p.pop("team_em", None)
    return pool


def _is_back(p: dict[str, Any]) -> bool:
    return p["pos"] in BACKS


def all_american(pool: list[dict[str, Any]], fives: int = 3) -> list[list[dict[str, Any]]]:
    """Three fives off the top of the ballot: 2+ guards and 2+ frontcourt men per five, one man per school per five."""
    left = list(pool[:80])
    out: list[list[dict[str, Any]]] = []
    for _ in range(fives):
        five: list[dict[str, Any]] = []
        for p in left:
            if len(five) == 5:
                break
            if p["team_key"] in {x["team_key"] for x in five}:
                continue
            backs = sum(_is_back(x) for x in five)
            bigs = len(five) - backs
            # leave room for two of each
            if _is_back(p) and backs >= 3 and bigs < 2:
                continue
            if not _is_back(p) and bigs >= 3 and backs < 2:
                continue
            five.append(p)
        for p in five:
            left.remove(p)
        out.append(five)
    return out


def coaches(now: datetime, table: dict[str, dict[str, Any]], rows: list[dict[str, Any]], prior: Any,
            hca: float) -> list[dict[str, Any]]:
    """The national Coach of the Year ballot, best first."""
    from .confsim import win_prob
    from .boxes import _records, _schedule
    try:
        names = json.loads((SHARED_DIR / "coaches.json").read_text()).get("coaches", {})
    except (OSError, ValueError):
        names = {}
    pre: dict[str, dict[str, float]] = {}
    for tid, t in prior.teams.items():
        pre[tid] = {"adj_em": t["o"] - t["d"], "adj_t": 68.0 + t.get("t", 0.0)}
    pre_rank = {tid: i for i, (tid, _) in enumerate(sorted(pre.items(), key=lambda kv: -kv[1]["adj_em"]), 1)}
    woe: dict[str, float] = {}
    for g in rows:
        if g["date"] >= now:
            continue
        p = win_prob(pre.get(g["home"]), pre.get(g["away"]), bool(g.get("neutral")), hca)
        hw = 1.0 if g["pts_h"] > g["pts_a"] else 0.0
        woe[g["home"]] = woe.get(g["home"], 0.0) + hw - p
        woe[g["away"]] = woe.get(g["away"], 0.0) + (1 - hw) - (1 - p)
    out = []
    for lg in _leagues():
        rec = _records(lg, _schedule(lg), now)
        for t in lg.teams:
            row = table.get(t.espn_id)
            if not row or (row.get("games") or 0) < MIN_GP:
                continue
            c = names.get(t.key) or {}
            r = rec.get(t.key, {})
            start = pre.get(t.espn_id, {}).get("adj_em", 0.0)
            out.append({
                "team": t.short, "team_key": t.key, "color": t.color, "conf": lg.short, "conf_key": lg.key,
                "href": f"{lg.path}teams/{t.key}.html", "coach": c.get("name") or "", "interim": bool(c.get("interim")),
                "record": f"{r.get('w', 0)}-{r.get('l', 0)}", "w": r.get("w", 0), "l": r.get("l", 0),
                "start_em": round(start, 1), "now_em": round(row["adj_em"], 1), "climb": round(row["adj_em"] - start, 1),
                "start_rank": pre_rank.get(t.espn_id), "rank": row.get("rk_poll"),
                "woe": round(woe.get(t.espn_id, 0.0), 1),
            })
    if not out:
        return []
    zs = {"climb": _z([c["climb"] for c in out]), "woe": _z([c["woe"] for c in out]),
          "stand": _z([-(c["rank"] or 365) for c in out])}
    for i, c in enumerate(out):
        c["score"] = round(sum(COY_W[k] * zs[k][i] for k in COY_W), 3)
    out.sort(key=lambda c: -c["score"])
    top, floor = out[0]["score"], out[min(len(out) - 1, 99)]["score"]
    for i, c in enumerate(out, 1):
        c["ballot_rank"] = i
        c["ballot"] = round(100 * (c["score"] - floor) / (top - floor), 1) if top > floor else 0.0
    return out


def conference_leaders(pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each league's best man on the national ballot: the Player of the Year favorite in all 27."""
    seen: dict[str, dict[str, Any]] = {}
    for p in pool:
        seen.setdefault(p["conf_key"], p)
    return sorted(seen.values(), key=lambda p: p["rank"])  # best national rank first


def previous(day: date, root: Path = DIR) -> dict[str, Any] | None:
    """The newest snapshot 6+ days older than `day`: arrows read against a week ago."""
    best = None
    for f in root.glob("2*.json") if root.exists() else []:
        try:
            d = date.fromisoformat(f.stem)
        except ValueError:
            continue
        if d <= day - timedelta(days=6) and (best is None or d > best[0]):
            best = (d, f)
    return json.loads(best[1].read_text()) if best else None


def build(day: date | None = None) -> dict[str, Any]:
    from .boxes import _cutoff, _ratings, _through
    from .schedule_view import ET
    day = day or datetime.now(ET).date()
    now = _cutoff(day)
    table, hca, rows, prior, _ = _ratings(now)
    pool = players(now, table)
    coy = coaches(now, table, rows, prior, hca)
    # a week ago, for the Coach race we can refit honestly; players read last week's snapshot
    then = now - timedelta(days=7)
    t_then, hca_then, _, _, _ = _ratings(then)
    coy_then = {c["team_key"]: c["ballot_rank"] for c in coaches(then, t_then, rows, prior, hca_then)}
    old = previous(day)
    old_p = {p["id"]: p["rank"] for p in (old or {}).get("players", [])}
    for p in pool:
        p["rank_last_week"] = old_p.get(p["id"])
    for c in coy:
        c["rank_last_week"] = coy_then.get(c["team_key"])
    aa = all_american(pool)
    return {
        "date": day.isoformat(), "through": _through(day), "built_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "pool": len(pool), "teams_rated": len(coy), "weights": {"poy": POY_W, "coy": COY_W, "replacement": REPLACEMENT},
        "poy": pool[:25], "all_american": aa, "honorable": [p for p in pool[15:40] if p not in sum(aa, [])][:15],
        "conference_leaders": conference_leaders(pool), "coy": coy[:25],
        "players": [{"id": p["id"], "rank": p["rank"]} for p in pool[:200]],
    }


def page_context(root: Path = DIR) -> dict[str, Any] | None:
    try:
        return json.loads((root / "latest.json").read_text())
    except (OSError, ValueError):
        return None


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] != "build":
        print(__doc__)
        return
    day = date.fromisoformat(args[1]) if len(args) > 1 else None
    out = build(day)
    DIR.mkdir(parents=True, exist_ok=True)
    text = json.dumps(out, indent=1)
    (DIR / f"{out['date']}.json").write_text(text)
    (DIR / "latest.json").write_text(text)
    print(f"awards {out['date']}: {out['pool']} players, {out['teams_rated']} teams")
    for p in out["poy"][:10]:
        print(f"  {p['rank']:>2} {p['name']:<24} {p['team']:<16} {p['conf']:<10} rtg {p['rating']:+5.1f} gmsc {p['gmsc']:4.1f} "
              f"{p['ppg']}/{p['rpg']}/{p['apg']}  ballot {p['ballot']}")
    print("COY")
    for c in out["coy"][:10]:
        print(f"  {c['ballot_rank']:>2} {c['coach']:<22} {c['team']:<16} {c['record']:<6} climb {c['climb']:+5.1f} "
              f"woe {c['woe']:+4.1f} rk {c['rank']} (pre {c['start_rank']})")


if __name__ == "__main__":
    main()
