"""The site root: hardwoodbricks.com/, a front door for every conference we cover.

Each edition builds its own pages and data.json. This page reads those data.json files
(whatever editions exist in site/), shows tonight's games and the latest finals for each
conference, and links every edition's front page. It also writes the root robots.txt,
which is the only robots.txt search engines read, listing every edition's sitemap.

    python -m mac.collect hub     # rebuild just this page, after the editions
"""
from __future__ import annotations

import functools
import html
import os
import json
import re
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape

from . import frontscore, weekly
from .config import LEAGUES, SEARCH, SEASON_LABEL, SHARED_DIR, SITE_BASE, SITE_NOINDEX, SITE_ROOT, TEMPLATES_DIR


ET = ZoneInfo("America/New_York")


def front_page(lg: Any) -> str:
    """An edition's front page, from the site root."""
    return lg.path + "index.html" if lg.path else "mac/index.html"


def game_owner(*espn_ids: str) -> Any:
    """The one edition whose page is canonical for a game: the first in LEAGUES order with a team in it.
    A Horizon team at a MAC team gets a page in both editions; Google should index one."""
    ids = {str(i) for i in espn_ids if i}
    for lg in LEAGUES.values():
        if any(t.espn_id in ids for t in lg.teams):
            return lg
    return None


def game_links(site_root: Path) -> dict[str, str]:
    """Game id -> where a game's name links from a site-root page (Tops and Bottoms, the Den, Crunch Time):
    its game page (recap, or preview before tip) in the owning edition, else that edition's TV listing row.
    LEAGUES order decides the owner, same as game_owner: a game two editions both cover links the first copy."""
    out: dict[str, str] = {}
    for lg in LEAGUES.values():
        d = site_root / lg.path / "games"
        if d.is_dir():
            for f in d.glob("*.html"):
                if f.stem.isdigit():  # skips the <id>-notes.html prep sheets
                    out.setdefault(f.stem, f"{lg.path}games/{f.name}")
    for lg in LEAGUES.values():
        try:
            games = json.loads((lg.data_dir / "schedule.json").read_text()).get("games") or []
        except (OSError, ValueError, AttributeError):
            continue
        for g in games:
            if g.get("game_id"):
                out.setdefault(str(g["game_id"]), f"{lg.path}tv.html#g{g['game_id']}")
    return out


def _school(side: dict[str, Any]) -> str:
    from .today import school
    for lg in LEAGUES.values():
        for t in lg.teams:
            if t.espn_id == str(side.get("espn_id") or ""):
                return t.short
    return school(side.get("name") or "") or side.get("abbr") or ""


def _game(g: dict[str, Any], site_root: Path, prefix: str) -> dict[str, Any]:
    owner = game_owner(g["home"].get("espn_id"), g["away"].get("espn_id"))
    if owner is not None and owner.path != prefix and (site_root / owner.path / "games" / f"{g['game_id']}.html").exists():
        prefix = owner.path  # link the copy Google indexes
    box = (site_root / prefix / "games" / f"{g['game_id']}.html").exists()
    et = g.get("et") or {}
    return {
        "away": g["away"].get("abbr") or g["away"].get("name"), "home": g["home"].get("abbr") or g["home"].get("name"),
        "away_score": g["away"].get("score"), "home_score": g["home"].get("score"),
        "away_win": bool(g["away"].get("winner")), "home_win": bool(g["home"].get("winner")),
        "when": " ".join(x for x in (et.get("weekday"), et.get("time")) if x),
        "tv": ", ".join(b["name"] for b in (g.get("broadcasts") or [])[:1]),
        "live": bool(g.get("live")),
        "game_id": g.get("game_id"), "date": g.get("date") or "",
        "away_name": _school(g["away"]), "home_name": _school(g["home"]),
        "day": et.get("day_label") or "",
        "href": prefix + f"games/{g['game_id']}.html" if box else prefix + f"tv.html#g{g['game_id']}",
        "completed": bool(g.get("completed")), "detail": (g.get("detail") or "").replace(" - ", " "),
        "day_key": _day_key(g), "keys": [k for k in (g["home"].get("key"), g["away"].get("key")) if k],
    }


def _day_key(g: dict[str, Any]) -> str:
    """The game's date in Eastern time, YYYY-MM-DD."""
    k = (g.get("et") or {}).get("day_key")
    if k:
        return k
    try:
        return datetime.fromisoformat((g.get("date") or "").replace("Z", "+00:00")).astimezone(ET).date().isoformat()
    except ValueError:
        return ""


def edition(lg: Any, site_root: Path) -> dict[str, Any] | None:
    folder = site_root / lg.path if lg.path else site_root
    f = folder / "data.json"
    if not f.exists():
        return None
    try:
        d = json.loads(f.read_text())
    except ValueError:
        return None
    prefix = lg.path
    upcoming = [g for g in (d.get("tonight") or d.get("upcoming", [])) if not g.get("completed")]
    if not upcoming:
        upcoming = [g for g in d.get("upcoming", []) if not g.get("completed")][:4]
    finals = [g for g in d.get("recent", []) if g.get("completed")][:4]
    # Every game of the last day or so, finished or not, for the game-night scoreboard (game_night below).
    seen: set[str] = set()
    night = [g for g in (d.get("tonight") or []) + (d.get("recent") or [])[:30]
             if g.get("game_id") and not (g["game_id"] in seen or seen.add(g["game_id"]))]
    return {
        "key": lg.key, "short": lg.short, "name": lg.name, "region": lg.region,
        "href": front_page(lg), "prefix": prefix, "weekly": bool(weekly.issues(lg.key)), "paper": weekly.paper(lg.key),
        "paper_day": next((DAY_NAMES[d] for d, keys in weekly.ROTATION.items() if lg.key in keys), ""), "n_teams": len(lg.teams),
        "tonight": [_game(g, site_root, prefix) for g in upcoming[:6]],
        "upcoming_all": [_game(g, site_root, prefix) for g in upcoming[:12]],
        "finals": [_game(g, site_root, prefix) for g in finals],
        "night": [_game(g, site_root, prefix) for g in night],
        "teams": [{"key": t.key, "short": t.short, "href": prefix + f"teams/{t.key}.html"} for t in lg.teams],
        "updated": d.get("generated_et") or "",
    }


def cream(key: str, accent: str, n: int) -> str:
    """A cream of its own for each magazine on the front-page rack (Matthew, Dec 4 2026: "unique creams for each mag"):
    the base walks from butter to buff across the rack, then takes a touch of the paper's accent."""
    import colorsys
    h = (32 + (n * 37) % 17) / 360  # 32 to 48 degrees: buff through butter, never green
    r, g, b = colorsys.hls_to_rgb(h, 0.875 + ((n * 5) % 4) * 0.012, 0.5 + ((n * 7) % 5) * 0.08)
    a = [int(accent[i:i + 2], 16) / 255 for i in (1, 3, 5)] if re.fullmatch(r"#[0-9a-fA-F]{6}", accent or "") else [r, g, b]
    return "#" + "".join(f"{round((c * 0.94 + x * 0.06) * 255):02x}" for c, x in zip((r, g, b), a))


DAY_NAMES = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday", "Sat": "Saturday", "Sun": "Sunday"}

# One accent per conference, used for its tag on the front page. Muted so they sit with the hickory and brick.
CONF_COLORS = {"mac": "#a8441c", "asun": "#2e7258", "horizon": "#3d5a80", "mw": "#7b5b8f", "metro": "#7a2e3a", "bigwest": "#b0772a", "mvc": "#5c6b2e", "a10": "#4a4f8a", "pac12": "#2f5d62", "wcc": "#8a5a3c", "american": "#356b8c", "sunbelt": "#9a4f6b", "ivy": "#3b4f2a", "caa": "#1f7a7a", "cusa": "#8a2f3c", "socon": "#4f5f8a", "bigsky": "#2f5f8a", "southland": "#5f6b2f", "summit": "#3a7a55", "uac": "#a0522d", "bigsouth": "#b5523a", "ovc": "#3a6f9a", "americaeast": "#7a3b34", "patriot": "#2f4470", "nec": "#2f6a8a", "meac": "#8a4a6a", "swac": "#8a3a3a"}


