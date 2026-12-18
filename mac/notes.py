"""Fieldhouse Notes: Matthew's own dispatches about games.

Each dispatch is a Markdown file in notes/dispatches/, committed to the repo:

    ---
    kind: arena              phone, paper, tv or arena (in person): the icon it is filed with
    game: 401812345          ESPN game id: filed with the game and both teams
    team: ohio               team key(s), comma separated: filed with the team
    player: 5105569          ESPN player id: filed with the player
    title: Short headline
    date: 2026-11-12
    league: asun             optional: which edition it belongs to (the MAC when left out)
    author: Craig            optional: byline, for contributors (Matthew's own notes leave it out and carry his)
    byline: off              optional: no byline at all (Dec 5 2026: every dispatch is bylined by default; the
                             desk's Byline box turns it off)
    draft: true              optional: stays off the site
    photo: 2026-11-12-akron-1.jpg | Caption   optional, repeatable: a photo in notes/photos/
    credit: Matthew Hagan    optional: photo credit (the byline, else the masthead editor)
    about: conference        optional: a note about the whole conference rather than one game or team
    filing: none             optional: show no conference tag on the front page (a letter from the editor, house news)
    video: dQw4w9WgXcQ | Title   optional: the YouTube video the dispatch is about
    clip: <stem>.mp4 | Caption   optional: a clip filmed for the dispatch (the desk uploads it to branch clip/<stem>;
                             mac.dispatch_clip puts it on YouTube and adds video: and clip_shape:, and the page plays it)
    box: elevators/2026-12-11   optional: draw an All-Conference Watch or Elevators box (data/boxes/<kind>/<date>.json,
                             mac/boxes.py) above the words
    format: article          optional: an original article, published on its own page (articles/<slug>.html).
                             Every other dispatch gets its own permanent page too (notes/<slug>.html, Dec 5 2026), so a
                             link shared on game night still reads right a month later.
    front: yes               optional: yes = feature it near the front of the front page; no = keep it off the front
                             (it still files to its game, teams, players and tags). Left out, the front picks the most
                             intriguing dispatches on its own (front_score).
    evergreen: yes           optional: a piece that keeps (a history, an essay, a place): it never fades off the front
                             page's Fieldhouse Notes shelf the way a game-night note does (Dec 12 2026).
    ref: /tops.html | Title  optional: the page of the site it is about (a pick, a ranking, a list): a path from the site root
    pin_until: 2026-11-22T16:00Z   optional: leads the front page ("above the fold") in place of the lead game card
                             until this time (UTC). The desk writes it from "Above the fold: 12 / 24 hours".
                             "pin: 12" or "pin: 24" by hand counts the hours from the dispatch's own date and time.
    ---
    The dispatch itself, in Markdown.

Every published dispatch also joins the news feed (ticker, news page, team
headlines), marked with its icon and highlighted in the Fieldhouse color.

Who can add one is decided by GitHub, not the site: only accounts with write
access to the repo can commit, so readers can only read. Matthew writes them on
the author desk (templates/desk.html): each saved draft is its own pull request,
Publish merges it, and the push to notes/ republishes the site. The desk uses a
fine-grained token kept in his browser only. "+ Add dispatch" buttons (author
mode) open the desk with the game, team or player filled in.

Bodies are rendered with a small, escaping Markdown subset: paragraphs, headings,
bold, italic, links, lists, quotes and line breaks. Raw HTML is never passed through.
"""

from __future__ import annotations

import html
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any
from urllib.parse import quote

from .config import LEAGUE, ROOT

NOTES_DIR = ROOT / "notes" / "dispatches"
PHOTOS_DIR = ROOT / "notes" / "photos"
REF_RE = re.compile(r"^/[A-Za-z0-9/_.~%#?=&+-]*$")
VIDEO_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
PHOTO_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(jpe?g|png|webp)$", re.I)
REPO = "Haganational/mac-26-27"
BRANCH = "main"


