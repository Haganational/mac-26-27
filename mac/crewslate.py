"""crew.json: the game slate the Ask the Crew box can talk about (Matthew, Dec 17 2026).

His first real question, "what's the best game tomorrow night?", got nothing: the crew only saw page
titles. The hub build now writes site/crew.json with every game our 27 editions have from today through
three days out (Eastern), each with tip time, TV, both records, AP ranks, our D-I rating ranks, the
model's spread / total / win chance, the market line when we have one, and a "watch" score for picking
the best game: two good teams (by our rating ranks), a close projected margin, a ranked team, a
conference game. templates/static/crew.js sends the slice of it that fits the question with each ask.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .leagues import ALL as LEAGUES
from .schedule_view import ET

DAYS = 4  # today plus three


def _ap() -> dict[str, dict[str, Any]]:
    try:
        from . import polls
        snap = polls.load()
        if not snap or snap.get("season") != polls.SEASON:
            return {}
        return {r["espn_id"]: {"rank": r["rank"], "record": r.get("record", "")}
                for r in (snap.get("polls", {}).get("ap") or {}).get("ranked", []) if r.get("espn_id")}
    except Exception:  # noqa: BLE001 - polls are a garnish
        return {}


def watch_score(g: dict[str, Any]) -> float:
    """Higher is a better watch: good teams, close game, rankings, league stakes."""
    rk = [r for r in (g.get("home_rk"), g.get("away_rk")) if r]
    quality = 365 - (sum(rk) / len(rk) if rk else 250)  # 0..365, both teams' D-I rating rank
    spread = g.get("spread")
    close = 12 - min(abs(spread), 24) if spread is not None else 0  # +12 a pick'em, -12 a 24-point mismatch
    ranked = sum(8 for r in (g.get("home_ap"), g.get("away_ap")) if r)
    return round(quality / 10 + close + ranked + (4 if g.get("conf") else 0), 1)


def _side(t: dict[str, Any], rec: dict[str, str], ap: dict[str, dict[str, Any]]) -> tuple[str, str, int | None, int | None]:
    name = t.get("short") or t.get("name") or t.get("abbr") or "?"
    eid = str(t.get("espn_id") or "")
    a = ap.get(eid) or {}
    record = rec.get(t.get("key") or "") or a.get("record") or ""
    return name, record, a.get("rank"), ((t.get("rt") or {}).get("rk_adj_em"))


def slate(site_root: Path, now: datetime | None = None) -> dict[str, Any]:
    now = (now or datetime.now(timezone.utc)).astimezone(ET)
    days = {(now.date() + timedelta(days=i)).isoformat() for i in range(DAYS)}
    ap = _ap()
    seen: set[str] = set()
    games: list[dict[str, Any]] = []
    for lg in LEAGUES.values():
        f = (site_root / lg.path if lg.path else site_root) / "data.json"
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        rec = {s["key"]: f"{s['w']}-{s['l']}" for s in d.get("standings") or [] if s.get("key")}
        for g in d.get("upcoming") or []:
            gid = g.get("game_id")
            if not gid or gid in seen or g.get("completed"):
                continue
            et = g.get("et") or {}
            day = et.get("day_key") or ""
            if not day:
                try:
                    day = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET).date().isoformat()
                except (KeyError, ValueError):
                    continue
            if day not in days:
                continue
            seen.add(gid)
            m = g.get("model") or {}
            mm = m.get("model") or {}
            mk = m.get("market") or {}
            home = {**(g.get("home") or {}), **(m.get("home") or {})}
            away = {**(g.get("away") or {}), **(m.get("away") or {})}
            hn, hr, hap, hrk = _side(home, rec, ap)
            an, ar, aap, ark = _side(away, rec, ap)
            spread = mk.get("spread") if mk.get("spread") is not None else mm.get("spread")
            row = {
                "id": gid, "day": day, "when": " ".join(x for x in (et.get("weekday"), et.get("time")) if x),
                "away": an, "away_rec": ar, "away_ap": aap, "away_rk": ark,
                "home": hn, "home_rec": hr, "home_ap": hap, "home_rk": hrk,
                "neutral": bool(g.get("neutral_site")), "conf": bool(g.get("conference_game")), "league": lg.short,
                "tv": ", ".join(b["name"] for b in (g.get("broadcasts") or [])[:2] if b.get("name")),
                "spread": spread, "spread_src": "line" if mk.get("spread") is not None else ("model" if spread is not None else ""),
                "total": mk.get("total") if mk.get("total") is not None else mm.get("total"),
                "home_win": mm.get("home_win"),
                "u": f"/{lg.path}games/{gid}.html" if (site_root / lg.path / "games" / f"{gid}.html").exists() else f"/{lg.path}tv.html#g{gid}",
            }
            row["watch"] = watch_score(row)
            games.append(row)
    games.sort(key=lambda r: (r["day"], -r["watch"]))
    return {"generated": now.isoformat(timespec="minutes"), "today": now.date().isoformat(),
            "today_label": now.strftime("%A, %B %-d"), "games": games}


def write(site_root: Path) -> int:
    s = slate(site_root)
    (site_root / "crew.json").write_text(json.dumps(s, separators=(",", ":")))
    return len(s["games"])