def _age(when: datetime, now: datetime) -> str:
    mins = max(0, int((now - when).total_seconds() // 60))
    if mins < 60:
        return f"{max(mins, 1)}m ago"
    if mins < 60 * 24:
        return f"{mins // 60}h ago"
    days = mins // (60 * 24)
    return "yesterday" if days == 1 else f"{days} days ago"


def _rel(url: str, base: str) -> str:
    return url[len(base):] if url.startswith(base) else url


_CLIP = re.compile(r'<figure class="hl-video">\s*<div class="hl-frame"><iframe src="([^"]+)"')


BLOWOUT = 30  # points


def _margin(title: str) -> int:
    """The winning margin in a recap headline like "Akron rolled past Toledo 90-70" (0 when there is no score)."""
    m = re.search(r"(\d+)-(\d+)\s*$", title.strip())
    return abs(int(m.group(1)) - int(m.group(2))) if m else 0


def front_stories(site_root: Path, now: datetime, base: str = SITE_BASE) -> list[dict[str, Any]]:
    """Our own recaps and previews, newest first, across every edition: headline, dek, card image, age.
    Read from each edition's news sitemap (the same list the social poster uses), so only canonical pages."""
    from .social import _meta, stories
    keys = {lg.short: lg.key for lg in LEAGUES.values()}
    seen, out = set(), []
    for it in stories(site_root):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        try:
            when = datetime.fromisoformat(it["published"].replace("Z", "+00:00"))
        except ValueError:
            continue
        img = _rel(_meta(it["page"], "og:image"), base)
        key = keys.get(it["league"], "mac")
        html = it["page"].read_text() if it["page"] and it["page"].exists() else ""
        clip = _CLIP.search(html)
        out.append({"href": _rel(it["url"], base), "title": it["title"], "kind": it["kind"],
                    "dek": _meta(it["page"], "og:description"),
                    "video": 'class="hl-video"' in html,
                    "image": img if img and "/game-" in img else "",
                    # A real photo (a Fieldhouse Notes picture on the game page) or the ESPN highlight, for the lead.
                    "photo": img if img and "/game-" not in img and "/static/og/" not in img and not img.startswith("static/og/") else "",
                    "clip": clip.group(1).replace("&amp;", "&") if clip else "",
                    "league": it["league"], "key": key, "color": CONF_COLORS.get(key, "#a8441c"),
                    "when": when, "age": _age(when, now)})
    out.sort(key=lambda s: s["when"], reverse=True)
    return out


def _close_first(recaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The old order, for when the scorer can't load: the closer games among the newest recaps first."""
    close = [x for x in recaps[:16] if _margin(x["title"]) < BLOWOUT]
    return close + [x for x in recaps if x not in close]


def _scorer() -> frontscore.Scorer | None:
    try:
        return frontscore.Scorer()
    except Exception as e:  # the cover must build even if a data file is bad
        print("frontscore: skipped,", repr(e))
        return None


def _when(iso: str, today: str) -> str:
    from .cards import parse_iso
    t = parse_iso(iso).astimezone(ET)
    day = "Today" if t.date().isoformat() == today else t.strftime("%a")
    return f"{day} {t.strftime('%-I:%M %p')} ET"


def _desk_item(row: dict[str, Any], today: str, site_root: Path) -> dict[str, Any] | None:
    """One Home Desk row: the team, its latest result (last three days) and its next game."""
    tl = next(((t, lg) for lg in LEAGUES.values() for t in lg.teams if t.key == row["key"]), None)
    if not tl:
        return None
    t, lg = tl
    item = {"key": t.key, "short": t.short, "league": lg.short, "color": CONF_COLORS.get(lg.key, "#a8441c"),
            "href": f"{lg.path}teams/{t.key}.html", "pin": t.key in frontscore.TOP3, "last": "", "last_href": "", "next": "", "next_gid": "", "next_date": ""}
    g = row["last"]
    if g:
        us, them = (g["home"], g["away"]) if g["home"].get("key") == t.key else (g["away"], g["home"])
        won = (us.get("score") or 0) > (them.get("score") or 0)
        where = "vs." if g["home"] is us or g.get("neutral_site") else "at"
        ot = " (OT)" if "OT" in (g.get("detail") or "") else ""
        item["last"] = f"{'W' if won else 'L'} {us.get('score')}-{them.get('score')}{ot} {where} {frontscore._name(them)}"
        owner = game_owner(g["home"].get("espn_id"), g["away"].get("espn_id")) or lg
        if (site_root / owner.path / "games" / f"{g['game_id']}.html").exists():
            item["last_href"] = f"{owner.path}games/{g['game_id']}.html"
    g = row["next"]
    if g:
        them = g["away"] if g["home"].get("key") == t.key else g["home"]
        where = "vs." if g["home"].get("key") == t.key or g.get("neutral_site") else "at"
        tv = ", ".join(b["name"] for b in (g.get("broadcasts") or [])[:1])
        item["next_gid"], item["next_date"] = str(g.get("game_id") or ""), g.get("date") or ""  # for live scores in the browser
        item["next"] = f"{where} {frontscore._name(them)} · {_when(g['date'], today)}{' · ' + tv if tv else ''}"
    return item


def home_desk(scorer: frontscore.Scorer, today: str, site_root: Path) -> list[dict[str, Any]]:
    """The cover's MAC and Horizon box: Ohio pinned first, then Akron, Kent State and Cleveland State,
    each with its latest result (last three days) and next game."""
    out = []
    for row in frontscore.home_desk(scorer, today):
        item = _desk_item(row, today, site_root)
        if item and (item["last"] or item["next"]):
            out.append(item)
    return out


# Campus spots the venue list (data/venues.json) doesn't name, for "teams near my team" on the reader's desk.
DESK_PLACES = {
    "manhattan": (40.889, -73.902), "fordham": (40.861, -73.885), "columbia": (40.808, -73.962),
    "niagara": (43.137, -79.037), "northern-illinois": (41.934, -88.769), "oakland": (42.672, -83.215),
    "siena": (42.719, -73.752), "wright-state": (39.782, -84.064), "loyola-marymount": (33.970, -118.418),
    "san-diego": (32.772, -117.188), "st-bonaventure": (42.080, -78.475), "uc-san-diego": (32.880, -117.234),
    "san-francisco": (37.776, -122.451), "seattle": (47.610, -122.318), "utah-tech": (37.104, -113.584),
    "charleston-southern": (32.979, -80.071), "lindenwood": (38.788, -90.497), "st-thomas": (44.942, -93.190),
    "umbc": (39.255, -76.711), "alcorn": (31.873, -91.143), "fairleigh-dickinson": (40.890, -74.016),
    "stonehill": (42.058, -71.080),
}


def team_places() -> dict[str, tuple[float, float]]:
    """Each school's town on the map (school_facts town + data/venues.json, then DESK_PLACES)."""
    from .towns import STATE_ABBR, _facts
    try:
        venues = json.loads((SHARED_DIR / "venues.json").read_text())
    except (OSError, ValueError):
        venues = {}
    out = {}
    for k, f in _facts().items():
        v = venues.get(f"{f.get('town')}|{STATE_ABBR.get(f.get('state', ''), f.get('state'))}")
        if v:
            out[k] = (round(v["lat"], 3), round(v["lon"], 3))
    out.update(DESK_PLACES)
    return out


def desk_data(scorer: frontscore.Scorer | None, today: str, site_root: Path, watch: list[dict[str, Any]] | None) -> int:
    """site/desk.json: every team's desk row, town and At-Large Watch rank, for "Make your home desk"
    (Matthew, Dec 6 2026). The browser only asks for it when a reader has built their own desk."""
    if not scorer:
        return 0
    keys = [t.key for lg in LEAGUES.values() for t in lg.teams]
    places, ranks = team_places(), {r["key"]: r["rank"] for r in (watch or [])}
    teams = []
    for row in frontscore.home_desk(scorer, today, keys):
        it = _desk_item(row, today, site_root)
        if not it:
            continue
        lg = next(lg for lg in LEAGUES.values() if any(t.key == it["key"] for t in lg.teams))
        t = next(t for t in lg.teams if t.key == it["key"])
        ll = places.get(t.key)
        teams.append({"k": t.key, "s": t.short, "c": lg.key, "cs": lg.short, "h": it["href"], "col": t.color,
                      **({"ll": list(ll)} if ll else {}), **({"w": ranks[t.key]} if t.key in ranks else {}),
                      **{k2: it[k1] for k1, k2 in (("last", "l"), ("last_href", "lh"), ("next", "n"), ("next_gid", "g"), ("next_date", "t")) if it[k1]}})
    confs = sorted(({"k": lg.key, "s": lg.short, "n": lg.name} for lg in LEAGUES.values()), key=lambda c: c["s"].lower())
    (site_root / "desk.json").write_text(json.dumps({"built": today, "confs": confs, "teams": teams}, separators=(",", ":")))
    return len(teams)


def edition_tops(ranked: list[dict[str, Any]], eds: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Each edition's best-ranked recap, for its tile in the conference index."""
    out: dict[str, dict[str, Any]] = {}
    for x in ranked:
        out.setdefault(x["key"], x)
    return out


def front_pin(site_root: Path, now: datetime) -> dict[str, Any] | None:
    """Above the fold (Matthew, Nov 21 2026): a story or dispatch pinned for 12 or 24 hours leads the front page
    in place of the lead game card. The newest live pin wins; it steps aside on its own once pin_until passes
    (the next build, and a script on the page for readers who keep it open)."""
    from . import notes
    eds = {lg.key: lg for lg in LEAGUES.values()}
    best = None
    if not notes.NOTES_DIR.exists():
        return None
    for path in notes.NOTES_DIR.glob("*.md"):
        if path.name.lower() == "readme.md":
            continue
        meta, body = notes.parse(path.read_text(encoding="utf-8"))
        if meta.get("draft", "").lower() in ("true", "yes", "1"):
            continue
        until = notes.pin_until(meta, path.stem)
        if not until or datetime.fromisoformat(until) <= now:
            continue
        lg = eds.get((meta.get("league") or "mac").lower())
        if lg is None:
            continue
        published = notes._published(meta, path.stem)
        if best and best["published"] >= published:
            continue
        text = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", body)).strip()
        photos = notes.photos_of(meta, meta.get("credit") or meta.get("author") or "")
        article = (meta.get("format") or "").lower() == "article"
        words = text.split()
        best = {"title": meta.get("title") or "From the fieldhouse", "author": meta.get("author") or "",
                "dek": " ".join(words[:55]) + ("…" if len(words) > 55 else ""),
                "kind": notes.kind_of(meta.get("kind") or meta.get("icon")), "article": article,
                "label": "Article" if article else "Fieldhouse Notes", "league": "" if notes.unfiled(meta) else lg.short, "color": CONF_COLORS.get(lg.key, "#a8441c"),
                "href": lg.path + notes.href_of(meta, path.stem),
                "photo": (lg.path + photos[0]["src"]) if photos else "", "caption": photos[0]["caption"] if photos else "",
                "published": published, "until": until,
                "until_ms": int(datetime.fromisoformat(until).timestamp() * 1000)}
    return best


SHELF_WORDS = 250  # an article this long keeps a place on the front page's Fieldhouse Notes shelf


def front_dispatches(site_root: Path, most: int = 3, now: datetime | None = None,
                     shelf: list[dict[str, Any]] | None = None, shelf_most: int = 4) -> list[dict[str, Any]]:
    """The best Fieldhouse Notes from every edition, for the front page (Matthew, Dec 5 2026: "keep the best and
    most intriguing near the front, tuck the game notes and dispatches to the teams and players and games tagged").
    Ranked by notes.front_score; routine game-night notes stay on their game, team, player and tag pages.
    If nothing qualifies, the newest dispatch still shows, so the section is never empty.
    Pass a list as shelf to also get the keepers under them (Matthew, Dec 12 2026: Fieldhouse Notes "will have all
    the evergreen" pieces): evergreen: yes first, then long articles, newest first, never one marked front: no."""
    from . import notes
    eds = {lg.key: lg for lg in LEAGUES.values()}
    now = now or datetime.now(timezone.utc)
    out = []
    if not notes.NOTES_DIR.exists():
        return out
    for path in notes.NOTES_DIR.glob("*.md"):
        if path.name.lower() == "readme.md":
            continue
        meta, body = notes.parse(path.read_text(encoding="utf-8"))
        if meta.get("draft", "").lower() in ("true", "yes", "1"):
            continue
        lg = eds.get((meta.get("league") or "mac").lower())
        if lg is None or not (site_root / lg.path / "notes.html").exists():
            continue
        if meta.get("league_from_team") and lg.path and (meta.get("format") or "").lower() == "article":
            # filed by its team's conference: the old front-desk address forwards there
            to = f"../{lg.path}articles/{path.stem}.html"
            (site_root / "articles").mkdir(parents=True, exist_ok=True)
            (site_root / "articles" / f"{path.stem}.html").write_text(
                f'<!doctype html><meta charset="utf-8"><title>Moved</title>'
                f'<meta http-equiv="refresh" content="0; url={to}"><a href="{to}">This story moved.</a>', encoding="utf-8")
        text = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", body)).strip()
        photos = notes.photos_of(meta, "")
        if not (text or photos):
            continue
        published = notes._published(meta, path.stem)
        keeps = notes.evergreen(meta) or ((meta.get("format") or "").lower() == "article" and bool(meta.get("title"))
                                          and len(body.split()) >= SHELF_WORDS)
        out.append({"title": meta.get("title") or "From the fieldhouse", "text": text,
                    "evergreen": notes.evergreen(meta), "keeps": keeps and notes.front_flag(meta) is not False,
                    "score": notes.front_score(meta, body, len(photos), published, now),
                    "kind": notes.kind_of(meta.get("kind") or meta.get("icon")),
                    "published": published, "date": meta.get("date") or path.stem[:10],
                    "href": lg.path + notes.href_of(meta, path.stem), "notes_url": f"{lg.path}notes.html",
                    "league": "" if notes.unfiled(meta) else lg.short,
                    "photo": (lg.path + photos[0]["src"]) if photos else ""})
    out.sort(key=lambda d: d["published"], reverse=True)
    pool, newest = out, out[:1]
    out = sorted((d for d in out if d["score"] is not None), key=lambda d: d["score"], reverse=True) or newest
    if shelf is not None:
        shown = {d["href"] for d in out[:most]}
        shelf[:] = sorted((d for d in pool if d["keeps"] and d["href"] not in shown),
                          key=lambda d: (d["evergreen"], d["published"]), reverse=True)[:shelf_most]
    for d in out + (shelf or []):
        d["kind_label"] = notes.KINDS[d["kind"]][0]
        try:
            d["date_label"] = datetime.fromisoformat(d["date"]).strftime("%b %-d")
        except ValueError:
            d["date_label"] = d["date"]
    return out[:most]


def tonight_across(eds: list[dict[str, Any]], most: int = 10) -> list[dict[str, Any]]:
    """Every edition's next games in one list, soonest first, each game once."""
    seen, out = set(), []
    for e in eds:
        for g in e["upcoming_all"]:
            if g["game_id"] in seen:
                continue
            seen.add(g["game_id"])
            out.append({**g, "league": e["short"], "color": CONF_COLORS.get(e["key"], "#a8441c")})
    out.sort(key=lambda g: (not g["live"], g["date"] or ""))
    return out[:most]


GAME_NIGHT_FROM = 10  # 10 AM ET (was noon until Dec 15 2026): Mid-Mornin' has told last night's story, so today's slate takes over
NIGHT_ENDS = 6  # before 6 AM ET the night is still yesterday's (late West Coast tips)
SLATE_SHOWN = 12  # tiles before "All N games"


def game_night(eds: list[dict[str, Any]], now: datetime) -> dict[str, Any] | None:
    """Tonight's games across every edition, for the cover's main column on game nights (Matthew, Nov 18 2026:
    "we shouldn't have yesterday's scores up during game nights on main").

    On from 10 AM ET when today has games, and any other hour while a game is live; after the last
    late game ends (or by 6 AM ET) it steps aside and the night's finals lead again. Live games first,
    then the ones still to tip, soonest first, then tonight's finals, newest first; Ohio, Akron, Kent
    State and Cleveland State, then the MAC and the Horizon, go first within each group."""
    et = now.astimezone(ET)
    day = (et - timedelta(hours=NIGHT_ENDS)).date().isoformat()
    seen, games = set(), []
    for e in eds:
        for g in e.get("night", []):
            if g["day_key"] != day or g["game_id"] in seen:
                continue
            seen.add(g["game_id"])
            games.append({**g, "league": e["short"], "color": CONF_COLORS.get(e["key"], "#a8441c"),
                          "desk": f"{e.get('prefix', '')}desk.html?game={g['game_id']}"})  # the author's + on the tile
    if not games:
        return None
    live = [g for g in games if g["live"]]
    if not live and not (GAME_NIGHT_FROM <= et.hour and et.date().isoformat() == day):
        return None

    def weight(g: dict[str, Any]) -> int:
        w = max([frontscore.HOME_TEAM.get(k, 0) for k in g["keys"]] + [0])
        lg = [lg.key for k in g["keys"] for lg in LEAGUES.values() if any(t.key == k for t in lg.teams)]
        return w + max([frontscore.HOME_CONF.get(k, 0) for k in lg] + [0])

    upcoming = sorted((g for g in games if not g["live"] and not g["completed"]), key=lambda g: (-weight(g), g["date"]))
    finals = sorted((g for g in games if g["completed"]), key=lambda g: g["date"], reverse=True)
    finals.sort(key=lambda g: -weight(g))
    order = sorted(live, key=lambda g: (-weight(g), g["date"])) + upcoming + finals
    # The night's main event leads the scores ribbon as well as the marquee (Matthew, Dec 18 2026: "above the fold").
    top = main_event(order, load_main_event(et.date().isoformat())) or pick_main_event(order, our_ranks())
    if top:
        order = [top] + [g for g in order if g is not top]
    return {"games": order[:SLATE_SHOWN], "more": order[SLATE_SHOWN:], "n": len(order), "live": len(live),
            "left": len(upcoming), "finals": len(finals), "label": datetime.fromisoformat(day).strftime("%A, %B %-d")}


def robots(base: str = SITE_BASE, noindex: bool = SITE_NOINDEX) -> str:
    if noindex:
        return "User-agent: *\nDisallow: /\n"
    maps = "".join(f"Sitemap: {base}{lg.path}{m}\n" for lg in LEAGUES.values() for m in ("sitemap.xml", "news-sitemap.xml"))
    maps += f"Sitemap: {base}wire/sitemap.xml\n"  # The wire desk (mac.wireindex): every wire service story
    maps += f"Sitemap: {base}sitemap-index.xml\nSitemap: {base}recaps.xml\n"  # mac/recapfeed.py
    maps += f"Sitemap: {base}tags/sitemap.xml\n"  # Tags (mac.storytags): every story about a person, team or conference
    maps += f"Sitemap: {base}towns/sitemap.xml\n"  # Our towns (mac.towns): one landing page per college town
    maps += f"Sitemap: {base}morning/sitemap.xml\n"  # Mid-Major Mid-Mornin' (mac.mornin): one page per morning issue
    from .site_chrome import DESK_SHORTCUTS
    return f"User-agent: *\nAllow: /\n{DESK_SHORTCUTS}{maps}"


def load_masthead() -> dict[str, Any]:
    p = SHARED_DIR / "masthead.json"
    return json.loads(p.read_text()) if p.exists() else {}


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")


def staff(mh: dict[str, Any]) -> list[dict[str, Any]]:
    people = [dict(p) for p in mh.get("staff") or []] or (
        [{"name": mh["editor"], "title": mh.get("editor_title") or "Editor"}] if mh.get("editor") else [])
    for p in people:
        p["slug"] = _slug(p["name"])
    return people


def desk_links(site_root: Path, people: list[dict[str, Any]]) -> list[str]:
    """Short links for contributors: hardwoodbricks.com/<desk_link>/ opens their edition's desk with the byline set.

    A staff entry with "desk_link": "darin" and "edition": "metro" gets site/darin/index.html.
    """
    from urllib.parse import quote
    made = []
    for p in people:
        short = (p.get("desk_link") or "").strip().strip("/")
        if not short or not short.replace("-", "").isalnum():
            continue
        ed = (p.get("edition") or "").strip().strip("/")
        url = f"/{ed + '/' if ed else ''}desk.html?by={quote(p['name'])}"
        (site_root / short).mkdir(parents=True, exist_ok=True)
        (site_root / short / "index.html").write_text(
            f'<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(p["name"])} · desk</title>'
            f'<meta http-equiv="refresh" content="0; url={html.escape(url)}"><a href="{html.escape(url)}">Open your desk</a>\n')
        made.append(short)
    return made


def desks(mh: dict[str, Any], eds: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per conference: its editor, or the editor in chief as acting editor until one is named."""
    named = mh.get("conference_editors") or {}
    out = []
    for e in eds:
        who = (named.get(e["key"]) or "").strip()
        out.append({"key": e["key"], "name": e["name"], "short": e.get("short") or e["name"], "href": e["href"], "editor": who or mh.get("editor", ""), "acting": not who})
    return out


def org_ld(mh: dict[str, Any], base: str = SITE_BASE) -> dict[str, Any]:
    """The NewsMediaOrganization, with the masthead and policy pages Google looks for."""
    m = base + "masthead.html"
    o: dict[str, Any] = {
        "@type": "NewsMediaOrganization", "@id": base + "#org", "name": "Hardwood Bricks", "url": base,
        "logo": {"@type": "ImageObject", "url": base + "static/og/icon-512.png"},
        "sameAs": ["https://www.youtube.com/@hardwoodbricks", "https://www.threads.com/@hardwoodbricks",
                   "https://www.instagram.com/hardwoodbricks/", "https://bsky.app/profile/hardwoodbricks.bsky.social",
                   "https://www.facebook.com/1388249761045376"] + ([f"https://x.com/{mh['x_handle']}"] if mh.get("x_handle") else []),
        "masthead": m, "publishingPrinciples": m + "#standards", "correctionsPolicy": m + "#corrections",
        "ethicsPolicy": m + "#ethics", "actionableFeedbackPolicy": m + "#contact",
    }
    if mh.get("editor"):
        o["founder"] = {"@type": "Person", "name": mh["editor"], "url": m + "#" + _slug(mh["editor"])}
    if mh.get("email"):
        o["email"] = mh["email"]
    if mh.get("based"):
        o["location"] = mh["based"]
    return o


def json_ld(eds: list[dict[str, Any]], base: str = SITE_BASE, mh: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"@context": "https://schema.org", "@graph": [
        {"@type": "WebSite", "@id": base + "#site", "name": "Hardwood Bricks", "url": base, "publisher": {"@id": base + "#org"}},
        org_ld(mh if mh is not None else load_masthead(), base),
        {"@type": "ItemList", "name": "Conferences", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": f"{e['name']} men's basketball", "url": base + e["href"].removesuffix("index.html")}
            for i, e in enumerate(eds)]},
    ]}


PRIVACY_UPDATED = "December 16, 2026"


def morning_config() -> dict[str, Any] | None:
    """Mid-Major Mid-Morning sign-up settings (data/morning.json), or None until Matthew switches it on.
    MORNING_PREVIEW=1 shows it in a local build so the page can be looked at before it goes live."""
    try:
        m = json.loads((SHARED_DIR / "morning.json").read_text())
    except (OSError, ValueError):
        return None
    if not m.get("buttondown") or not (m.get("live") or os.environ.get("MORNING_PREVIEW")):
        return None
    return m


def ribbon(eds: list[dict[str, Any]], night: dict[str, Any] | None) -> dict[str, Any] | None:
    """The scores ribbon across the top of the front page (Dec 4 2026): every game a link.
    On game nights it is tonight's slate (mac.hub.game_night's order). Otherwise the latest night's finals,
    home teams first, then the next games to tip."""
    if night:
        return {"night": True, "games": night["games"] + night["more"]}
    seen, finals = set(), []
    for e in eds:
        for g in e.get("night", []):
            if g["completed"] and g["game_id"] not in seen:
                seen.add(g["game_id"])
                finals.append({**g, "league": e["short"], "color": CONF_COLORS.get(e["key"], "#a8441c")})
    day = max((g["day_key"] for g in finals), default="")
    finals = sorted((g for g in finals if g["day_key"] == day), key=lambda g: g["date"], reverse=True)
    finals.sort(key=lambda g: -max([frontscore.HOME_TEAM.get(k, 0) for k in g["keys"]] + [0]))
    games = finals[:16] + [g for g in tonight_across(eds, 12) if g["game_id"] not in seen]
    return {"night": False, "games": games, "finals": len(finals)} if games else None


UPSET_CHASE = 28.0  # frontscore upset points (4 a point): a dog of seven or more that won gets the one slow bulb chase


def chase_key(ranked: list[dict[str, Any]], today_et: str) -> str:
    """The marquee's one slow chase (Matthew's notes, Dec 12 2026: "a single slow chase around the perimeter when a
    major upset goes final. Otherwise, leave the bulbs alone"). The key names the upset so a reader sees it once."""
    for x in ranked[:6]:
        fs = x.get("fs") or {}
        if (fs.get("upset") or 0) >= UPSET_CHASE and str(fs.get("day") or "") >= (datetime.fromisoformat(today_et).date() - timedelta(days=1)).isoformat():
            return frontscore.game_id(x.get("href") or "") or x.get("href") or ""
    return ""


MAIN_EVENT = SHARED_DIR / "main_event.json"  # {"day": "YYYY-MM-DD" (ET), "teams": ["High Point", "LSU"]}


def load_main_event(today_et: str) -> dict[str, Any] | None:
    """The game Matthew named the night's main event. It holds the top of the board through its own night
    and the morning after, then steps down by itself."""
    try:
        m = json.loads(MAIN_EVENT.read_text())
    except (OSError, ValueError):
        return None
    day = str(m.get("day") or "")
    ok = day and day <= today_et <= (datetime.fromisoformat(day).date() + timedelta(days=1)).isoformat()
    return m if ok and (m.get("game_id") or len(m.get("teams") or []) == 2) else None


BIG_TV = ("espn", "espn2", "abc", "cbs", "fox", "nbc", "tnt")  # the whole country can find these
CABLE_TV = ("espnu", "fs1", "fs2", "cbssn", "secn", "sec network", "accn", "acc network", "btn", "big ten", "trutv", "peacock", "usa")


def stage_score(g: dict[str, Any], ranks: dict[str, int]) -> float:
    """How big a stage a game is for our schools. A top team of ours counts most; one of ours against a
    school from outside the 27 leagues (a power program) is a showcase; two good teams of ours is a bout;
    a channel the whole country gets adds a little."""
    rk = sorted(ranks.get(k, 400) for k in g.get("keys") or [])
    if not rk:
        return -1.0
    s = max(0, 120 - rk[0]) / 10
    s += max(0, 120 - rk[1]) / 10 if len(rk) > 1 else min(8.0, s + 2)
    tv = (g.get("tv") or "").lower().strip()
    return s + (3 if tv in BIG_TV else 2 if any(tv.startswith(c) for c in CABLE_TV) else 0)


def pick_main_event(games: list[dict[str, Any]], ranks: dict[str, int] | None) -> dict[str, Any] | None:
    """The site's own pick for the night (Matthew, Dec 18 2026: "Let the site pick it and i can overrule").
    Scored on things that do not change once the night starts, so the pick holds from first tip to last final."""
    if not ranks or not games:
        return None
    best = min(games, key=lambda g: (-stage_score(g, ranks), g.get("date") or "", str(g.get("game_id") or "")))
    return best if stage_score(best, ranks) > 0 else None


def main_event(games: list[dict[str, Any]], main: dict[str, Any] | None) -> dict[str, Any] | None:
    """The ribbon game Matthew named (by game id, or by both teams), if it is on the slate."""
    if not main:
        return None
    for g in games:
        if main.get("game_id") and str(g.get("game_id")) == str(main["game_id"]):
            return g
    if len(main.get("teams") or []) != 2:
        return None
    a, b = (t.lower() for t in main["teams"])
    for g in games:
        names = (str(g.get("away_name", "")).lower(), str(g.get("home_name", "")).lower())
        if (a in names[0] and b in names[1]) or (b in names[0] and a in names[1]):
            return g
    return None


BOARD_STORY = 38  # letters a story line gets on the board before it trails off


def marquee(night: dict[str, Any] | None, rib: dict[str, Any] | None, issues: list[dict[str, Any]],
            chase: str = "", story: dict[str, Any] | None = None,
            main: dict[str, Any] | None = None, ranks: dict[str, int] | None = None) -> dict[str, Any] | None:
    """The letter board on the front-door marquee (Matthew, Dec 11 2026): tonight's count, the first three games
    of the ribbon's own order (live, then the biggest still to tip, then finals), and the morning issue."""
    games = (rib or {}).get("games") or []
    top = main_event(games, main) or (pick_main_event(games, ranks) if night else None)
    if top:  # the night's main event tops the board from the moment he names it (Matthew, Dec 18 2026)
        games = [top] + [g for g in games if g is not top]
    elif not night and games and games[0].get("completed"):
        # The morning board (Matthew, Dec 15 2026): two of last night's finals, then today's biggest tip,
        # so the sign never looks all the way backward.
        ahead = [g for g in games if not g.get("completed") and not g.get("live")][:1]
        if ahead:
            games = [g for g in games if g.get("completed")][:2] + ahead
    rows = []
    for g in games[:3]:
        if g.get("live") or g.get("completed"):
            a, h = g.get("away_score") or 0, g.get("home_score") or 0
            first, second = ((g["away_name"], a), (g["home_name"], h)) if a >= h else ((g["home_name"], h), (g["away_name"], a))
            rows.append({"lead": "Live" if g.get("live") else "Final", "live": bool(g.get("live")), "href": g["href"],
                         "final": bool(g.get("completed")), "text": f"{first[0]} {first[1]}, {second[0]} {second[1]}", "more": g.get("league", "")})
        else:
            when = (g.get("when") or "").split(" ", 1)
            rows.append({"lead": (when[1] if len(when) > 1 else when[0]).replace(" ET", ""), "live": False, "href": g["href"],
                         "text": f"{g['away_name']} at {g['home_name']}", "more": g.get("tv") or g.get("league", "")})
    for r, g in zip(rows, games):  # what the reader's browser needs to flip a live score into place (hub.html)
        r.update(gid=g.get("game_id", ""), t=g.get("date", ""), away=g.get("away_name", ""), home=g.get("home_name", ""))
    if top and rows:
        rows[0]["main"] = True
        rows[0]["more"] = "Main event"
    for r in rows:  # a letter board has only so many letters: long lines drop the TV and tighten up
        n = len(f"{r['lead']} {r['text']}")
        r["fit"] = "xxl" if n > 46 else "xl" if n > 40 else "long" if n > 31 else ""
        if n + len(r["more"]) > 38 and not r.get("main"):
            r["more"] = ""
    show = {"href": issues[0]["href"], "text": f"Mid-Mornin\u2019 No. {issues[0]['no']}"} if issues else None
    if story and story.get("href") and story.get("title"):  # the fifth line: one story, never more (Matthew, Dec 15 2026)
        words, text = story["title"].split(), ""
        for w in words:
            if len(text) + len(w) + 1 > BOARD_STORY:
                text = text.rstrip(" ,:;-\u2014") + "\u2026"
                break
            text = f"{text} {w}".strip()
        lead = "Upset" if "upset" in (story.get("label") or "").lower() else "Note" if "note" in (story.get("label") or "").lower() else "Read"
        n = len(f"{lead} {text}")
        story = {"href": story["href"], "lead": lead, "text": text, "fit": "xxl" if n > 46 else "xl" if n > 40 else "long" if n > 31 else ""}
    else:
        story = None
    if not rows and not show and not story:
        return None
    if night:
        n = night["n"]
        head, more = f"Tonight \u00b7 {n} game{'' if n == 1 else 's'}", (f"{night['live']} live" if night.get("live") else
                                                                     f"{night['left']} still to tip" if night.get("left") else "")
    else:
        head, more = ("Last night\u2019s finals" if rows and rows[0]["lead"] == "Final" else "Next up" if rows else "On the stand"), ""
    return {"head": head, "head_more": more, "rows": rows, "story": story, "show": show, "chase": chase}


FRESH_NOTE_HOURS = 36  # a Fieldhouse Note with a photo leads over a photo-less recap this long


def front_rotation(pin: dict[str, Any] | None, lead: dict[str, Any] | None, home: list[dict[str, Any]],
                   dispatches: list[dict[str, Any]], now: datetime, brick: dict[str, Any] | None = None,
                   mornin: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """What can lead the front page, best first (Matthew, Dec 4 2026: "the biggest upset, a local, or current
    article or fieldhouse note"). The first is the big picture; the rest sit in the strip under it.
    Order: his pin; the night's top recap when it has a photo or a highlight; a fresh Fieldhouse Note with a
    photo; the top recap; the home desk's latest result; the newest Fieldhouse Note."""
    out: list[dict[str, Any]] = []

    def add(label: str, title: str, href: str, **kw: Any) -> None:
        if href and not any(x["href"] == href for x in out):
            out.append({"label": label, "title": title, "href": href, "dek": "", "photo": "", "clip": "", "go": "Read it", **kw})

    def recap() -> None:
        if lead:
            why = (lead.get("fs") or {}).get("why") or ("Recap" if lead["kind"] == "recap" else "Preview")
            add(why, lead["title"], lead["href"], league=lead["league"], age=lead["age"], photo=lead["photo"], clip=lead["clip"],
                dek=lead["dek"] if lead["photo"] or lead["clip"] else "", go="Recap and box score" if lead["kind"] == "recap" else "Read the preview")

    def note(d: dict[str, Any]) -> None:
        add("Fieldhouse Notes", d["title"], d["href"], league=d.get("league", ""), photo=d["photo"], age=d.get("date_label", ""), go="Read the note")

    if pin:  # his pin leads even over the morning issue (Matthew, Dec 19 2026: "this gets the front page treatment")
        add(pin["label"], pin["title"], pin["href"], league=pin["league"], photo=pin["photo"], dek=pin["dek"] if pin["photo"] else "",
            author=pin["author"], until_ms=pin["until_ms"], go="Read the article" if pin["article"] else "Read the dispatch")
    if mornin:  # the morning issue owns the front page from press until 7:30 PM ET (Matthew, Dec 11 2026)
        add("This morning's paper", mornin["title"], mornin["href"], dek=mornin["dek"], plate=mornin["plate"],
            age=f"No. {mornin['no']}", go="Read today's issue")
    if brick:  # a new Big Brick leads the front page while it is fresh (Matthew, Dec 6 2026: old article off the cover)
        add("The Big Brick", brick["title"], brick["href"], photo=brick.get("photo", ""), dek=brick.get("dek", ""), go="Read the issue")
    if lead and (lead["photo"] or lead["clip"]):
        recap()
    for d in dispatches[:1]:
        try:
            fresh = now - datetime.fromisoformat(d["published"]) < timedelta(hours=FRESH_NOTE_HOURS)
        except (ValueError, TypeError):
            fresh = False
        if d["photo"] and fresh:
            note(d)
    recap()
    for h in home:
        if h["last"] and h["last_href"]:
            add("Home desk", f"{h['short']}: {h['last']}", h["last_href"], league=h["league"], go="Recap and box score")
            break
    # Matthew, Dec 4 2026: the strip under the lead always links the second and third newest articles or posts.
    for d in dispatches[:3]:
        note(d)
    posts = {d["href"] for d in dispatches[:3]}
    out[1:] = sorted(out[1:], key=lambda x: x["href"] not in posts)  # stable: his posts sit right after the lead
    return out[:5]


def find_index(site_root: Path, eds: list[dict[str, Any]]) -> tuple[int, int]:
    """site/find.json: the front page's "Find anything" (Matthew, Dec 4 2026: "player, coach, team, nickname,
    conference, city"). Joins what each edition's own search already lists (teams, coaches, players) and adds
    the conferences, nicknames and college towns. The page fetches it on the first tap in the box.
    Returns (everything listed, players listed): the player count goes under the box (Matthew, Dec 7 2026)."""
    from . import towns
    from .site_chrome import search_entry
    items: list[dict[str, str]] = []
    for e in eds:
        items.append(search_entry("Conference", e["name"], e["href"], f"{e['n_teams']} teams · {e['region']}", extra=e["short"]))
    for lg in LEAGUES.values():
        if not any(e["key"] == lg.key for e in eds):
            continue
        for t in lg.teams:
            tl = towns.team_link(t.key) or {}
            items.append(search_entry("Team", t.name, f"{lg.path}teams/{t.key}.html", " · ".join(x for x in (lg.short, tl.get("label", "")) if x),
                                      extra=f"{t.abbr} {t.short} {towns.aka(t.key)} {lg.name}"))
        try:
            own = json.loads((site_root / lg.path / "search.json").read_text()).get("items") or []
        except (OSError, ValueError):
            own = []
        for it in own:
            if it.get("k") in ("Coach", "Player") and it.get("t") and it.get("u"):
                x = {"k": it["k"], "t": it["t"], "u": lg.path + it["u"]}
                if it.get("s"):
                    x["s"] = it["s"]
                if it.get("h"):
                    x["h"] = it["h"]
                items.append(x)
    try:
        for tw in towns.collect(site_root):
            items.append(search_entry("Town", tw["label"], f"{towns.FOLDER}/{tw['slug']}.html",
                                      ", ".join(s["short"] for s in tw["schools"]), extra=tw.get("abbr", "")))
    except Exception as e:  # noqa: BLE001 - the towns file must not take the search down
        print(f"find: towns skipped ({e})")
    (site_root / "find.json").write_text(json.dumps({"items": items}, separators=(",", ":")))
    return len(items), len({(x["t"], x["u"]) for x in items if x.get("k") == "Player"})


def players_line(n: int) -> str:
    """ "4,200+ players": rounded down to the hundred so it stays true as rosters move. Empty under 100."""
    return f"{n // 100 * 100:,}+ players" if n >= 100 else ""


@functools.lru_cache(maxsize=1)
def our_ranks() -> dict[str, int]:
    """Team key to its place in all of D-I by our rating (for the marquee's main event pick)."""
    from . import rankroom
    try:
        rr = rankroom.page_context()
    except Exception:  # noqa: BLE001
        return {}
    return {r["key"]: r["ours"] for r in (rr or {}).get("rows", []) if r.get("ours")}


def top_hundred() -> int | None:
    """How many of our schools sit in the top 100 of all of D-I by our rating (the number band's third number)."""
    from . import rankroom
    try:
        rr = rankroom.page_context()
    except Exception:  # noqa: BLE001
        return None
    return sum(1 for r in rr["rows"] if r["ours"] <= 100) if rr else None


def nobreak(text: str) -> Markup:
    """Keep a score ("73-71") on one line: big headlines were breaking it at the hyphen."""
    return Markup(re.sub(r"(\d+-\d+)", r'<span class="nw">\1</span>', str(escape(text))))


def splitscore(title: str) -> tuple[str, str]:
    """("Akron rolled past Toledo", "90-70") from a recap headline, so the finals list can set the score big."""
    m = re.match(r"^(.*?)[\s,]+(\d+-\d+(?:\s*\(\d?OT\))?)\s*$", title.strip())
    return (m.group(1), m.group(2)) if m else (title, "")


def build(site_root: Path | None = None, base: str = SITE_BASE) -> Path:
    site_root = site_root or SITE_ROOT
    eds = [e for lg in LEAGUES.values() if (e := edition(lg, site_root))]
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    env.globals["search"] = SEARCH
    from .site_chrome import HOUSE_SLIPS, SPONSOR
    env.globals.update(sponsor=SPONSOR, house_slips=HOUSE_SLIPS)  # foot-of-page house ads (templates/_house.html)
    names = ", ".join(e["short"] for e in eds[:-1]) + (f" and {eds[-1]['short']}" if len(eds) > 1 else (eds[0]["short"] if eds else ""))
    # Counts for page titles and the dateline: a list of every conference's name stops reading well past a handful.
    env.filters["nobreak"] = nobreak
    env.filters["splitscore"] = splitscore
    import hashlib
    env.globals["specs_v"] = hashlib.sha1((TEMPLATES_DIR / "static" / "specs.js").read_bytes()).hexdigest()[:8]
    env.globals["desk_v"] = hashlib.sha1((TEMPLATES_DIR / "static" / "desk.js").read_bytes()).hexdigest()[:8]
    env.globals["crew_v"] = hashlib.sha1((TEMPLATES_DIR / "static" / "crew.js").read_bytes()).hexdigest()[:8]
    env.globals["game_link"] = game_links(site_root)  # every game name on a hub page links its game page
    env.globals.update(n_conf=len(eds), n_schools=sum(len(LEAGUES[e["key"]].teams) for e in eds if e["key"] in LEAGUES))
    now = datetime.now(timezone.utc)
    sts = front_stories(site_root, now, base)
    recaps = [x for x in sts if x["kind"] == "recap"]
    # The Bricks Score orders the night's finals (mac.frontscore): upset, stakes, drama and the home weights
    # (Ohio first, then Akron, Kent State and Cleveland State, the MAC, the Horizon). Recaps it can't score,
    # and a 30-point rout among the newest when nothing else is there, fall back to newest first.
    scorer = _scorer()
    ranked = frontscore.rank(recaps, scorer) if scorer else _close_first(recaps)
    # The lead may skip to a story with a picture, but never back to an older night than the top story's.
    top_day = (ranked[0].get("fs") or {}).get("day") if ranked else None
    lead = next((x for x in ranked[:3] if (x["image"] or x["photo"]) and (x.get("fs") or {}).get("day") == top_day),
                ranked[0] if ranked else (sts[0] if sts else None))
    today_et = now.astimezone(ET).date().isoformat()
    home = home_desk(scorer, today_et, site_root) if scorer else []
    tops = edition_tops(ranked, eds)
    mh = load_masthead()
    editor = (staff(mh) or [{}])[0]
    for i, e in enumerate(eds):
        e["color"] = CONF_COLORS.get(e["key"], "#a8441c")
        e["cream"] = cream(e["key"], (e.get("paper") or {}).get("accent", ""), i)
        try:  # this week's town on the magazine's cover (mac.covers); a missing photo just leaves the plain plate
            from . import covers
            e["cover"] = covers.pick(LEAGUES[e["key"]], weekly.latest(e["key"])) if e["key"] in LEAGUES else None
        except Exception as exc:  # noqa: BLE001
            print(f"covers: {e['key']} skipped ({exc})")
            e["cover"] = None
    den_data(site_root, now)  # site/den/*.json first, so the page and the front-page line read tonight's games
    den = den_page(env, site_root, eds, names, base, now)
    tb = tops_page(env, site_root, eds, names, base, now)
    night = game_night(eds, now)  # game night: tonight's games fill the scores ribbon in place of last night's finals
    pin = front_pin(site_root, now)
    shelf: list[dict[str, Any]] = []
    dispatches = front_dispatches(site_root, now=now, shelf=shelf)
    from . import notes as notes_mod
    known_dispatches = sorted(p.stem for p in notes_mod.NOTES_DIR.glob("*.md")) if notes_mod.NOTES_DIR.exists() else []
    # The big picture and the strip under it: his pin, the top recap, a fresh Fieldhouse Note, the home desk.
    try:
        n_find, n_players = find_index(site_root, eds)
    except Exception as e:  # noqa: BLE001 - search must never take the front page down
        print(f"find: skipped ({e})")
        n_find, n_players = 0, 0
    try:  # crew.json: the slate the Ask the Crew box talks about (mac.crewslate)
        from . import crewslate
        print(f"crew slate: {crewslate.write(site_root)} games")
    except Exception as e:  # noqa: BLE001 - the chat box must never take the front page down
        print(f"crew slate: skipped ({e})")
    morning = morning_config()
    # Mid-Major Mid-Mornin' (Matthew, Dec 11 2026): each morning's issue is posted as a page, catalogued, and leads
    # the front page from press (7:52 AM ET) until 7:30 PM ET.
    from . import mornin
    mm_lead, mm_list = None, []
    try:
        mornin.press(now)
        mm_list = mornin.publish(env, site_root, eds, base, SITE_NOINDEX, morning)
        (site_root / "morning" / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{base}{i['href']}</loc><lastmod>{i['day']}</lastmod></url>\n" for i in mm_list)
            + f"<url><loc>{base}morning/issues.html</loc></url>\n</urlset>\n")
        mm_lead = mornin.front_lead(now)
    except Exception as exc:  # noqa: BLE001 - the front page must still publish
        print(f"mid-mornin: skipped ({exc!r})")
    from . import bigbrick
    bb = None
    try:  # The Big Brick, the national weekly (Matthew, Dec 6 2026): its page, and its cover first on the newsstand
        bbc = bigbrick.page_context(site_root)
        if bbc:
            built = datetime.now(timezone.utc).isoformat(timespec="minutes")
            # Every issue keeps a page of its own (bigbrick-N.html) and its own link preview, so a story sent this
            # week opens the same issue next month; bigbrick.html is always the newest (Dec 7 2026).
            for iss in bigbrick.published():
                ctx = bigbrick.page_context(site_root, iss)
                card = f"static/og/bigbrick-{ctx['no']}.png"
                try:
                    bigbrick.issue_card(site_root / card, ctx)
                except Exception as exc:  # noqa: BLE001 - a preview image must never stop the page
                    print(f"big brick card: skipped ({exc!r})")
                    card = "static/og/site.png"
                page = env.get_template("bigbrick.html").render(
                    eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX, built=built, card=card, **ctx)
                (site_root / ctx["permalink"]).write_text(page)
                if ctx["no"] == bbc["no"]:
                    (site_root / "bigbrick.html").write_text(page)
            bb = bigbrick.cover(bbc["issue"])
    except Exception as exc:  # noqa: BLE001 - the front page must still publish
        print(f"big brick: skipped ({exc!r})")
    rotation = front_rotation(pin, lead, home, dispatches, now, brick=bigbrick.front_lead(bb, now.astimezone(ET).date()), mornin=mm_lead)
    html = env.get_template("hub.html").render(bigbrick=bb, morning=morning, stand_faces=weekly.face_css_url([e["key"] for e in eds]), den=den, tb=tb, weave=weave_billing(now), newyear=newyear_until(now), night=night, pin=pin,
        eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
        mm_plate_css=mornin.PLATE_CSS, rotation=rotation, ribbon=(rib := ribbon(eds, night)), marquee=marquee(night, rib, mm_list, chase_key(ranked, today_et), story=next((r for r in rotation if "morning" not in r["label"].lower()), None), main=load_main_event(str(today_et)[:10]), ranks=our_ranks()), top100=top_hundred(), n_find=n_find, find_players=players_line(n_players),
        lead=lead, river=[x for x in ranked if not any(r["href"] == x["href"] for r in rotation[:1])][:7], n_recaps=len(recaps), home=home, tops=tops,
        tonight=tonight_across(eds), dispatches=dispatches, shelf=shelf, known_dispatches=known_dispatches, editor=editor,
        today=now.astimezone(ET).strftime("%A, %B %-d, %Y"), weekday=now.astimezone(ET).strftime("%A"),
        ld_json=json.dumps(json_ld(eds, base)).replace("</", "<\\/"),
        built=datetime.now(timezone.utc).isoformat(timespec="minutes"))
    site_root.mkdir(parents=True, exist_ok=True)
    (site_root / "index.html").write_text(html)
    (site_root / "robots.txt").write_text(robots(base))
    from . import indexnow
    indexnow.key_file(site_root)  # proves our IndexNow pings (mac/indexnow.py)
    try:  # the master sitemap and the recaps feed (mac/recapfeed.py): how Google hears about a new final
        from . import recapfeed
        print("recap feed:", recapfeed.build(site_root, base))
    except Exception as exc:  # noqa: BLE001 - never stop the hub for a feed
        print(f"recap feed: skipped ({exc})")
    try:  # Our towns: a landing page per college town (local search). Never takes the front page down.
        from . import towns
        towns.build(site_root, base, eds, now)
    except Exception as e:
        print(f"towns: skipped ({e})")
    try:  # The wire desk: every wire service story, by service (mac.wireindex). Never takes the front page down.
        from . import wireindex
        print(f"wire desk: {len(wireindex.build(site_root, base, eds, now))} stories")
    except Exception as e:  # noqa: BLE001
        print(f"wire desk: skipped ({e})")
    try:  # Tags: a page per person, team and conference named in Fieldhouse Notes (mac.storytags). Never takes the front page down.
        from . import storytags as tags
        print(f"tags: {len(tags.build(site_root, base, eds, now))} pages")
    except Exception as e:  # noqa: BLE001
        print(f"tags: skipped ({e})")
    ppl = staff(mh)
    ld = {"@context": "https://schema.org", "@graph": [org_ld(mh, base)] + [
        {"@type": "Person", "@id": f"{base}masthead.html#{p['slug']}", "name": p["name"], "jobTitle": p.get("title", ""),
         "worksFor": {"@id": base + "#org"}, **({"description": p["bio"]} if p.get("bio") else {})} for p in ppl]}
    (site_root / "masthead.html").write_text(env.get_template("masthead.html").render(
        eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX, mh=mh, staff=ppl, desks=desks(mh, eds),
        ld_json=json.dumps(ld).replace("</", "<\\/")))
    desk_links(site_root, ppl)
    from . import atlarge
    al = atlarge.page_context()
    try:  # the reader's own Home Desk reads this (templates/static/desk.js); never takes the front page down
        desk_data(scorer, today_et, site_root, (al or {}).get("rows"))
    except Exception as e:  # noqa: BLE001
        print(f"desk: skipped ({e!r})")
    if al:
        (site_root / "at-large.html").write_text(env.get_template("atlarge.html").render(
            eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
            built=datetime.now(timezone.utc).isoformat(timespec="minutes"), **al))
    from . import rankroom
    try:  # The Rankings Room: ours vs the NET and the polls
        rr = rankroom.page_context()
        if rr:
            (site_root / "rankings.html").write_text(env.get_template("rankings.html").render(
                eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
                built=datetime.now(timezone.utc).isoformat(timespec="minutes"), **rr))
    except Exception as e:  # noqa: BLE001 - a bad poll file must not take the front page down
        print(f"rankings: skipped ({e})")
    from . import awards
    try:  # The National Mid Awards: Player of the Year, All-National-American Team, Coach of the Year
        aw = awards.page_context()
        if aw:
            (site_root / "awards.html").write_text(env.get_template("awards.html").render(
                eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
                built=datetime.now(timezone.utc).isoformat(timespec="minutes"), **aw))
    except Exception as e:  # noqa: BLE001 - a bad awards file must not take the front page down
        print(f"awards: skipped ({e!r})")
    from . import clutch
    try:  # Crunch Time: Comeback Kings and Foul Him, from the book's play-by-play
        ct = clutch.page_context()
    except Exception as exc:  # noqa: BLE001 - the rest of the hub must still publish
        print(f"crunch time: skipped ({exc!r})")
        ct = None
    if ct:
        (site_root / "crunch-time.html").write_text(env.get_template("crunch.html").render(
            eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
            built=datetime.now(timezone.utc).isoformat(timespec="minutes"), **ct))
    from . import watch
    (site_root / "watch.html").write_text(env.get_template("watch.html").render(
        eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
        today=now.astimezone(ET).strftime("%A, %B %-d, %Y"),
        built=datetime.now(timezone.utc).isoformat(timespec="minutes"), **watch.page_context(now)))
    watch.build_profiles(env, site_root, eds=eds, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
                         built=datetime.now(timezone.utc).isoformat(timespec="minutes"))
    media = mh.get("media") or {}
    has_notes = {lg.key for lg in LEAGUES.values() if lg.has("notes")}
    mld = {"@context": "https://schema.org", "@graph": [org_ld(mh, base), {
        "@type": "WebPage", "@id": base + "media.html", "url": base + "media.html", "name": "Media and credentials",
        "about": {"@id": base + "#org"}, "isPartOf": {"@id": base + "#site"}}]}
    (site_root / "media.html").write_text(env.get_template("media.html").render(
        eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX, mh=mh, media=media, editor=editor,
        notes_eds=[e for e in eds if e["key"] in has_notes], samples=media_samples(media, sts),
        ld_json=json.dumps(mld).replace("</", "<\\/")))
    # Privacy policy: the Google OAuth consent screen for the YouTube uploader links here.
    (site_root / "privacy.html").write_text(env.get_template("privacy.html").render(
        eds=eds, base=base, noindex=SITE_NOINDEX, mh=mh, updated=PRIVACY_UPDATED, morning=morning))
    (site_root / "terms.html").write_text(env.get_template("terms.html").render(
        eds=eds, base=base, noindex=SITE_NOINDEX, mh=mh, updated=PRIVACY_UPDATED))
    # Where TikTok sends the sign-in code for mac/tiktok.py (the redirect URI registered on the TikTok app).
    (site_root / "tiktok" / "callback").mkdir(parents=True, exist_ok=True)
    (site_root / "tiktok" / "callback" / "index.html").write_text(env.get_template("tiktok_callback.html").render())
    if morning:
        (site_root / "morning").mkdir(exist_ok=True)
        (site_root / "morning" / "index.html").write_text(env.get_template("morning.html").render(
            eds=eds, base=base, noindex=SITE_NOINDEX, morning=morning, issues=mm_list[:7]))
        (site_root / "morning" / "welcome").mkdir(exist_ok=True)
        (site_root / "morning" / "welcome" / "index.html").write_text(env.get_template("morning_welcome.html").render(
            eds=eds, base=base, noindex=SITE_NOINDEX, morning=morning))
    return site_root / "index.html"


NEWYEAR_UNTIL = datetime(2027, 1, 2, 6, 0, tzinfo=ET)


def newyear_until(now: datetime) -> int | None:
    """The New Year's 2027 film on the front page (templates/_newyear.html): up through New Year's Day, down at
    6 AM ET Jan 2. The cutoff in ms goes on the page too, so an older copy hides the band by itself."""
    return int(NEWYEAR_UNTIL.timestamp() * 1000) if now < NEWYEAR_UNTIL else None


def weave_billing(now: datetime, path: Path | None = None) -> dict[str, Any] | None:
    """MIDnight Weave on the front page (Matthew, Nov 16 2026): a published show gets top billing until
    11:59 AM ET the day after it aired. data/weave.json lists the shows; the newest one still in its window wins.
    "until" goes on the page too, so a copy built before noon hides the band once the window closes."""
    f = path or SHARED_DIR / "weave.json"
    try:
        shows = json.loads(f.read_text()).get("shows") or []
    except (OSError, ValueError):
        return None
    for s in shows:
        if not s.get("youtube") or not s.get("aired"):
            continue
        aired = datetime.fromisoformat(s["aired"]).date()
        until = datetime.combine(aired + timedelta(days=1), time(11, 59), tzinfo=ET)
        if now.astimezone(ET).date() >= aired and now < until:
            return {**s, "until": until.isoformat(), "until_ms": int(until.timestamp() * 1000)}
    return None


def den_teaser(site_root: Path, now: datetime) -> dict[str, Any] | None:
    """Tonight's line for the front page, from the Den's own slate file (None on a day with no slate)."""
    f = site_root / "den" / f"slate-{now.astimezone(ET):%Y-%m-%d}.json"
    try:
        games = json.loads(f.read_text()).get("games") or []
    except (OSError, ValueError, AttributeError):
        return None
    ours = {str(s["id"]) for g in games for s in (g.get("home") or {}, g.get("away") or {}) if s.get("edition") and s.get("id")}
    return {"games": len(games), "eligible": len(ours)} if games else None


def den_data(site_root: Path, now: datetime) -> None:
    """The Den's games (site/den/*.json via mac.den), then tonight's anchors, desk and partner links (mac.den_connect).
    Each step is fenced: a Den failure prints a line and never takes the front page down."""
    from . import den, den_connect
    try:
        den.build(site_root, now)
    except Exception as e:
        print("den: skipped,", repr(e))
        return
    try:  # Called Up, the NBA alumni grid (needs data/den/nba_alumni.json)
        from . import den_grid
        den_grid.build(site_root, now)
    except Exception as e:
        print("den_grid: skipped,", repr(e))
    d = site_root / "den"
    today = now.astimezone(ET).strftime("%Y-%m-%d")
    try:
        slate = json.loads((d / f"slate-{today}.json").read_text())
    except (OSError, ValueError):
        return
    try:
        results = json.loads((d / f"results-{today}.json").read_text())
    except (OSError, ValueError):
        results = None
    try:  # ledger_dir is read at call time so tests can point it at a temp folder
        den_connect.build(site_root, slate, results, now=now, ledger_dir=den_connect.LEDGER_DIR)
    except Exception as e:
        print("den_connect: skipped,", repr(e))


def den_connect_context(site_root: Path, now: datetime) -> dict[str, Any]:
    """Tonight's anchor desk, partner rail and season board for den.html (empty when there is no slate tonight)."""
    from .site_chrome import AD
    d = site_root / "den"
    today = now.astimezone(ET).strftime("%Y-%m-%d")
    out: dict[str, Any] = {"connect": None, "standings": None, "house_ad": AD}
    for k, f in (("connect", f"connect-{today}.json"), ("standings", "desk-standings.json")):
        try:
            out[k] = json.loads((d / f).read_text())
        except (OSError, ValueError):
            pass
    return out


def den_game_links(site_root: Path, links: dict[str, str]) -> dict[str, str]:
    """Game pages for the games on the Den's slates (every night the page can show), so each card links its game."""
    out: dict[str, str] = {}
    for f in sorted((site_root / "den").glob("slate-*.json")):
        try:
            games = json.loads(f.read_text()).get("games") or []
        except (OSError, ValueError, AttributeError):
            continue
        for g in games:
            href = links.get(str(g.get("id") or ""))
            if href and "/games/" in "/" + href:  # real game pages only; the TV listing is no use from a game card
                out[str(g["id"])] = href
    return out


def den_page(env: Environment, site_root: Path, eds: list[dict[str, Any]], names: str, base: str, now: datetime) -> dict[str, Any] | None:
    """The Den (/den.html): a static shell whose games run in the browser from site/den/*.json.
    Always written, so the nav link never 404s; on a day with no slate the page shows a quiet empty state.
    Returns the front page's one-line teaser, or None."""
    site_root.mkdir(parents=True, exist_ok=True)
    cfg = {"editions": {e["key"]: e["short"] for e in eds}, "colors": {**{e["key"]: e["color"] for e in eds}, **{e["short"]: e["color"] for e in eds}},
           "games": den_game_links(site_root, env.globals.get("game_link") or {})}
    (site_root / "den.html").write_text(env.get_template("den.html").render(
        eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
        built=now.isoformat(timespec="minutes"), cfg_json=json.dumps(cfg).replace("</", "<\\/"),
        **den_connect_context(site_root, now)))
    # A small widget other sites (JuiceBox Nation) can frame: tonight's closest games and the Called Up grid.
    (site_root / "embed").mkdir(exist_ok=True)
    (site_root / "embed" / "den.html").write_text(env.get_template("embed_den.html").render(base=base))
    return den_teaser(site_root, now)


def tops_page(env: Environment, site_root: Path, eds: list[dict[str, Any]], names: str, base: str, now: datetime) -> dict[str, Any] | None:
    """Tops and Bottoms (/tops.html, mac.tops): grade what's final, lock today's card at 8:15 AM ET, render the page.
    Fenced like the Den: a failure prints a line and the front page carries on. Returns the front page's rail line."""
    from . import lockcall, tops
    try:
        call = lockcall.page_context()
        lockcall.write_feed(site_root, base)
    except Exception as e:  # the podcast never takes the board down with it
        print("tops: podcast skipped,", repr(e))
        call = {}
    try:
        print("tops:", tops.run(now))
    except Exception as e:
        print("tops: picks skipped,", repr(e))
    try:
        (site_root / "tops.html").write_text(env.get_template("tops.html").render(
            eds=eds, names=names, base=base, season=SEASON_LABEL, noindex=SITE_NOINDEX,
            today_label=now.astimezone(ET).strftime("%A, %B %-d, %Y"),
            built=now.isoformat(timespec="minutes"), **tops.page_context(now), **call))
        return tops.teaser(now)
    except Exception as e:
        print("tops: page skipped,", repr(e))
        return None


def media_samples(media: dict[str, Any], sts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Coverage an SID can click through: the editor's hand-picked list, else our newest recaps and previews."""
    picked = [s for s in media.get("samples") or [] if s.get("href") and s.get("title")]
    if picked:
        return picked
    label = {"recap": "Recap", "preview": "Preview"}
    recaps = [s for s in sts if s["kind"] == "recap"][:3]
    previews = [s for s in sts if s["kind"] == "preview"][:2]
    return [{"title": s["title"], "href": s["href"], "kind": label[s["kind"]], "league": s["league"]} for s in recaps + previews]
