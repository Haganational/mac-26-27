"""The daily team card post (Matthew, Dec 19 2026: "One a day: Bluesky, FB, IG").

Each morning, after that day's BricksIt Weekly papers are out, one of their lead team cards (weeklyart/) goes up
as a standalone post with a link to its paper. The pick rotates through the day's papers by date, and only a
card the issue itself shows counts (same team, same hold rules as the page), so the post never disagrees with
the paper it links to.

    python -m mac.teamart --date 2026-12-20 --out out/cards     # writes teamart-<day>-1.jpg and teamart.json

mac.cardpost posts it (kind "teamart").
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from PIL import Image

from . import weekly
from .config import SITE_BASE
from .leagues import ALL

ET = ZoneInfo("America/New_York")


def picks(day: str) -> list[dict[str, Any]]:
    """Every lead card shown by a paper whose newest issue is dated `day`, in rotation order."""
    out = []
    for key in weekly.due(date.fromisoformat(day)):
        issue = weekly.latest(key)
        lg = ALL.get(key)
        if not issue or not lg or issue.get("date") != day:
            continue
        art = weekly.lead_art(issue, key, list(lg.teams))
        if not art:
            continue
        p = weekly.PAPERS.get(key) or {}
        paper = (p.get("name") or weekly.NAME).replace("*", "")
        out.append({**art, "league": key, "league_short": lg.short, "paper": paper,
                    "url": f"{SITE_BASE}{lg.path}weekly.html", "lead": (issue.get("lead") or {}).get("headline", ""),
                    "row": (weekly.art_manifest().get(key) or {}).get(art["team_key"]) or {}})
    return out


def choose(day: str) -> dict[str, Any] | None:
    have = picks(day)
    return have[date.fromisoformat(day).toordinal() % len(have)] if have else None


def captions(c: dict[str, Any]) -> dict[str, str]:
    r = c["row"]
    stat = f"{r.get('stat')}: {r.get('value')}." if r.get("value") else ""
    head = f"{c['team']}, {r.get('headline', '').lower()}." if r.get("headline") else f"{c['team']}."
    body = " ".join(x for x in [head, stat, r.get("supporting", "")] if x)
    tail = f"From {c['paper']}, the {c['league_short']} weekly: {c['url']}"
    long = f"{body}\n\n{tail}\n\n#Midmaxxing #CollegeBasketball"
    short = f"{body}\n\n{tail}"
    if len(short) > 300:
        short = f"{head} {stat}\n\n{tail}"
    return {"facebook": long, "instagram": long.replace(c["url"], "hardwoodbricks.com (link in bio)"), "bluesky": short[:300]}


def render(day: str, out: Path) -> dict[str, Any] | None:
    c = choose(day)
    if not c:
        print(f"teamart: no lead card in today's papers for {day}")
        return None
    out.mkdir(parents=True, exist_ok=True)
    jpg = out / f"teamart-{day}-1.jpg"
    src = weekly.ART_DIR / c["row"]["asset"]
    Image.open(src).convert("RGB").resize((1080, 1350), Image.LANCZOS).save(jpg, "JPEG", quality=90, optimize=True, progressive=True)
    man = {"kind": "teamart", "day": day, "files": [jpg.name], "captions": captions(c), "alt": [c["alt"]], "link": c["url"],
           "team": c["team_key"], "league": c["league"]}
    (out / "teamart.json").write_text(json.dumps(man, indent=1, ensure_ascii=False))
    print(f"teamart: {c['team']} ({c['league']}) for {day}")
    return man


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--out", default="out/cards")
    a = ap.parse_args()
    render(a.date or datetime.now(ET).date().isoformat(), Path(a.out))


if __name__ == "__main__":
    main()