def parse(text: str) -> tuple[dict[str, str], str]:
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---"):
        parts = text.split("\n---", 1)
        if len(parts) == 2:
            for line in parts[0].splitlines()[1:]:
                if ":" in line:
                    k, v = line.split(":", 1)
                    v = re.split(r"\s+#", v, maxsplit=1)[0]  # allow "kind: arena   # phone, paper, tv or arena"
                    key, val = k.strip().lower(), v.strip().strip('"').strip("'")
                    if key == "photo":  # repeatable: one line per photo
                        meta["photo"] = (meta.get("photo", "") + "\n" + val).strip()
                    else:
                        meta[key] = val
            body = parts[1].split("\n", 1)[1] if "\n" in parts[1] else ""
    if not meta.get("league"):
        lg = _league_of_teams(meta)
        if lg:
            meta["league"] = lg
            meta["league_from_team"] = "1"
    return meta, body.strip()


_TEAM_LEAGUE: dict[str, str] = {}


def _league_of_teams(meta: dict[str, str]) -> str:
    """A note with no league: line is filed with its team's conference, not MAC by default."""
    if not _TEAM_LEAGUE:
        from .config import LEAGUES
        for lg in LEAGUES.values():
            for t in lg.teams:
                if lg.key == "mac" or t.key not in _TEAM_LEAGUE:
                    _TEAM_LEAGUE[t.key] = lg.key
    keys = [k.strip() for k in re.split(r"[,\s]+", meta.get("team") or "") if k.strip()]
    m = re.search(r"teams/([a-z0-9-]+)\.html", meta.get("ref") or "")
    if m and not keys:
        keys = [m.group(1)]
    found = {_TEAM_LEAGUE[k] for k in keys if k in _TEAM_LEAGUE}
    return found.pop() if len(found) == 1 else ""


