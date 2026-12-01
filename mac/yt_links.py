"""Put the team and town links in the descriptions of our films on YouTube.

Matthew, Dec 1 2026: "Let's do 5" (play 5 of the local search plan). The films in data/films.json are
each pinned to a team page; this adds the way back: a short block at the end of the film's YouTube
description with its town page and its team page. A film that already carries the block is left alone,
so the job is safe to run again whenever films.json grows.

  python -m mac.yt_links          # dry run: print what would change
  python -m mac.yt_links --apply  # write the descriptions (needs the YT_* secrets)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from . import honors, towns
from .config import SITE_BASE
from .leagues import ALL
from .youtube import API, _call, access_token

MARK = "hardwoodbricks.com/towns/"  # a description that has this already carries the block
# Films about a town that are not pinned to a team page in films.json.
EXTRA = {"LDZuB5yRDd8": "ohio"}  # Spring Forward (Athens, 1997)


def team_page(team_key: str) -> tuple[str, str] | None:
    """('Ohio Bobcats', 'https://hardwoodbricks.com/teams/ohio.html') for a team key in any edition."""
    for lg in ALL.values():
        for t in lg.teams:
            if t.key == team_key:
                return t.name, f"{SITE_BASE}{lg.path}teams/{t.key}.html"
    return None


def block(team_key: str, base: str = SITE_BASE) -> str:
    """The lines we append: the town first (the film is about the place), then the team."""
    lines = []
    town = towns.team_link(team_key)
    if town:
        lines.append(f"More from {town['label']}: {base}{town['href']}")
    team = team_page(team_key)
    if team:
        lines.append(f"{team[0]} schedule, scores and roster: {team[1]}")
    return "\n".join(lines)


def with_links(description: str, team_key: str) -> str | None:
    """The new description, or None when nothing should change. The block goes above the closing
    hashtag line when there is one, so YouTube still shows those hashtags."""
    add = block(team_key)
    if not add or MARK in description:
        return None
    lines = description.rstrip().split("\n")
    if lines and lines[-1].lstrip().startswith("#"):
        head = "\n".join(lines[:-1]).rstrip()
        out = f"{head}\n\n{add}\n\n{lines[-1]}"
    else:
        out = f"{description.rstrip()}\n\n{add}"
    return out if len(out) <= 5000 else None


def plan() -> dict[str, str]:
    """{video id: team key} for every pinned film."""
    return {**EXTRA, **{f["youtube"]: key for key, films in honors.films().items() for f in films if f.get("youtube")}}


def run(token: str, apply: bool) -> list[dict[str, Any]]:
    want = plan()
    got = _call(f"{API}/videos?part=snippet&maxResults=50&id={','.join(want)}", token)[0].get("items", [])
    report = []
    for v in got:
        sn = v["snippet"]
        new = with_links(sn.get("description", ""), want[v["id"]])
        row = {"id": v["id"], "title": sn["title"], "team": want[v["id"]], "change": bool(new)}
        if new and apply:
            # videos.update replaces the whole snippet: send back everything we are not changing.
            keep = {k: sn[k] for k in ("title", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage") if k in sn}
            _call(f"{API}/videos?part=snippet", token, json.dumps({"id": v["id"], "snippet": {**keep, "description": new}}).encode(), method="PUT")
            row["applied"] = True
        if new:
            row["added"] = block(want[v["id"]])
        report.append(row)
    missing = sorted(set(want) - {v["id"] for v in got})
    if missing:
        report.append({"missing": missing})
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    cid, secret, refresh = (os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        print("yt_links: no YT_* secrets; the plan is:")
        for vid, key in plan().items():
            print(f"  {vid} ({key}):\n    " + block(key).replace("\n", "\n    "))
        return
    for row in run(access_token(cid, secret, refresh), a.apply):
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
    sys.exit(0)
