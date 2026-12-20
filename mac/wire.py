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
# The corrections monitor (Matthew, Dec 19 2026: "AAO can serve as a corrections monitor for us"): AAO checks our pages
# against official sources as it reports and leaves "correction" notes for the desk. Each one is listed here, open until
# the desk checks it against the source it cites and fixes (or rejects) it. Nothing on the site changes on AAO's word alone.
CORRECTIONS = ROOT / "data" / "wire" / "corrections.json"
CORRECTION_RE = re.compile(r"\bcorrect(?:ion|ed|s)?\b|\bwrong\b|\bnot \d+[–-]\d+\b|still says|still lists", re.I)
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


def team_of(espn_id: str, team_name: str, body: str = "") -> tuple[str, str]:
    """The team a story is filed with: the ESPN id in its file name, else the team named there, else the first of our team
    pages the story links, else the one school in the town the file is named for (the sprint names files by place)."""
    by = teams_by_espn()
    if espn_id and espn_id in by:
        return by[espn_id]
    from .config import LEAGUES
    if team_name:
        from .towns import _facts
        town = team_name.split(" and ")[0].strip().lower().replace(".", "")
        hits = [k for k, f in _facts().items() if str(f.get("town") or "").lower().replace(".", "") == town]
        if len(hits) == 1:
            for lg in LEAGUES.values():
                if any(t.key == hits[0] for t in lg.teams):
                    return hits[0], lg.key
    for lg in sorted(LEAGUES.values(), key=lambda l: l.key != "mac"):
        for t in lg.teams:
            if team_name and team_name.strip().lower() in (t.name.lower(), t.short.lower()):
                return t.key, lg.key
    m = re.search(r"\]\((?:https?://(?:www\.)?hardwoodbricks\.com)?/(?:([a-z0-9]+)/)?teams/([a-z0-9-]+)\.html\)", body or "")
    if m:
        lk, tk = m.group(1) or "mac", m.group(2)
        if lk in LEAGUES and any(t.key == tk for t in LEAGUES[lk].teams):
            return tk, lk
    return named_team(body)


def named_team(text: str) -> tuple[str, str]:
    """The school a story is about when its file is named for a town we can't place: the team of ours the story names most
    (a mention in the headline, which comes in as '# Headline', counts triple). Ties or no mention -> none, so the desk holds it."""
    from .config import LEAGUES
    if not text:
        return "", ""
    hm = re.search(r"^# (.+)$", text, re.M)
    head = (hm.start(1), hm.end(1)) if hm else (0, 0)
    spans: list[tuple[int, int, tuple[str, str]]] = []
    for lg in LEAGUES.values():
        for t in lg.teams:
            names = {t.name} | ({t.short} if len(t.short) >= 4 else set())
            bare = t.name.rsplit(" ", 1)[0]  # 'North Carolina Central Eagles' -> 'North Carolina Central'
            if " " in t.name and len(bare) >= 4:
                names.add(bare)
            pat = re.compile(r"(?<![\w-])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![\w-])")
            spans.extend((m.start(), m.end(), (t.key, lg.key)) for m in pat.finditer(text))
    scored: dict[tuple[str, str], int] = {}
    for a in spans:
        # 'Southeast Missouri State' is not Missouri State: skip a hit that sits inside a longer hit for another team
        if any(b[2] != a[2] and b[0] <= a[0] and a[1] <= b[1] and b[1] - b[0] > a[1] - a[0] for b in spans):
            continue
        scored[a[2]] = scored.get(a[2], 0) + (3 if head[0] <= a[0] < head[1] else 1)
    if not scored:
        return "", ""
    ranked = sorted(scored.items(), key=lambda kv: -kv[1])
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        return "", ""
    return ranked[0][0]


EDITOR_CUT = re.compile(r"^(?:#{2,3}\s*(?:Editor|Visuals|Art for layout)\b.*|\*\*Art for layout:?\*\*.*|\*\*(?:Desk|Editor) notes\b.*)$", re.I | re.M)
CREDIT_LINE = re.compile(r"^\**\s*(?:By [^|*]{1,40}\|\s*|By\s+)?AAO News Service\b(.*?)\**\s*\\?$", re.I)
SKIP_NAME = re.compile(r"\breceipt\b|night review|\bshift \d{3,4}\b", re.I)  # the desk's shift receipts, not stories


def _place(s: str) -> str:
    """'POCATELLO, Idaho' -> 'Pocatello, Idaho' (a dateline set in capitals reads as a shout on the sheet)."""
    head, _, rest = s.partition(",")
    if head.isupper():
        head = " ".join(w if len(w) <= 3 and w.endswith(".") else w.capitalize() for w in head.split())
    return head + ("," + rest if rest else "")


def _pretty_date(date: str) -> str:
    try:
        d = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return ""
    mon = d.strftime("%B")
    mon = mon if len(mon) <= 5 else d.strftime("%b") + "."
    return f"{mon} {d.day}, {d.year}"


def desk_notes(text: str) -> list[str]:
    """AAO's notes to the desk that say one of our pages is wrong: bullets or paragraphs in its editor-only sections."""
    m = EDITOR_CUT.search(text)
    tail = text[m.start():] if m else ""
    out = []
    for chunk in re.split(r"\n\s*(?:[-*]\s+|\n)", tail):
        c = re.sub(r"\s+", " ", chunk).strip()
        if c and CORRECTION_RE.search(c) and "hardwoodbricks.com" in c:
            out.append(c[:1200])
    return out


