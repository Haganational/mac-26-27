"""The AP Top 25 and the coaches poll, from ESPN's public rankings feed (Matthew, Dec 1 2026).

Pulled once a day on the 12 UTC collect run (one call). The polls move once a week, so a new snapshot is
written only when ESPN's poll date changes: data/rankings/polls/<poll date>.json, plus data/rankings/polls.json
for the latest. The Rankings Room reads these beside our rating and the NET.

    python -m mac.polls          # fetch and save
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import ESPN_BASE, SEASON, SHARED_DIR
from .leagues import ALL

POLLS_DIR = SHARED_DIR / "rankings" / "polls"
LATEST = SHARED_DIR / "rankings" / "polls.json"
KINDS = {"ap": "AP", "usa": "Coaches"}  # ESPN's poll type -> our label


def _our_keys() -> dict[str, str]:
    return {t.espn_id: t.key for lg in ALL.values() for t in lg.teams}


def _team(entry: dict[str, Any], ours: dict[str, str]) -> dict[str, Any]:
    t = entry.get("team") or {}
    eid = str(t.get("id", ""))
    return {"espn_id": eid, "key": ours.get(eid), "school": t.get("location") or t.get("nickname") or "",
            "record": entry.get("recordSummary", ""), "points": int(entry.get("points") or 0),
            "first": int(entry.get("firstPlaceVotes") or 0)}


def parse(feed: dict[str, Any]) -> dict[str, Any]:
    """ESPN's rankings feed -> {"date", "season", "polls": {"ap"|"usa": {...}}}."""
    ours = _our_keys()
    polls: dict[str, Any] = {}
    dates = []
    for p in feed.get("rankings", []):
        kind = p.get("type")
        if kind not in KINDS:
            continue
        ranked = []
        for e in p.get("ranks", []):
            row = _team(e, ours)
            row["rank"] = int(e.get("current") or 0)
            row["previous"] = int(e.get("previous") or 0) or None
            ranked.append(row)
        others = [_team(e, ours) for e in p.get("others", [])]
        others.sort(key=lambda r: -r["points"])
        date = (p.get("date") or "")[:10]
        dates.append(date)
        polls[kind] = {"label": KINDS[kind], "headline": p.get("headline", ""), "date": date,
                       "ranked": sorted(ranked, key=lambda r: r["rank"]), "others": others}
    return {"date": max(dates) if dates else "", "season": SEASON, "polls": polls}


def ranks(snap: dict[str, Any] | None, kind: str) -> dict[str, dict[str, Any]]:
    """{our team key: {"rank": n or None, "points": votes}} for one poll; unranked vote-getters have rank None."""
    if not snap or snap.get("season") != SEASON or kind not in snap.get("polls", {}):
        return {}
    p = snap["polls"][kind]
    out = {}
    for r in p["ranked"]:
        if r.get("key"):
            out[r["key"]] = {"rank": r["rank"], "points": r["points"]}
    for r in p["others"]:
        if r.get("key") and r["key"] not in out:
            out[r["key"]] = {"rank": None, "points": r["points"]}
    return out


def load(path: Path = LATEST) -> dict[str, Any] | None:
    return json.loads(path.read_text()) if path.exists() else None


def save(snap: dict[str, Any], folder: Path = POLLS_DIR, latest: Path = LATEST) -> str:
    if not snap["polls"] or not snap["date"]:
        return "polls: no AP or coaches poll in the feed; kept the old file"
    folder.mkdir(parents=True, exist_ok=True)
    dated = folder / f"{snap['date']}.json"
    body = json.dumps(snap, indent=1) + "\n"
    new = not dated.exists()
    dated.write_text(body)
    latest.write_text(body)
    sizes = ", ".join(f"{p['label']} {len(p['ranked'])}+{len(p['others'])}" for p in snap["polls"].values())
    return f"polls: {snap['date']} ({sizes}){' new week' if new else ''}"


def fetch() -> str:
    import requests
    r = requests.get(f"{ESPN_BASE}/rankings", timeout=30)
    r.raise_for_status()
    return save(parse(r.json()))


if __name__ == "__main__":
    print(fetch())
