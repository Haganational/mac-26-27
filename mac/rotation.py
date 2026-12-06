"""Rotations from ESPN play-by-play substitutions, for The Daily Gamer (Dec 2026).

ESPN's summary feed logs every "X subbing in/out for <team>" as a Substitution play with the
player's id. Walking those plays from the box score's starters gives each player's stints on the
floor, the order the bench came in, and the five-man units with their minutes and plus-minus.
Checked Dec 6 2026 on Kent State at Toledo: stint minutes land within about half a minute of the
box score's minutes.
"""
from __future__ import annotations

from collections import Counter
from typing import Any


def elapsed(period: int, clock: str) -> int:
    """Seconds since tip for a period number and a game clock like "15:55" (20-minute halves, 5-minute OTs)."""
    try:
        m, s = clock.split(":")
        left = int(m) * 60 + int(float(s))
    except (ValueError, AttributeError):
        return 0
    if period <= 2:
        return (period - 1) * 1200 + 1200 - left
    return 2400 + (period - 3) * 300 + 300 - left


def team_rotation(plays: list[dict[str, Any]], team_id: str, starters: list[str], home: bool, periods: int) -> dict[str, Any] | None:
    """Stints, bench order and lineups for one team. None when the feed has no substitutions for it."""
    subs = [p for p in plays if (p.get("type") or {}).get("text") == "Substitution" and (p.get("team") or {}).get("id") == team_id]
    if not subs or len(starters) != 5:
        return None
    end = 2400 + 300 * max(0, periods - 2)
    on = set(starters)
    start = {p: 0 for p in on}
    stints: dict[str, list[list[int]]] = {}
    bench: list[str] = []
    secs: Counter = Counter()
    pm: Counter = Counter()
    state = {"t": 0, "m": 0, "five": frozenset(on)}

    def margin(p: dict[str, Any]) -> int:
        d = int(p.get("homeScore") or 0) - int(p.get("awayScore") or 0)
        return d if home else -d

    def close(t: int, m: int) -> None:
        if len(state["five"]) == 5 and t > state["t"]:
            secs[state["five"]] += t - state["t"]
            pm[state["five"]] += m - state["m"]
        state["t"], state["m"] = t, m

    i = 0
    while i < len(subs):
        t = elapsed((subs[i].get("period") or {}).get("number", 1), (subs[i].get("clock") or {}).get("displayValue", "0:00"))
        batch = []
        while i < len(subs) and elapsed((subs[i].get("period") or {}).get("number", 1), (subs[i].get("clock") or {}).get("displayValue", "0:00")) == t:
            batch.append(subs[i])
            i += 1
        close(t, margin(batch[0]))
        moves = []
        for b in batch:
            parts = b.get("participants") or []
            pid = ((parts[0] if parts else {}).get("athlete") or {}).get("id")
            text = (b.get("text") or "").lower()
            if pid:
                moves.append((pid, "subbing out" in text))
        for pid, out in moves:  # outs first, so a same-second swap never shows six
            if out and pid in on:
                on.discard(pid)
                stints.setdefault(pid, []).append([start.pop(pid), t])
        for pid, out in moves:
            if not out and pid not in on:
                on.add(pid)
                start[pid] = t
                if pid not in starters and pid not in bench:
                    bench.append(pid)
        state["five"] = frozenset(on)
    last = plays[-1] if plays else {}
    close(end, margin(last))
    for pid in on:
        stints.setdefault(pid, []).append([start[pid], end])
    return {"starters": starters, "bench": bench, "stints": stints, "end": end,
            "lineups": [{"five": sorted(k), "sec": v, "pm": pm[k]} for k, v in secs.most_common(8)]}


def from_summary(summary: dict[str, Any], starters_by_team: dict[str, list[str]]) -> dict[str, Any]:
    """{team_espn_id: rotation} for both teams; empty when the feed has no play-by-play."""
    plays = summary.get("plays") or []
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    out: dict[str, Any] = {}
    for c in comp.get("competitors") or []:
        tid = c.get("id")
        periods = len(c.get("linescores") or []) or 2
        r = team_rotation(plays, tid, starters_by_team.get(tid, []), c.get("homeAway") == "home", periods)
        if r:
            out[tid] = r
    return out


def linescores(summary: dict[str, Any]) -> dict[str, list[int]]:
    """{team_espn_id: [first half, second half, OT...]} from the summary header."""
    comp = ((summary.get("header") or {}).get("competitions") or [{}])[0]
    out = {}
    for c in comp.get("competitors") or []:
        try:
            out[c["id"]] = [int(x.get("displayValue", x.get("value", 0))) for x in c.get("linescores") or []]
        except (TypeError, ValueError, KeyError):
            continue
    return out