def editor_cut(body: str) -> str:
    """Drop what AAO writes for the editor, not the reader: art notes after a closing rule, "Editor's file" and "Editor
    only" sections, and any paragraph that links a private Drive file (photo notes; the site keeps its own copy)."""
    m = EDITOR_CUT.search(body)
    if m:
        body = body[:m.start()]
        body = re.sub(r"\n\s*---\s*$", "", body.rstrip())
    paras = [p for p in re.split(r"\n\s*\n", body) if "drive.google.com" not in p and "docs.google.com" not in p]
    return "\n\n".join(paras).strip()


def parse_story(name: str, text: str) -> dict[str, Any]:
    """One wire file -> {title, dateline, date, espn_id, team_name, body, problems}.

    Two layouts are read. The pilot's: "# Headline", "**AAO News Service**", "Cheney, Washington · Dec. 17, 2026".
    The sprint's (Dec 19 2026): "# Headline", an optional italic dek, then "AAO News Service" alone or as
    "**AAO News Service | Hardwood Bricks | Big Sky**" / "**AAO News Service | Malibu, California | WCC**", often
    followed by a bold dateline ("**POCATELLO, Idaho**"). The dek stays at the top of the story."""
    m = NAME_RE.match(name)
    date, espn_id, team_name = (m.group(1), m.group(2) or "", m.group(3)) if m else ("", "", "")
    text = text.replace("\r\n", "\n").lstrip("\ufeff")
    lines = text.split("\n")
    title, credit, dateline, dek, start = "", False, "", "", 0
    i = 0
    while i < len(lines):
        s = lines[i].strip().rstrip("\\").strip()
        i += 1
        if not s:
            continue
        if not title and s.startswith("# "):
            title = s[2:].strip()
            start = i
            continue
        cm = CREDIT_LINE.match(s) if not credit else None
        if cm:
            credit = True
            parts = [x.strip(" *") for x in cm.group(1).split("|") if x.strip(" *")]
            if parts and parts[0].lower() != "hardwood bricks" and not parts[0].startswith("·") and ("," in parts[0] or len(parts) >= 2):
                dateline = _place(parts[0])
            start = i
            continue
        if title and not credit and not dek and re.fullmatch(r"\*[^*].*[^*]\*", s):
            dek = s
            start = i
            continue
        if credit and not dateline and s.startswith("**") and "|" in s and len(s) < 120:
            dateline = _place(s.strip("* ").split("|")[0].strip())
            start = i
            continue
        if credit and not dateline and "·" in s and len(s) < 120:
            dateline = s
            start = i
            break
        lead = re.match(r"\*\*([A-Z][A-Z .,'’-]{1,40}(?:, [A-Z][A-Za-z.]{1,12}\.?)?)\.?\*\*\s+(\S.*)$", s) if credit and not dateline else None
        if lead:  # AP style, Dec 20 2026: "**RUSTON, La.** App State shot 33 percent ..." -> dateline + the paragraph
            place = lead.group(1).strip()
            last = place.rsplit(",", 1)[-1].strip()
            if "," not in place or (len(last) > 5 and "." not in last[:-1]):  # 'BALTIMORE.', 'AMES, Iowa.' (Ala. and N.J. keep theirs)
                place = place.rstrip(".")
            dateline = _place(place)
            lines[i - 1] = lead.group(2)
            start = i - 1
            break
        if credit and not dateline and re.fullmatch(r"\*\*[^*]{2,60}\*\*", s):
            dateline = _place(s.strip("* "))
            start = i
            break
        break
    body = "\n".join(lines[start:]).strip()
    body = editor_cut(body)
    if dek:
        body = dek + "\n\n" + body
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
    if dateline and "·" not in dateline and date:
        dateline = f"{dateline} · {_pretty_date(date)}"
    return {"title": title, "dateline": dateline, "date": date, "espn_id": espn_id, "team_name": team_name,
            "body": body, "words": words, "problems": problems, "corrections": desk_notes(text)}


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
    note_corrections(key, name, story)
    team, league = team_of(story["espn_id"], story["team_name"], "# " + story["title"] + "\n" + story["body"])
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


_CORR: dict[str, Any] | None = None


def note_corrections(key: str, name: str, story: dict[str, Any]) -> None:
    """Add AAO's correction notes from one story to the open list (a note already listed keeps its status)."""
    global _CORR
    if _CORR is None:
        _CORR = _read(CORRECTIONS)
    for i, note in enumerate(story.get("corrections") or []):
        cid = f"{key}#{i}"
        if cid not in _CORR:
            _CORR[cid] = {"file": name, "story": story.get("title", ""), "note": note, "status": "open",
                          "seen": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            print(f"correction flagged by AAO ({name}): {note[:160]}")


def save(ledger: dict[str, Any], held: dict[str, Any]) -> None:
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(ledger, indent=1, sort_keys=True) + "\n")
    HELD.write_text(json.dumps(held, indent=1, sort_keys=True) + "\n")
    if _CORR is not None:
        CORRECTIONS.write_text(json.dumps(_CORR, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def run_local(folder: Path, notes_dir: Path = NOTES) -> list[str]:
    now = datetime.now(timezone.utc)
    ledger, held = _read(LEDGER), _read(HELD)
    done = []
    for p in sorted(folder.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".md", ".txt", ".markdown") and not SKIP_NAME.search(p.name):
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
            if not NAME_RE.match(f["name"]) or SKIP_NAME.search(f["name"]):
                continue
            if (ledger.get(f["id"]) or {}).get("hold"):
                continue  # the editor held it (or filed it by hand): the desk decides, not the next run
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
