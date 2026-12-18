"""The AAO News Service wire (Matthew, Dec 18 2026: "publish articles from the AAO news wire, use a red background and
its own font. tagged and run on each team page and appropriate team player and conference page").

AAO ("Associated Aggregated Open AI") files one story per school every 14 days into Matthew's Google Drive:
"AAO News Service/01 - Dispatches" and its nightly folders ("AAO pilot - Dec 18-24, 2026"). Each is a Markdown file:

    2026-12-17 - 331 - Eastern Washington Eagles - One game, three tipoffs and a bus to Cheney.md
    (date - ESPN team id - team - headline; the id can be missing, then the team name is matched)

    # Headline
    **AAO News Service**
    Cheney, Washington · Dec. 17, 2026
    Body, with its sources linked close to each claim.

This turns each into an original article (format: article, wire: aao) filed with its team, so it runs on the team's
page, its conference's edition (Fieldhouse Notes, news feed, news sitemap, so Bluesky too), the tag pages, and the page of every
player it names. front: no keeps the national front page for the house's own notes. Wire stories wear the wire's own look (templates: .wire, red sheet, Courier Prime).

Desk checks before a story runs (a story that fails is held and listed, never half-published): the AAO credit line,
a headline, a team we cover, at least two outside sources linked, and at least 150 words. A changed file in Drive
updates the same article (data/wire/ledger.json, keyed by Drive file id).

Drive access is the same service account as the HB Outbox (GDRIVE_SA_JSON); the AAO folder must be shared with it.
Optional variable AAO_WIRE_ID = the "AAO News Service" folder id; without it the folder is found by name.
`python -m mac.wire <dir>` files the stories in a local folder instead (trial runs, tests).
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT

WIRE = "aao"
CREDIT = "AAO News Service"
FOLDER_NAME = "AAO News Service"
# Matthew's "AAO News Service" folder (shared Viewer with the service account Dec 18 2026). A search by name can miss a
# folder shared with a service account, so the id is the default; the AAO_WIRE_ID variable overrides it.
DEFAULT_ID = "1Q4RPxewD95zaVh6giFWLyRE_PvgL_nXZ"
DIR_MIME = "application/vnd.google-apps.folder"
LEDGER = ROOT / "data" / "wire" / "ledger.json"
HELD = ROOT / "data" / "wire" / "held.json"
NOTES = ROOT / "notes" / "dispatches"
MIN_WORDS = 150
MIN_SOURCES = 2
SITE = re.compile(r"\]\(https?://(?:www\.)?hardwoodbricks\.com(/[^)\s]*)\)")
OUTSIDE = re.compile(r"\]\((https?://(?!(?:www\.)?hardwoodbricks\.com)[^)\s]+)\)")
NAME_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})\s*-\s*(?:(\d+)\s*-\s*)?(.+?)\s*-\s*(.+?)\.(?:md|txt|markdown)$", re.I)


def teams_by_espn() -> dict[str, tuple[str, str]]:
    """ESPN team id -> (team key, league key), across all 27 editions (a team in two keeps its first, MAC first)."""
    from .config import LEAGUES
    out: dict[str, tuple[str, str]] = {}
    for lg in sorted(LEAGUES.values(), key=lambda l: l.key != "mac"):
        for t in lg.teams:
            out.setdefault(str(t.espn_id), (t.key, lg.key))
    return out


def team_of(espn_id: str, team_name: str) -> tuple[str, str]:
    by = teams_by_espn()
    if espn_id and espn_id in by:
        return by[espn_id]
    from .config import LEAGUES
    for lg in sorted(LEAGUES.values(), key=lambda l: l.key != "mac"):
        for t in lg.teams:
            if team_name and team_name.strip().lower() in (t.name.lower(), t.short.lower()):
                return t.key, lg.key
    return "", ""


def parse_story(name: str, text: str) -> dict[str, Any]:
    """One wire file -> {title, dateline, date, espn_id, team_name, body, problems}."""
    m = NAME_RE.match(name)
    date, espn_id, team_name = (m.group(1), m.group(2) or "", m.group(3)) if m else ("", "", "")
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    lines = text.split("\n")
    title, credit, dateline, start = "", False, "", 0
    for i, ln in enumerate(lines):
        s = ln.strip()
        if not s:
            continue
        if not title and s.startswith("# "):
            title = s[2:].strip()
            continue
        if not credit and re.fullmatch(r"\*\*\s*AAO News Service\s*\*\*\\?", s.rstrip()):
            credit = True
            continue
        if credit and not dateline and "·" in s and len(s) < 120:
            dateline = s
            start = i + 1
            break
        start = i
        break
    body = "\n".join(lines[start:]).strip()
    body = SITE.sub(r"](\1)", body)  # our own pages: site-root links, opened in the same tab
    problems = []
    if not credit:
        problems.append("no AAO News Service credit line")
    if not title:
        problems.append("no headline")
    words = len(re.sub(r"\]\([^)]*\)", "]", body).split())
    if words < MIN_WORDS:
        problems.append(f"only {words} words (needs {MIN_WORDS})")
    sources = {u for u in OUTSIDE.findall(body)}
    if len(sources) < MIN_SOURCES:
        problems.append(f"{len(sources)} outside source(s) linked (needs {MIN_SOURCES})")
    if not date:
        m2 = re.search(r"([A-Z][a-z]{2,8})\.? (\d{1,2}), (\d{4})", dateline)
        if m2:
            for fmt in ("%b %d %Y", "%B %d %Y"):
                try:
                    date = datetime.strptime(f"{m2.group(1)[:3] if fmt.startswith('%b') else m2.group(1)} {m2.group(2)} {m2.group(3)}", fmt).strftime("%Y-%m-%d")
                    break
                except ValueError:
                    pass
    return {"title": title, "dateline": dateline, "date": date, "espn_id": espn_id, "team_name": team_name,
            "body": body, "words": words, "problems": problems}


def slug_for(date: str, title: str, filed: datetime) -> str:
    """<date>-aao-<headline words>-<HHMM Eastern it hit the wire>: the time is what notes._published reads."""
    w = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    from zoneinfo import ZoneInfo
    return f"{date}-aao-" + "-".join(w[:6])[:52].strip("-") + "-" + filed.astimezone(ZoneInfo("America/New_York")).strftime("%H%M")


def dispatch_text(story: dict[str, Any], team: str, league: str, source: str, now: datetime) -> str:
    meta = [f"kind: wire", f"wire: {WIRE}", f"author: {CREDIT}", f"title: {story['title']}", "format: article", "front: no"]
    if team:
        meta.append(f"team: {team}")
    if league:
        meta.append(f"league: {league}")
    if story["dateline"]:
        meta.append(f"dateline: {story['dateline']}")
    meta.append(f"date: {story['date'] or now.strftime('%Y-%m-%d')}")
    meta.append(f"source: {source}")
    return "---\n" + "\n".join(m.replace("\n", " ") for m in meta) + "\n---\n\n" + story["body"] + "\n"


def _read(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def file_one(name: str, text: str, key: str, modified: str, ledger: dict[str, Any], held: dict[str, Any],
             notes_dir: Path, now: datetime, created: datetime | None = None) -> str | None:
    """File one wire story. Returns the dispatch stem when it was written (new or changed), else None."""
    seen = ledger.get(key)
    if seen and seen.get("modified") == modified:
        return None
    story = parse_story(name, text)
    team, league = team_of(story["espn_id"], story["team_name"])
    if not team:
        story["problems"].append(f"no team we cover for '{story['team_name'] or name}'")
    if story["problems"]:
        first = (held.get(key) or {}).get("seen") or now.isoformat(timespec="seconds")
        held[key] = {"file": name, "problems": story["problems"], "seen": first}
        print(f"held {name}: {'; '.join(story['problems'])}")
        return None
    held.pop(key, None)
    stem = (seen or {}).get("stem") or slug_for(story["date"] or now.strftime("%Y-%m-%d"), story["title"], created or now)
    notes_dir.mkdir(parents=True, exist_ok=True)
    (notes_dir / f"{stem}.md").write_text(dispatch_text(story, team, league, f"AAO wire: {name}", now), encoding="utf-8")
    ledger[key] = {"stem": stem, "modified": modified, "file": name, "team": team, "league": league}
    print(f"{'updated' if seen else 'filed'} {name} -> {league}/{team} {stem}")
    return stem


def save(ledger: dict[str, Any], held: dict[str, Any]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=1, sort_keys=True) + "\n")
    HELD.write_text(json.dumps(held, indent=1, sort_keys=True) + "\n")


def run_local(folder: Path, notes_dir: Path = NOTES) -> list[str]:
    now = datetime.now(timezone.utc)
    ledger, held = _read(LEDGER), _read(HELD)
    done = []
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".markdown"):
            stem = file_one(p.name, p.read_text(encoding="utf-8"), f"local:{p.name}",
                            str(int(p.stat().st_mtime)), ledger, held, notes_dir, now)
            if stem:
                done.append(stem)
    save(ledger, held)
    return done


def run_drive(drive: Any, notes_dir: Path = NOTES, root: str = "") -> list[str]:
    """Every wire story under the AAO folder (its nightly folders included). Skips files touched in the last 2 minutes."""
    now = datetime.now(timezone.utc)
    root = root or os.environ.get("AAO_WIRE_ID", "").strip() or DEFAULT_ID
    if not root:
        hits = drive.list(f"name = '{FOLDER_NAME}' and mimeType = '{DIR_MIME}' and trashed = false")
        root = hits[0]["id"] if hits else ""
    if not root:
        print(f'No "{FOLDER_NAME}" folder is shared with the service account yet: the wire is off.')
        return []
    ledger, held = _read(LEDGER), _read(HELD)
    done, queue, seen_dirs, stories = [], [root], set(), 0
    while queue:
        d = queue.pop()
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        for f in drive.list(f"'{d}' in parents and trashed = false"):
            if f["mimeType"] == DIR_MIME:
                if not re.search(r"editorial|program", f["name"], re.I):  # the desk's guide and program, not stories
                    queue.append(f["id"])
                continue
            if not NAME_RE.match(f["name"]):
                continue
            stories += 1
            mod = datetime.fromisoformat(f["modifiedTime"].replace("Z", "+00:00"))
            if (now - mod).total_seconds() < 120:
                continue
            if (ledger.get(f["id"]) or {}).get("modified") == f["modifiedTime"]:
                continue
            _, data = drive.download(f)
            made = datetime.fromisoformat((f.get("createdTime") or f["modifiedTime"]).replace("Z", "+00:00"))
            stem = file_one(f["name"], data.decode("utf-8", "replace"), f["id"], f["modifiedTime"], ledger, held, notes_dir, now, made)
            if stem:
                done.append(stem)
    save(ledger, held)
    print(f"wire: {len(seen_dirs)} folder(s), {stories} wire file(s) seen, {len(done)} new or changed, {len(held)} held")
    return done


def main(argv: list[str]) -> int:
    if argv:
        done = run_local(Path(argv[0]))
    else:
        raw = os.environ.get("GDRIVE_SA_JSON", "").strip()
        if not raw:
            print("GDRIVE_SA_JSON not set: the wire is off.")
            return 0
        from .drivebox import Drive, access_token
        done = run_drive(Drive(access_token(json.loads(raw))))
    print(f"wire: {len(done)} stor{'y' if len(done) == 1 else 'ies'} filed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