def _inline(s: str) -> str:
    s = html.escape(s, quote=True)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" rel="noopener" target="_blank">\1</a>', s)
    # A path from the site root ("/awards.html") is our own page: a real link, opened in the same tab (Dec 15 2026).
    s = re.sub(r"\[([^\]]+)\]\((/(?!/)[^)\s]*)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"<em>\1</em>", s)
    return s


def render_markdown(md: str) -> str:
    out: list[str] = []
    for block in re.split(r"\n\s*\n", md.strip()):
        lines = [ln.rstrip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        m = re.match(r"^(#{1,3})\s+(.*)", lines[0])
        if m and len(lines) == 1:
            lvl = len(m.group(1)) + 2  # # -> h3, the page owns h1/h2
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
        elif all(re.match(r"^\s*[-*]\s+", ln) for ln in lines):
            out.append("<ul>" + "".join(f"<li>{_inline(re.sub(r'^\s*[-*]\s+', '', ln))}</li>" for ln in lines) + "</ul>")
        elif all(re.match(r"^\s*\d+[.)]\s+", ln) for ln in lines):
            out.append("<ol>" + "".join(f"<li>{_inline(re.sub(r'^\s*\d+[.)]\s+', '', ln))}</li>" for ln in lines) + "</ol>")
        elif all(ln.startswith(">") for ln in lines):
            out.append("<blockquote>" + "<br>".join(_inline(ln.lstrip("> ")) for ln in lines) + "</blockquote>")
        else:
            out.append("<p>" + "<br>".join(_inline(ln) for ln in lines) + "</p>")
    return "\n".join(out)


ET = ZoneInfo("America/New_York")
COLOR = "#b5482a"  # Fieldhouse Notes' own color in the feed: brick

# kind -> (label, inline SVG path data on a 20x20 grid)
KINDS: dict[str, tuple[str, str]] = {
    "phone": ("Telephone", '<path d="M6.5 3h-2A1.5 1.5 0 0 0 3 4.6C3.3 11 9 16.7 15.4 17a1.5 1.5 0 0 0 1.6-1.5v-2l-3.3-1.5-1.6 1.6a9 9 0 0 1-4.7-4.7L9 7.3z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'),
    "paper": ("Newspaper", '<path d="M3 4h11v11.5a1.5 1.5 0 0 0 1.5 1.5H4.5A1.5 1.5 0 0 1 3 15.5zM14 7h3v8.5a1.5 1.5 0 0 1-1.5 1.5M5.5 7h6M5.5 10h6M5.5 13h4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>'),
    "tv": ("Television", '<path d="M2.5 6h15v9h-15zM7 18h6M7 2.5 10 6l3-3.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>'),
    "computer": ("Computer", '<path d="M4 4.5h12v8H4zM2 15.5h16l-1.5-3h-13zM8.5 14h3" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>'),
    "wire": ("Wire", '<path d="M3 5h14v9H3zM6 17h8M5.5 8h3M10 8h4.5M5.5 11h6M13 11h1.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round"/>'),
    "arena": ("Arena, in person", '<path d="M2 16h16M3 16V9.5C3 7 6.1 5 10 5s7 2 7 4.5V16M6 16v-4.5M10 16v-5M14 16v-4.5M3 10h14M10 5V2.5l3 1-3 1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>'),
}
ALIASES = {"telephone": "phone", "call": "phone", "phone": "phone", "newspaper": "paper", "paper": "paper", "print": "paper",
           "television": "tv", "tv": "tv", "broadcast": "tv", "arena": "arena", "in person": "arena", "in-person": "arena",
           "inperson": "arena", "live": "arena", "fieldhouse": "arena",
           "computer": "computer", "laptop": "computer", "desk": "computer", "online": "computer", "wire": "wire"}


def unfiled(meta: dict[str, str]) -> bool:
    """filing: none (Dec 2 2026): house news such as a letter from the editor carries no conference tag on the front page."""
    return (meta.get("filing") or "").strip().lower() in ("none", "no", "off", "house")


def kind_of(v: str | None) -> str:
    return ALIASES.get((v or "").strip().lower(), "arena")


def _published(meta: dict[str, str], stem: str) -> str:
    """ISO time: the date in the file, plus the HHMM the editor put at the end of the file name (Eastern)."""
    day = meta.get("date") or stem[:10]
    m = re.search(r"-(\d{2})(\d{2})$", stem)
    hh, mm = (int(m.group(1)), int(m.group(2))) if m and int(m.group(1)) < 24 and int(m.group(2)) < 60 else (12, 0)
    try:
        dt = datetime.fromisoformat(day[:10]).replace(hour=hh, minute=mm, tzinfo=ET)
    except ValueError:
        dt = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def pin_until(meta: dict[str, str], stem: str) -> str | None:
    """Above the fold (Nov 21 2026): the UTC time a pinned dispatch stops leading the front page, or None.
    pin_until is an absolute time (what the desk writes); pin is hours from the dispatch's published time."""
    raw = (meta.get("pin_until") or "").strip()
    if raw:
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=ET)
        return dt.astimezone(timezone.utc).isoformat(timespec="seconds")
    hours = (meta.get("pin") or "").strip().lower().removesuffix("h").strip()
    if hours.replace(".", "", 1).isdigit() and 0 < float(hours) <= 72:
        start = datetime.fromisoformat(_published(meta, stem))
        return (start + timedelta(hours=float(hours))).isoformat(timespec="seconds")
    return None


def photos_of(meta: dict[str, str], credit: str) -> list[dict[str, str]]:
    """photo lines -> [{file, src, caption, credit}]; a name that isn't a plain image file is skipped."""
    out = []
    for line in (meta.get("photo") or "").splitlines():
        name, _, cap = line.partition("|")
        name = name.strip()
        if PHOTO_RE.match(name):
            out.append({"file": name, "src": f"photos/{name}", "caption": cap.strip(), "credit": credit})
    return out


def video_of(v: str | None) -> dict[str, str] | None:
    """'<YouTube id> | Title' -> {id, title, url}; anything that isn't an 11-character video id is ignored."""
    vid, _, title = (v or "").partition("|")
    vid = vid.strip()
    if not VIDEO_RE.match(vid):
        return None
    return {"id": vid, "title": title.strip() or "the video", "url": f"https://www.youtube.com/watch?v={vid}"}


def ref_of(v: str | None) -> dict[str, str] | None:
    """'/path/on/the/site | Title' -> {url, title}; only paths on this site (from its root) are kept."""
    url, _, title = (v or "").partition("|")
    url = url.strip().replace("%23", "#")
    if not REF_RE.match(url) or url.startswith("//"):
        return None
    return {"url": url, "title": title.strip() or url}


def byline_of(meta: dict[str, str]) -> str:
    """Matthew, Dec 5 2026: "The dispatches should have a byline. It can be clicked off but the default should be
    bylined." A contributor's author: line, else the editor's own name; byline: off leaves it blank."""
    if (meta.get("byline") or "").strip().lower() in ("off", "no", "none", "false", "0"):
        return ""
    return meta.get("author") or house_editor()


def house_editor() -> str:
    """The site's editor (data/masthead.json), not an edition's conference editor: his notes carry his name."""
    from .config import SHARED_DIR
    import json
    try:
        return json.loads((SHARED_DIR / "masthead.json").read_text()).get("editor") or ""
    except (OSError, ValueError):
        return ""


def default_credit() -> str:
    from .config import DATA_DIR, SHARED_DIR
    import json
    for p in (DATA_DIR / "masthead.json", SHARED_DIR / "masthead.json"):
        if p.exists():
            try:
                return json.loads(p.read_text()).get("editor") or ""
            except ValueError:
                pass
    return ""


def _list(v: str | None) -> list[str]:
    return [x.strip() for x in (v or "").split(",") if x.strip()]


def load(notes_dir: Path | None = None, include_drafts: bool = False,
         game_teams: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
    """Every published dispatch, newest first, with where it is filed.

    game_teams maps a game id to its MAC team keys, so a game note is filed with both teams.
    """
    notes_dir = notes_dir or NOTES_DIR
    game_teams = game_teams or {}
    credit = default_credit()
    if not notes_dir.exists():
        return []
    out = []
    for path in sorted(notes_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        meta, body = parse(path.read_text(encoding="utf-8"))
        if not (body or meta.get("photo")) or (meta.get("draft", "").lower() in ("true", "yes", "1") and not include_drafts):
            continue
        if (meta.get("league") or "mac").lower() != LEAGUE.key:
            continue
        gid = meta.get("game") or None
        teams = _list(meta.get("team"))
        for t in game_teams.get(str(gid), []) if gid else []:
            if t not in teams:
                teams.append(t)
        kind = kind_of(meta.get("kind") or meta.get("icon"))
        photos = photos_of(meta, meta.get("credit") or meta.get("author") or credit)
        text = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", body)).strip()
        if not text:  # a photo-only dispatch reads as its captions
            text = " ".join(ph["caption"] for ph in photos if ph["caption"]) or "Photos"
        out.append({
            "file": path.name,
            "slug": path.stem,
            "game_id": gid,
            "teams": teams,
            "team_tags": _list(meta.get("team")),  # filed directly to the team, not via a game
            "player": meta.get("player") or None,
            "kind": kind, "kind_label": KINDS[kind][0],
            "title": meta.get("title") or "",
            "search_title": meta.get("search_title") or "",  # optional: what search engines see as the page title
            "author": byline_of(meta),
            "date": meta.get("date") or path.stem[:10],
            "published": _published(meta, path.stem),
            "html": render_markdown(body),
            "photos": photos,
            "text": text,
            "words": len(body.split()),
            "edit_url": f"https://github.com/{REPO}/edit/{BRANCH}/notes/dispatches/{quote(path.name)}",
            "about": (meta.get("about") or "").lower(),
            "video": video_of(meta.get("video")),
            # A clip filmed for the dispatch (mac.dispatch_clip puts it on YouTube): played on the page, not just linked.
            "clip": bool(meta.get("clip")), "clip_shape": "vertical" if (meta.get("clip_shape") or "").lower() == "vertical" else "wide",
            "ref": ref_of(meta.get("ref")),
            "tags": _tags(meta, body),
            "article": (meta.get("format") or "").lower() == "article",
            # A wire service story (wire: aao, Dec 18 2026): its own look (red sheet, Courier Prime) and its dateline.
            "wire": (meta.get("wire") or "").strip().lower() or None,
            "dateline": meta.get("dateline") or "",
            "href": href_of(meta, path.stem),
            "front": front_flag(meta),
            "box": _box(meta.get("box")),
        })
    out.sort(key=lambda d: (d["published"], d["file"]), reverse=True)
    return out


def _box(ref: str | None) -> dict[str, Any] | None:
    """`box: elevators/2026-12-11` or `box: watch/2026-12-14`: Matthew's data boxes (mac/boxes.py), drawn above the words."""
    if not ref:
        return None
    from . import boxes
    return boxes.load(ref)


def href_of(meta: dict[str, str], stem: str) -> str:
    """A dispatch's permanent page, from its edition's root: articles/<slug>.html or notes/<slug>.html."""
    return f"articles/{stem}.html" if (meta.get("format") or "").lower() == "article" else f"notes/{stem}.html"


def front_flag(meta: dict[str, str]) -> bool | None:
    """front: yes / no from the file; None leaves it to front_score."""
    v = (meta.get("front") or "").strip().lower()
    if v in ("yes", "true", "1", "feature", "featured", "lead"):
        return True
    if v in ("no", "false", "0", "tuck", "off", "none"):
        return False
    return None


def evergreen(meta: dict[str, str]) -> bool:
    """evergreen: yes from the file: a piece that keeps."""
    return (meta.get("evergreen") or "").strip().lower() in ("yes", "true", "1")


FRONT_DAYS = 7  # a dispatch fades off the front over a week unless it is marked front: yes


def front_score(meta: dict[str, str], body: str, n_photos: int, published: str, now: datetime) -> float | None:
    """How strongly a dispatch belongs near the front (Matthew, Dec 5 2026: "keep the best and most intriguing near
    the front, tuck the game notes and dispatches to the teams and players and games tagged").

    None = tuck it: it stays on its game, team, player and tag pages and in Fieldhouse Notes, just not the front.
    Routine game-night notes (short, no photo, filed to one game) are tucked; articles, photos, in-person reports,
    longer pieces and anything with a video or a pin score higher. Fresher scores higher; it fades over a week."""
    flag = front_flag(meta)
    if flag is False:
        return None
    try:
        age_h = max(0.0, (now - datetime.fromisoformat(published)).total_seconds() / 3600)
    except (ValueError, TypeError):
        age_h = 1e9
    fresh = max(0.0, 1 - age_h / (FRONT_DAYS * 24))
    if evergreen(meta):
        fresh = max(fresh, 0.5)  # evergreen pieces hold half their freshness for good
    words = len(body.split())
    article = (meta.get("format") or "").lower() == "article"
    quality = (3.0 if article else 0) + (2.0 if n_photos else 0) + min(words, 400) / 100 \
        + (1.0 if kind_of(meta.get("kind") or meta.get("icon")) == "arena" else 0) \
        + (1.0 if meta.get("video") else 0) + (1.0 if meta.get("pin_until") or meta.get("pin") else 0) \
        + (0.5 if (meta.get("about") or "").lower() == "conference" or unfiled(meta) else 0)
    if flag:
        return 100 + fresh
    routine = meta.get("game") and not article and not n_photos and words < 60
    if routine or quality < 1.5 or fresh <= 0:
        return None
    return quality * (0.4 + 0.6 * fresh) + 2 * fresh


def _tags(meta: dict[str, str], body: str) -> list[dict[str, Any]]:
    """The people, teams and conference the dispatch names (mac.storytags); tagging never stops a build."""
    try:
        from . import storytags as tags
        return tags.detect(meta, body, LEAGUE.key)
    except Exception as e:  # noqa: BLE001
        print(f"tags: {e}")
        return []


def for_team(dispatches: list[dict[str, Any]], team_key: str) -> list[dict[str, Any]]:
    """Game and team notes filed with a team. Player notes stay with the player."""
    return [d for d in dispatches if team_key in d["teams"]]


def by_player(dispatches: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Player id -> the dispatches filed with that player, plus (Dec 18 2026) every story whose tags name them, so a
    wire story or article that turns on a player runs on the player's page too."""
    out: dict[str, list[dict[str, Any]]] = {}
    for d in dispatches:
        ids = [str(d["player"])] if d["player"] else []
        for t in d.get("tags") or []:
            m = re.search(r"players/(?:[\w-]*?-)?(\d+)\.html$", t.get("href") or "") if t.get("kind") == "Player" else None
            if m and m.group(1) not in ids:
                ids.append(m.group(1))
        for pid in ids:
            out.setdefault(pid, []).append(d)
    return out


def feed_items(dispatches: list[dict[str, Any]], root: str = "") -> list[dict[str, Any]]:
    """Dispatches shaped like news headlines, for the ticker, news page and team headlines."""
    out = []
    for d in dispatches:
        title = d["title"] or (d["text"][:110] + ("…" if len(d["text"]) > 110 else ""))
        out.append({"title": title, "url": f"{root}{d.get('href') or 'notes/' + d['slug'] + '.html'}", "source": "Fieldhouse Notes",
                    "teams": d["teams"], "published": d["published"], "mine": True,
                    "kind": d["kind"], "kind_label": d["kind_label"]})
    return out


def merge_feed(view: dict[str, Any], dispatches: list[dict[str, Any]], now: datetime, root: str = "",
               team_key: str | None = None, limit: int | None = None) -> dict[str, Any]:
    """Fold dispatches into a news.view() result, newest first."""
    from .news import _age

    items = feed_items([d for d in dispatches if team_key is None or team_key in d["teams"]], root)
    for i in items:
        age_h = max(0.0, (now - datetime.fromisoformat(i["published"])).total_seconds() / 3600)
        i.update(age=_age(age_h), fresh=age_h < 24)
    heads = sorted(view.get("headlines", []) + items, key=lambda i: i["published"], reverse=True)
    return {**view, "headlines": heads[:limit] if limit else heads, "total": view.get("total", 0) + len(items), "mine": len(items)}


def copy_photos(dispatches: list[dict[str, Any]], site_dir: Path, photos_dir: Path | None = None) -> int:
    """Copy the photos the published dispatches use into site/photos/. Returns how many."""
    import shutil
    photos_dir = photos_dir or PHOTOS_DIR
    n = 0
    for d in dispatches:
        for ph in d.get("photos", []):
            src = photos_dir / ph["file"]
            if src.exists():
                (site_dir / "photos").mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, site_dir / "photos" / ph["file"])
                n += 1
    return n


def by_game(dispatches: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for d in dispatches:
        if d["game_id"]:
            out.setdefault(str(d["game_id"]), []).append(d)
    return out


NEW_URL = f"https://github.com/{REPO}/new/{BRANCH}"


def moved_away(notes_dir: Path | None = None) -> list[tuple[str, str]]:
    """Dispatches refiled from this edition to another (front matter `moved_from: mac`, written when a story
    moves conference): (old page path from this edition's root, its new full URL), so links already shared
    (Bluesky posts, texts) still land on the story."""
    from .config import LEAGUES, SITE_BASE
    notes_dir = notes_dir or NOTES_DIR
    out = []
    for path in sorted(notes_dir.glob("*.md")) if notes_dir.exists() else []:
        if path.name.lower() == "readme.md":
            continue
        meta, _ = parse(path.read_text(encoding="utf-8"))
        here = (meta.get("league") or "mac").lower()
        if LEAGUE.key not in _list(meta.get("moved_from")) or here == LEAGUE.key or here not in LEAGUES:
            continue
        href = href_of(meta, path.stem)
        out.append((href, SITE_BASE + LEAGUES[here].path + href))
    return out


def editions_for(paths: list[str], notes_dir: Path | None = None) -> set[str] | None:
    """Which editions (league keys) a set of changed dispatch files belong to, so a dispatch push can
    re-render only those (Nov 27 2026: re-rendering all 27 took ~16 minutes and queued behind game-night runs).
    None means "can't tell, render them all": a dispatch was deleted, or no dispatch file is in the list."""
    notes_dir = notes_dir or NOTES_DIR
    out: set[str] = set()
    for raw in paths:
        name = Path(raw).name
        if not raw.startswith("notes/dispatches/") or not name.endswith(".md") or name.lower() == "readme.md":
            continue  # photos ride along with their dispatch
        path = notes_dir / name
        if not path.exists():
            return None
        meta, _ = parse(path.read_text(encoding="utf-8"))
        out.add((meta.get("league") or "mac").strip().lower())
        out.update(k.lower() for k in _list(meta.get("moved_from")))  # the old edition gets its forwarding page
    return out or None  # only photos or the README changed: can't tell which edition, so all


if __name__ == "__main__":  # python -m mac.notes editions <changed paths...>: prints league keys, or ALL
    import sys
    if sys.argv[1:2] == ["editions"]:
        keys = editions_for(sys.argv[2:])
        print("ALL" if keys is None else " ".join(sorted(keys)))
    else:
        print(__doc__)
