"""Head coaches for every school on the site, into data/coaches.json.

ESPN's public core API lists each team's head coach for the season. A few schools lag
there (a June hire, a mid-season change), so OVERRIDES wins, each with its source.
MAC research files (data/research/<key>.json) still win on MAC team pages, where they
carry tenure and notes; this file is the plain name for every card on all 27 editions.

    python tools/coaches.py            # refresh data/coaches.json
"""

from __future__ import annotations

import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mac.leagues import ALL  # noqa: E402

SEASON = 2027  # ESPN names a season by the year it ends: 2026-27
BASE = f"https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/{SEASON}"
OUT = ROOT / "data" / "coaches.json"

# Checked by hand Nov 29, 2026; ESPN had no coach or a stale one for these.
OVERRIDES = {
    "nicholls": {"name": "Darion Brown", "source": "https://geauxcolonels.com/staff-directory/darion-brown/496"},
    "utsa": {"name": "Nick Bowman", "interim": True,
             "source": "https://fieldlevelmedia.com/ncaab/utsa-parts-ways-with-head-coach-in-wake-of-dwi-arrest/"},
}


def get(url: str) -> dict:
    with urllib.request.urlopen(url.replace("http://", "https://"), timeout=20) as r:
        return json.load(r)


def espn_coach(espn_id: str) -> str:
    items = get(f"{BASE}/teams/{espn_id}/coaches").get("items") or []
    if not items:
        return ""
    c = get(items[0]["$ref"])
    return f"{c.get('firstName', '')} {c.get('lastName', '')}".strip()


def main() -> None:
    teams = [t for lg in ALL.values() for t in lg.teams]
    with ThreadPoolExecutor(12) as ex:
        names = dict(zip([t.key for t in teams], ex.map(lambda t: espn_coach(t.espn_id), teams)))
    out = {}
    for t in teams:
        row = OVERRIDES.get(t.key) or ({"name": names[t.key], "source": f"{BASE}/teams/{t.espn_id}/coaches"} if names[t.key] else None)
        if row:
            out[t.key] = row
    missing = [t.key for t in teams if t.key not in out]
    OUT.write_text(json.dumps({"season": "2026-27", "checked_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                               "coaches": out}, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(out)} coaches written; missing: {missing or 'none'}")


if __name__ == "__main__":
    main()
