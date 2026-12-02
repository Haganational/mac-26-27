"""Backfill one past season of line snapshots from The Odds API's historical endpoint (paid plan).

Cost (The Odds API docs): 10 credits per market per region per historical call. With the ten named
books (one region) and two markets (spreads, totals), each snapshot costs 20 credits. Three snapshots a
day (17:00Z ~7 hours before a 7 PM ET tip, 23:30Z just before it and the next day's open, 02:30Z
just before West Coast tips) over Nov 3 2025 - Mar 15 2026 is about 8,000 credits.

Snapshots are written in the same compact shape the live collector uses
(data/book/<season>/odds/YYYYMMDDTHHMM.json.gz), so the line-move tools read them unchanged.
Files already on disk are skipped, so a stopped run resumes for free. The run stops itself if the
monthly balance would fall under FLOOR, so the live collector always keeps its share.

    python -m mac.odds_history 2025-11-03 2026-03-15
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone

import requests

from . import book
from .config import ODDS_BASE, ODDS_BOOKMAKERS, ODDS_SPORT
from .odds import api_key

TIMES = ((17, 0), (23, 30), (26, 30))  # 26:30 = 02:30Z the next day
FLOOR = 6000
SEASON = 2026


def snapshot(at: datetime) -> tuple[list, dict[str, str]]:
    r = requests.get(f"{ODDS_BASE}/historical/sports/{ODDS_SPORT}/odds", params={
        "apiKey": api_key(), "bookmakers": ",".join(ODDS_BOOKMAKERS), "markets": "spreads,totals",
        "oddsFormat": "american", "dateFormat": "iso", "date": at.strftime("%Y-%m-%dT%H:%M:%SZ")}, timeout=60)
    if r.status_code != 200:
        raise RuntimeError(f"Odds API historical {r.status_code}: {r.text[:300]}")
    body = r.json()
    q = {k: r.headers.get(k, "") for k in ("x-requests-used", "x-requests-remaining", "x-requests-last")}
    q["timestamp"] = body.get("timestamp") or ""
    return body.get("data") or [], q


def run(first: date, last: date) -> dict:
    out = {"fetched": 0, "skipped": 0, "credits": 0, "remaining": None}
    d = first
    while d <= last:
        for h, m in TIMES:
            at = datetime(d.year, d.month, d.day, tzinfo=timezone.utc) + timedelta(hours=h, minutes=m)
            path = book.BOOK_DIR / str(SEASON) / "odds" / f"{at.strftime('%Y%m%dT%H%M')}.json.gz"
            if path.exists():
                out["skipped"] += 1
                continue
            if out["remaining"] is not None and out["remaining"] < FLOOR:
                print("stopping: balance under floor", out, flush=True)
                return out
            events, q = snapshot(at)
            cap = q.get("timestamp") or at.isoformat(timespec="seconds")
            book.write_gz(path, {"captured_at": cap.replace("Z", "+00:00"), "events": book.compact_odds(events),
                                 "historical": True})
            out["fetched"] += 1
            out["credits"] += int(q.get("x-requests-last") or 0)
            out["remaining"] = int(q["x-requests-remaining"]) if q.get("x-requests-remaining") else out["remaining"]
            print(at.isoformat(), len(events), "events", q, flush=True)
        d += timedelta(days=1)
    return out


if __name__ == "__main__":
    a = date.fromisoformat(sys.argv[1])
    b = date.fromisoformat(sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
    print(json.dumps(run(a, b)))
