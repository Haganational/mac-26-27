"""Site-wide chrome built after the pages render: team colors, section anchors,
the search index, share cards, the web app manifest and robots.txt.

Everything here reads the rendered site/ folder or static config, so the page
templates stay simple: a template only needs to include the shared header and
footer from templates/_layout.html.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Iterable

from .config import LEAGUE, SEASON_LABEL, SITE_NOINDEX, SITE_URL, TEAMS, Team

SITE_NAME = "Hardwood Bricks"
FLOOR = "parquet"  # home hero hardwood: parquet, light or dark
YOUTUBE_CHANNEL = "hardwoodbricks"  # where our videos post (youtube.com/@hardwoodbricks, "Hardwood Bricks", from 2026-11-12)
YOUTUBE_CHANNEL_ID = "UCbh8k_bBCN7lUHmTmwyF7aQ"  # its Shorts playlist is "UUSH" + this id minus "UC"
TWITCH_CHANNEL = "juiceboxtv"  # kept for live streams; Home now leads with the YouTube Shorts player
# House banner ad. Placeholder until real sponsors: JuiceBox Nation, Matthew's own site.
TIP = {"venmo": "hardwoodbricks", "url": "https://venmo.com/u/hardwoodbricks",
       "line": "Hardwood Bricks is free and independent. Tips cover the data feeds, gas and arena trips."}
AD = {"name": "JuiceBox Nation", "url": "https://juiceboxnation.com/", "line": "Free games, no sign-in, plus fresh takes and live streams from the JuiceBox crew.", "cta": "Play free at juiceboxnation.com"}
# House slips (Matthew, Dec 8 2026): small labeled ads for his own shops, tucked at the very foot of pages, under our own
# stories and above the footer. Never above our stories. Colors are each shop's own (ohiomolecular.com site.css,
# juiceboxnation.com theme). The front page always shows Ohio Molecular; every other page shows one at random.
# Keys: bg (slip), accent (name + button), ink (button text), sub (small copy), s1/s2 (the two-stripe foot), mark (svg in _house.html).
SPONSOR = {"key": "om", "name": "Ohio Molecular", "who": "the editor's day job", "head": "Belzona where you need it.",
           "line": "Cold-applied repair for metal, concrete, rubber, roofs and floors. Spec'd and delivered across Northeast Ohio, on call 24/7.",
           "cta": "Get a product quote", "url": "https://ohiomolecular.com/quote.html?utm_source=hardwoodbricks&utm_medium=house_ad&utm_campaign=foot",
           "bg": "#0A2A4A", "accent": "#FF6A13", "ink": "#0A2A4A", "sub": "#D5E0EA", "s1": "#FF6A13", "s2": "#1E4D36", "mark": "om"}
JUICEBOX_SLIP = {"key": "jb", "name": "JuiceBox Nation", "who": "our sister shop", "head": "Free games. No sign-in. No juice.",
                 "line": "Fresh takes and live streams from the JuiceBox crew. Play a round between halves.",
                 "cta": "Play free", "url": "https://juiceboxnation.com/?utm_source=hardwoodbricks&utm_medium=house_ad&utm_campaign=foot",
                 "bg": "#0b0716", "accent": "#f43f5e", "ink": "#ffffff", "sub": "#d9cfe6", "s1": "#14b8a6", "s2": "#c084fc", "mark": "jb"}
HOUSE_SLIPS = (SPONSOR, JUICEBOX_SLIP)
BRAND = "#2a1a10"  # dark hickory: share cards, app icon and the phone address-bar tint (was green)
GOLD = "#f0c75e"
MORTAR = "#cdb99a"
BRICK_TONES = ("#9e3b26", "#8c3322", "#a8452c", "#93371f", "#b04d31", "#98402a", "#87301f", "#a33f27", "#7f2d1d")

# Pages in the order the top bar and footer list them. (path, label, one-line purpose, accent, search keywords)
PAGES: tuple[tuple[str, str, str, str, str], ...] = (
    ("index.html", f"{LEAGUE.short} home", "Tonight's games, teams, results, standings and against-the-spread records", "#2a78d6", "dashboard scores today tonight standings results"),
    ("tv.html", "Schedule & TV", "This week's grid and every game: tip time, TV, lines, model, rest and travel", "#6250d6", "schedule tv watch network espn+ calendar tip time this week tonight games rest travel"),
    ("odds.html", "Odds", "Every book's spread, total and moneyline, best price, open vs now", "#1baf7a", "odds lines spread total moneyline books best price betting"),
    ("ratings.html", "Ratings", "Power ratings, projected spreads and totals, where the model disagrees with the market", "#eb6834", "model ratings kenpom efficiency projections edge backtest"),
    ("weekly.html", "BricksIt Weekly", "The week on one page: the lead story, the column, news and notes", "#a8441c", "bricksit weekly newsletter week in review column look ahead predictions notes"),
    ("power.html", "Power Rankings", "The weekly power rankings: recent form plus road wins, with a capsule on every team", "#a8322a", "power rankings weekly top road wins capsule column"),
    ("players.html", "Players", f"Box-score ratings for every {LEAGUE.short} player, tied to the team model", "#199e70", "players player ratings bpm box score impact leaderboard"),
    ("book.html", "Almanac", "Every D-I conference: team ratings and player ratings from every game", "#9e3b26", "almanac book conferences d-i college basketball power ratings players acc sec big ten big 12 big east"),
    ("notes.html", "Fieldhouse Notes", "Dispatches from the season, game by game", "#7a2e1e", "fieldhouse notes dispatches column blog writing game notes"),
    ("news.html", "News", "Men's basketball headlines from every school, plus the preseason picture", "#d03b3b", "news headlines ticker articles preseason poll previews all-mac"),
    ("viz.html", "Data Visualized", "Line movement for every game, and when each book posts, on a clock that runs to tip-off", "#c9962c", "data visualized charts clock posting time opener first line books when lines post line movement steam move"),
    ("shakedown.html", "Conference Shakedown", "Ten seasons of home-court edge, ATS and over/unders by conference and gym", "#b5452b", "conference shakedown home court advantage gym ats against the spread over under totals ten years history"),
    ("move.html", "The Move", "How every line moved open to close, retail against Pinnacle, and two paper trades graded in public", "#b8862b", "line movement open close steam reverse line move sharp pinnacle clv closing line value paper trade"),
    ("travel.html", "Travel", "Routes, miles, road trips, rest days and time zones for every team", "#0f8fa8", "travel map miles rest road trip fatigue"),
)

_PAGE_FEATURE = {"notes.html": "notes", "book.html": "book"}
# Pages this league publishes: the MAC gets every page; other leagues skip the hand-built ones.
PAGES = tuple(p for p in PAGES if LEAGUE.has(_PAGE_FEATURE.get(p[0], "")) or p[0] not in _PAGE_FEATURE)


# ---------------------------------------------------------------- colors

def _lum(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ink_on(bg: str) -> str:
    """White or near-black text, whichever reads better on the background."""
    return "#ffffff" if contrast(bg, "#ffffff") >= 3 else "#111111"


def accent_for(team: Team) -> str:
    """Second color that stands out on the primary (falls back to white)."""
    return team.color2 if contrast(team.color, team.color2) >= 2.2 else "#ffffff"


def teams_css(teams: Iterable[Team] = TEAMS) -> str:
    """One class per team (.t-akron ...) that sets --tc / --tc2 / --tci for any element."""
    lines = ["/* Generated by mac/site_chrome.py from mac/config.py team colors. */"]
    for t in teams:
        sel = f'.t-{t.key}, [data-team="{t.key}"], a.pill[href$="teams/{t.key}.html"]'
        lines.append(f"{sel} {{ --tc: {t.color}; --tc2: {accent_for(t)}; --tci: {ink_on(t.color)}; --tca: var(--tc); }}")
    return "\n".join(lines) + "\n"


def nav_teams() -> list[dict[str, Any]]:
    return [{"key": t.key, "abbr": t.abbr, "short": t.short, "name": t.name, "espn_id": t.espn_id,
             "color": t.color, "color2": accent_for(t), "ink": ink_on(t.color)} for t in TEAMS]


# ---------------------------------------------------------------- section anchors

def slug(text: str) -> str:
    """Same rule as slug() in static/nav.js: ascii, lowercase, dashes."""
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-zA-Z0-9]+", "-", t).strip("-").lower()
    return t[:48].rstrip("-") or "section"


_TAG = re.compile(r"<[^>]+>")
_SECTION = re.compile(r"<section\b([^>]*)>", re.I)
_H2 = re.compile(r"<h2\b[^>]*>(.*?)</h2>", re.I | re.S)


def heading_text(inner_html: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(_TAG.sub("", inner_html))).strip()


def anchor_sections(page: str) -> tuple[str, list[tuple[str, str]]]:
    """Give every <section> that has an <h2> a stable id, so any section has a link.

    Returns the new HTML and the (id, heading) list in page order. Existing ids win.
    """
    out, found, used, pos = [], [], set(re.findall(r'\bid="([^"]+)"', page)), 0
    for m in _SECTION.finditer(page):
        out.append(page[pos:m.start()])
        attrs = m.group(1)
        nxt = _SECTION.search(page, m.end())
        stop = nxt.start() if nxt else len(page)
        h2 = _H2.search(page, m.end(), stop)
        title = heading_text(h2.group(1)) if h2 else ""
        idm = re.search(r'\bid="([^"]+)"', attrs)
        if title and not idm:
            base = slug(title)
            sid, n = base, 2
            while sid in used:
                sid, n = f"{base}-{n}", n + 1
            used.add(sid)
            attrs = f' id="{sid}"' + attrs
            found.append((sid, title))
        elif title and idm:
            found.append((idm.group(1), title))
        out.append(f"<section{attrs}>")
        pos = m.end()
    out.append(page[pos:])
    return "".join(out), found


# ---------------------------------------------------------------- search index

def _fold(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def search_entry(kind: str, title: str, url: str, sub: str = "", key: str = "", extra: str = "") -> dict[str, str]:
    e = {"k": kind, "t": title, "u": url}
    if sub:
        e["s"] = sub
    if key:
        e["c"] = key
    hay = _fold(" ".join(x for x in (title, sub, extra) if x))
    if hay != _fold(title):
        e["h"] = hay
    return e


def build_search_index(sections: dict[str, list[tuple[str, str]]], games: list[dict[str, Any]],
                       have_box: set[str], profiles: dict[str, list[dict[str, Any]]],
                       coaches: dict[str, str], standings: dict[str, dict[str, Any]],
                       et_label) -> list[dict[str, str]]:
    """Everything a visitor might type: pages, page sections, teams, coaches, players, games."""
    idx: list[dict[str, str]] = []
    page_label = {p[0]: p[1] for p in PAGES}
    page_kw = {p[0]: p[4] for p in PAGES}
    for path, label, purpose, _, kw in PAGES:
        idx.append(search_entry("Page", label, path, purpose, extra=kw))
    for t in TEAMS:
        rec = standings.get(t.key, {})
        sub = f"{rec.get('w', 0)}-{rec.get('l', 0)}, {rec.get('cw', 0)}-{rec.get('cl', 0)} {LEAGUE.short}" if rec else ""
        if coaches.get(t.key):
            sub += f" · Coach {coaches[t.key]}"
        idx.append(search_entry("Team", t.name, f"teams/{t.key}.html", sub, t.key, f"{t.abbr} {t.short}"))
        if coaches.get(t.key):
            idx.append(search_entry("Coach", coaches[t.key], f"teams/{t.key}.html", f"{t.short} head coach", t.key))
        idx.append(search_entry("TV", f"{t.short} TV schedule", f"tv.html#{t.key}", "Every game, tip time and network", t.key, f"{t.abbr} watch"))
        idx.append(search_entry("Travel", f"{t.short} travel map", f"travel.html#{t.key}", "Route, miles and rest", t.key, t.abbr))
        idx.append(search_entry("News", f"{t.short} news", f"news.html#{t.key}", "Latest headlines", t.key, t.abbr))
    for path, secs in sections.items():
        team_key = path[6:-5] if path.startswith("teams/") else ""
        team = next((t for t in TEAMS if t.key == team_key), None)
        if path.startswith("games/"):
            continue  # games are listed below with a better title
        where = team.short if team else page_label.get(path, path)
        for sid, title in secs:
            idx.append(search_entry("Section", title, f"{path}#{sid}", where, team_key,
                                    (team.abbr if team else page_kw.get(path, ""))))
    for key, plist in profiles.items():
        team = next(t for t in TEAMS if t.key == key)
        for p in plist:
            bits = [team.short]
            if p.get("jersey"):
                bits.append(f"#{p['jersey']}")
            bits += [x for x in (p.get("position"), p.get("class_name")) if x]
            pg = (p.get("season") or {}).get("per_game") or {}
            if (p.get("season") or {}).get("gp"):
                bits.append(f"{pg.get('pts')} ppg")
            url = f"players/{slug(p['name'])}-{p['espn_id']}.html" if p.get("name") else f"teams/{key}.html#p{p['espn_id']}"
            idx.append(search_entry("Player", p["name"], url, " · ".join(bits), key,
                                    f"{team.abbr} {p.get('hometown') or ''} {p.get('previous_school') or ''}"))
    # Upcoming games first (soonest on top), then results (latest on top); the search keeps this order on ties.
    ordered = sorted((g for g in games if not g["completed"]), key=lambda g: g["date"]) + \
        sorted((g for g in games if g["completed"]), key=lambda g: g["date"], reverse=True)
    for g in ordered:
        h, a = g["home"], g["away"]
        mac_key = h.get("key") or a.get("key") or ""
        when = et_label(g)
        if g["completed"]:
            title = f"{a['abbr']} {a['score']}, {h['abbr']} {h['score']}"
            sub = f"Final · {when}"
        elif g.get("live"):
            title = f"{a['abbr']} {a['score'] or 0}, {h['abbr']} {h['score'] or 0}"
            sub = f"Live · {(g.get('detail') or '').replace(' - ', ' ')}"
        else:
            title = f"{a['abbr']} {'vs' if g.get('neutral_site') else 'at'} {h['abbr']}"
            sub = when
        url = f"games/{g['game_id']}.html" if g["game_id"] in have_box else f"tv.html#g{g['game_id']}"
        nets = " ".join(n["name"] for n in (g.get("watch") or {}).get("nets", []))
        if nets and not g["completed"]:
            sub += f" · {nets}"
        idx.append(search_entry("Game", title, url, sub, mac_key,
                                f"{a['name']} {h['name']} {g.get('venue') or ''} {g.get('venue_city') or ''} {nets}"))
    return idx


# ---------------------------------------------------------------- share images

# Athens Block on the share cards: paper, ink and rules, the same faces as the site.
FONT_DIR = Path(__file__).resolve().parent.parent / "templates" / "static" / "fonts"
PAPER, INK, INK2, MUTED, GRID, BRICK = "#f4efe4", "#1a1410", "#4a4038", "#857a6c", "#ddd3c2", "#9e3b26"
_FACES = {"serif": "ZillaSlab-SemiBold.ttf", "serif-reg": "ZillaSlab-Regular.ttf", "serif-it": "ZillaSlab-SemiBoldItalic.ttf",
          "cond": "SofiaSansExtraCondensed-SemiBold.ttf", "cond-bold": "SofiaSansExtraCondensed-ExtraBold.ttf", "sans": "SofiaSans-Regular.ttf"}


def _font(size: int, bold: bool = True, face: str | None = None):
    """A house face from templates/static/fonts; DejaVu if the files are missing."""
    from PIL import ImageFont
    names = ([str(FONT_DIR / _FACES[face])] if face else []) + (
        ["DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"]
        if bold else ["DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "LiberationSans-Regular.ttf"])
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _fit(draw, text: str, max_w: int, size: int, bold: bool = True, face: str | None = None):
    while size > 18:
        f = _font(size, bold, face)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 4
    return _font(size, bold, face)


def _spaced(draw, xy: tuple[float, float], text: str, font, fill: str, track: float = 0.12) -> float:
    """Letter-spaced caps, the way the site sets its labels. Returns the width drawn."""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + font.size * track
    return x - xy[0]


def _spaced_len(draw, text: str, font, track: float = 0.12) -> float:
    return sum(draw.textlength(ch, font=font) + font.size * track for ch in text)


def _stripe(draw, y: int, h: int, w: int, x0: int = 0) -> None:
    n = len(TEAMS)
    for i, t in enumerate(TEAMS):
        draw.rectangle([x0 + i * (w - x0) // n, y, x0 + (i + 1) * (w - x0) // n, y + h], fill=t.color)


def _bricks(draw, x0: int, y0: int, x1: int, y1: int, brick: int = 44, course: int = 20, gap: int = 3) -> None:
    """Running-bond red brick with mortar joints, like the walks across a college green."""
    import random
    rnd = random.Random(7)
    draw.rectangle([x0, y0, x1, y1], fill=MORTAR)
    row = 0
    y = y0
    while y < y1:
        x = x0 - (brick // 2 if row % 2 else 0)
        while x < x1:
            draw.rectangle([max(x0, x + gap // 2), y + gap // 2, min(x1, x + brick - gap // 2 - 1), min(y1, y + course - gap // 2 - 1)],
                           fill=rnd.choice(BRICK_TONES))
            x += brick
        y += course
        row += 1


def _footer(d, W: int, H: int) -> None:
    """One course of brick and the team stripe along the foot, the site's address above them."""
    _bricks(d, 0, H - 40, W, H - 10, brick=56, course=15, gap=3)
    _stripe(d, H - 10, 10, W)
    url = SITE_URL.split("//", 1)[-1].rstrip("/").upper()
    f = _font(24, face="cond")
    _spaced(d, (W - 72 - _spaced_len(d, url, f), H - 84), url, f, MUTED)


def share_card(path: Path, title: str, subtitle: str, *, bg: str = BRAND, accent: str = GOLD,
               kicker: str = f"{SITE_NAME.upper()} · {LEAGUE.short} {SEASON_LABEL}", lines: Iterable[str] = ()) -> None:
    """1200x630 PNG for link previews (Open Graph / X cards / iMessage), set like a page of the paper.
    A team card (bg is the team color) runs that color down the left edge and in its kicker."""
    from PIL import Image, ImageDraw
    W, H = 1200, 630
    team = bg != BRAND
    tone = bg if team else BRICK
    if contrast(tone, PAPER) < 2.2:  # a pale team color would vanish on the paper
        tone = _mix(tone, INK, 0.55)
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    left = 72
    if team:
        d.rectangle([0, 0, 28, H - 40], fill=bg)
        left = 92
    d.rectangle([left, 52, W - 72, 59], fill=INK)  # heavy rule over the kicker, like a section head
    _spaced(d, (left, 80), kicker.upper(), _font(28, face="cond"), tone, 0.14)
    title_font = _fit(d, title, W - left - 72, 104, face="serif")
    d.text((left - 4, 126), title, font=title_font, fill=INK)
    y = 140 + title_font.size + 18
    sub_font = _font(36, False, face="serif-reg")
    for chunk in _wrap(d, subtitle, sub_font, W - left - 110)[:3]:
        d.text((left, y), chunk, font=sub_font, fill=INK2)
        y += 48
    ls = list(lines)[:3]
    if ls:
        y += 14
        d.line([left, y, W - 72, y], fill=GRID, width=2)
        y += 14
        for ln in ls:
            d.text((left, y), ln, font=_font(34, face="cond-bold"), fill=INK)
            y += 44
    _footer(d, W, H)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def story_card(path: Path, kicker: str, title: str, deck: str = "", by: str = "") -> None:
    """1200x630 link preview for a story with no photo (Fieldhouse Notes, All-Conference Watch, Elevators): the page of
    the paper it came from. Kicker in brick over a heavy rule, the headline wrapped up to three lines, a line of the
    story, the byline, a course of brick at the foot (Dec 7 2026)."""
    from PIL import Image, ImageDraw
    W, H, left, right = 1200, 630, 72, 72
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rectangle([left, 52, W - right, 59], fill=INK)
    _spaced(d, (left, 80), kicker.upper(), _font(28, face="cond"), BRICK, 0.14)
    width = W - left - right
    for size in (84, 76, 68, 60, 54, 48):
        tf = _font(size, face="serif")
        lines = _wrap(d, title, tf, width)
        if len(lines) <= 3:
            break
    lines = lines[:3]
    y = 128
    for ln in lines:
        d.text((left - 3, y), ln, font=tf, fill=INK)
        y += int(tf.size * 1.12)
    room = (H - 140) - (y + 16)
    df = _font(32, False, face="serif-reg")
    if deck and room >= 44:
        y += 16
        dl = _wrap(d, deck, df, width - 40)
        keep = dl[:max(1, min(2, room // 44))]
        if len(dl) > len(keep):
            keep[-1] = keep[-1].rstrip(" ,;:.") + "…"
        for ln in keep:
            d.text((left, y), ln, font=df, fill=INK2)
            y += 44
    if by:
        _spaced(d, (left, H - 120), f"BY {by.upper()}", _font(26, face="cond-bold"), INK, 0.12)
    _footer(d, W, H)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def _headline(d, text: str, width: int, sizes: tuple[int, ...], most: int = 3):
    """The largest serif size that sets the headline in `most` lines or fewer -> (font, lines)."""
    for size in sizes:
        f = _font(size, face="serif")
        lines = _wrap(d, text, f, width)
        if len(lines) <= most:
            break
    return f, lines[:most]


def _deck_lines(d, deck: str, font, width: int, most: int) -> list[str]:
    lines = _wrap(d, deck, font, width)
    keep = lines[:max(0, most)]
    if keep and len(lines) > len(keep):
        keep[-1] = keep[-1].rstrip(" ,;:.") + "…"
    return keep


def photo_card(path: Path, photo: Path, kicker: str, title: str, deck: str = "", by: str = "") -> None:
    """1200x630 link preview for a story with a photo (Matthew, Dec 14 2026: cards with "sex appeal and pull").
    A wide photo runs full bleed under a dark fade with the headline set over it in white; a tall photo stands at
    the left with the headline beside it on the paper. A course of brick at the foot either way."""
    from PIL import Image, ImageDraw, ImageOps
    W, H = 1200, 630
    src = ImageOps.exif_transpose(Image.open(photo)).convert("RGB")
    url = SITE_URL.split("//", 1)[-1].rstrip("/").upper()
    if src.width >= src.height * 1.15:
        img = ImageOps.fit(src, (W, H), centering=(0.5, 0.42))
        fade = Image.new("L", (1, H))
        for y in range(H):
            fade.putpixel((0, y), int(min(238, 36 + 250 * max(0.0, (y - 110) / (H - 110)) ** 0.8)))
        img = Image.composite(Image.new("RGB", (W, H), "#140b08"), img, fade.resize((W, H)))
        d = ImageDraw.Draw(img)
        _bricks(d, 0, H - 26, W, H, brick=56, course=13, gap=3)
        tf, lines = _headline(d, title, W - 128, (84, 76, 68, 60, 54))
        foot = H - 78
        y = foot - 26 - int(tf.size * 1.1) * len(lines)
        kf = _font(26, face="cond-bold")
        kw = _spaced_len(d, kicker.upper(), kf, 0.14)
        d.rectangle([64, y - 62, 64 + kw + 28, y - 20], fill=BRICK)
        _spaced(d, (78, y - 55), kicker.upper(), kf, "#ffffff", 0.14)
        for ln in lines:
            d.text((64, y), ln, font=tf, fill="#ffffff")
            y += int(tf.size * 1.1)
        credit = (f"BY {by.upper()}  ·  " if by else "") + url
        _spaced(d, (64, foot), credit, _font(24, face="cond-bold"), "#e9dccb", 0.12)
    else:
        img = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(img)
        pw = 470
        img.paste(ImageOps.fit(src, (pw, H - 40), centering=(0.5, 0.2)), (0, 0))
        d.rectangle([pw, 0, pw + 8, H - 40], fill=BRICK)
        left, right = pw + 50, 56
        width = W - left - right
        d.rectangle([left, 52, W - right, 59], fill=INK)
        _spaced(d, (left, 80), kicker.upper(), _font(26, face="cond"), BRICK, 0.14)
        tf, lines = _headline(d, title, width, (64, 58, 54, 50, 46, 42), most=4)
        y = 128
        for ln in lines:
            d.text((left - 2, y), ln, font=tf, fill=INK)
            y += int(tf.size * 1.12)
        df = _font(28, False, face="serif-reg")
        room = (H - 150) - (y + 30)
        if deck and room >= 38:
            d.line([left, y + 14, W - right, y + 14], fill=GRID, width=2)
            y += 30
            for ln in _deck_lines(d, deck, df, width, min(3, room // 38)):
                d.text((left, y), ln, font=df, fill=INK2)
                y += 38
        if by:
            _spaced(d, (left, H - 120), f"BY {by.upper()}", _font(24, face="cond-bold"), INK, 0.12)
        _footer(d, W, H)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, quality=88, optimize=True)


def poster_card(path: Path, kicker: str, title: str, deck: str = "", by: str = "", color: str = BRAND) -> None:
    """1200x630 link preview for a story with no photo: a poster in the team's color (the house hickory when the
    story has no team), a gold slash down the right, the headline large in white (Dec 14 2026)."""
    from PIL import Image, ImageDraw
    W, H = 1200, 630
    base = _mix(color, "#0d0706", 0.30)
    if contrast(base, "#ffffff") < 6:  # a pale team color: deepen it until white type reads
        base = _mix(color, "#0d0706", 0.62)
    img = Image.new("RGB", (W, H), base)
    d = ImageDraw.Draw(img)
    d.polygon([(1010, 0), (W, 0), (W, H), (860, H)], fill=_mix(base, "#ffffff", 0.10))
    d.polygon([(985, 0), (1010, 0), (860, H), (835, H)], fill=GOLD)
    _bricks(d, 0, H - 26, W, H, brick=56, course=13, gap=3)
    _spaced(d, (64, 56), kicker.upper(), _font(26, face="cond-bold"), GOLD, 0.14)
    width = 740
    tf, lines = _headline(d, title, width, (112, 98), most=2)  # a short headline gets poster-size type
    if len(_wrap(d, title, tf, width)) > 2:
        tf, lines = _headline(d, title, width, (84, 76, 70, 64, 58, 52), most=4)
    y = 106
    for ln in lines:
        d.text((64, y), ln, font=tf, fill="#ffffff")
        y += int(tf.size * 1.1)
    foot = H - 78
    df = _font(30, False, face="serif-reg")
    room = (foot - 14) - (y + 34)
    if deck and room >= 40:
        d.rectangle([64, y + 14, 64 + width, y + 16], fill="#ffffff")
        y += 34
        for ln in _deck_lines(d, deck, df, width, min(2, room // 40)):
            d.text((64, y), ln, font=df, fill="#eadfd2")
            y += 40
    url = SITE_URL.split("//", 1)[-1].rstrip("/").upper()
    _spaced(d, (64, foot), (f"BY {by.upper()}  ·  " if by else "") + url, _font(24, face="cond-bold"), "#e9dccb", 0.12)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def top_performer(box: dict[str, Any] | None, espn_id: Any) -> dict[str, Any] | None:
    """The side's leading scorer from the box (rebounds plus assists break a tie), with up to two other lines
    worth printing beside his points: 5+ rebounds, 4+ assists, 3+ blocks or steals, best first."""
    rows = [p for p in (box or {}).get("players", []) if str(p.get("team_espn_id")) == str(espn_id) and not p.get("dnp")]
    if not rows:
        return None
    p = max(rows, key=lambda r: (r.get("pts") or 0, (r.get("reb") or 0) + (r.get("ast") or 0)))
    if not p.get("pts"):
        return None
    floor = {"reb": 5, "ast": 4, "blk": 3, "stl": 3}
    best = sorted((k for k, f in floor.items() if (p.get(k) or 0) >= f), key=lambda k: -(p[k] / floor[k]))[:2]
    extra = [k for k in floor if k in best]  # printed in box-score order: REB, AST, BLK, STL
    words = [w for w in p["name"].split() if w.rstrip(".").lower() not in ("jr", "sr", "ii", "iii", "iv")] or [p["name"]]
    return {"name": p["name"], "last": words[-1], "pts": p["pts"], "extra": [f"{p[k]} {k.upper()}" for k in extra],
            "jersey": p.get("jersey")}


def _capsule(d, x0: int, x1: int, top: int, tp: dict[str, Any], tc: str, mark: str) -> None:
    """Top performer, set small in the paper beside the score: a team-color roundel (jersey number, else initials),
    the surname, points in bold and the next line or two under them. Nothing is drawn if it would not fit."""
    w = x1 - x0
    if w < 120:
        return
    r = 30
    d.ellipse([x0, top, x0 + 2 * r, top + 2 * r], fill=tc)
    mf = _fit(d, mark, 2 * r - 14, 32, face="cond-bold")
    mw = d.textlength(mark, font=mf)
    d.text((x0 + r - mw / 2, top + r - mf.size * 0.62), mark, font=mf, fill=ink_on(tc))
    y = top + 2 * r + 10
    nf = _fit(d, tp["last"], w, 38, face="serif")
    d.text((x0, y), tp["last"], font=nf, fill=INK)
    y += 48
    pf = _font(42, face="cond-bold")
    _spaced(d, (x0, y), f"{tp['pts']} PTS", pf, INK, 0.04)
    y += 50
    if tp["extra"]:
        line = " · ".join(tp["extra"])
        ef = _font(30, face="cond")
        while _spaced_len(d, line, ef, 0.06) > w and len(tp["extra"]) > 1:
            tp = {**tp, "extra": tp["extra"][:1]}
            line = tp["extra"][0]
        _spaced(d, (x0, y), line, ef, INK2, 0.06)


def _initials(name: str) -> str:
    parts = [w for w in name.replace(".", " ").split() if w[:1].isalpha() and w.lower() not in ("jr", "sr", "ii", "iii", "iv")]
    return (parts[0][0] + parts[-1][0]).upper() if len(parts) > 1 else name[:2].upper()


def game_card(path: Path, g: dict[str, Any], colors: dict[str, str], box: dict[str, Any] | None = None) -> None:
    """Final score card, set like a box-score head: each side capped in its team color, the winner in full ink.
    With a box score, each side's top performer sits small in the paper to the right of its score."""
    from PIL import Image, ImageDraw
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    d.rectangle([72, 52, W - 72, 59], fill=INK)
    from .schedule_view import to_et
    t = to_et(g["date"])  # the game's own (Eastern) day, not the UTC date, which runs a day ahead for late tips
    _spaced(d, (72, 76), f"FINAL · {t:%a %b} {t.day}".upper(), _font(28, face="cond"), BRICK, 0.14)
    venue = (g.get("venue") or "")[:44].upper()
    vf = _font(24, face="cond")
    _spaced(d, (W - 72 - _spaced_len(d, venue, vf, 0.1), 80), venue, vf, MUTED, 0.1)
    col = (W - 144 - 48) // 2
    tops = [top_performer(box, s.get("espn_id")) for s in (g["away"], g["home"])]
    jerseys = all(t and t.get("jersey") for t in tops)  # numbers only when both sides have one, else initials on both
    for i, side in enumerate((g["away"], g["home"])):
        x0 = 72 + i * (col + 48)
        tc = colors.get(side.get("key") or "", "#3a3f4a")
        won = (side["score"] or 0) > (g["home" if i == 0 else "away"]["score"] or 0)
        d.rectangle([x0, 132, x0 + col, 146], fill=tc)
        _spaced(d, (x0, 166), side["abbr"].upper(), _font(30, face="cond-bold"), INK2, 0.1)
        name = side["name"]
        d.text((x0, 204), name, font=_fit(d, name, col, 46, face="serif"), fill=INK)
        sf = _font(230, face="cond-bold")
        d.text((x0 - 6, 250), str(side["score"]), font=sf, fill=INK if won else "#b9ad9a")
        d.line([x0, 520, x0 + col, 520], fill=INK, width=2)
        tp = top_performer(box, side.get("espn_id"))
        if tp:
            mark = f"#{tp['jersey']}" if jerseys and tp.get("jersey") else _initials(tp["name"])
            _capsule(d, x0 + int(d.textlength(str(side["score"]), font=sf)) + 34, x0 + col, 282, tp, tc, mark)
    d.line([W // 2, 132, W // 2, 520], fill=GRID, width=2)
    _footer(d, W, H)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def app_icon(path: Path, size: int) -> None:
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (size, size), BRAND)
    d = ImageDraw.Draw(img)
    # Brick walk along the bottom third, the masthead's serif "HB" above: gold H, paper B, like the top bar.
    _bricks(d, 0, int(size * 0.68), size, size, brick=max(8, size // 5), course=max(4, size // 10), gap=max(1, size // 90))
    f = _font(int(size * 0.44), face="serif")
    w = d.textlength("HB", font=f)
    x = (size - w) / 2
    d.text((x, size * 0.1), "H", font=f, fill=GOLD)
    d.text((x + d.textlength("H", font=f), size * 0.1), "B", font=f, fill="#f6ecd8")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


def _wrap(draw, text: str, font, max_w: int) -> list[str]:
    out, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            if cur:
                out.append(cur)
            cur = word
    if cur:
        out.append(cur)
    return out


def _mix(a: str, b: str, t: float) -> str:
    pa = [int(a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    pb = [int(b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(pa, pb))


def pillow_ok() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- manifest, robots

def manifest() -> str:
    return json.dumps({
        "name": f"{SITE_NAME} · {LEAGUE.short} Men's Basketball {SEASON_LABEL}",
        "short_name": SITE_NAME,
        "description": f"Scores, lines, ratings, TV, travel and news for all {len(TEAMS)} {LEAGUE.short} teams.",
        "start_url": "./index.html",
        "scope": "./",
        "display": "standalone",
        "background_color": BRAND,
        "theme_color": BRAND,
        "icons": [
            {"src": "static/og/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "static/og/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }, indent=1)


def desk_manifest() -> str:
    """The author desk as its own home-screen app: added from desk.html, it opens straight to a new dispatch."""
    m = json.loads(manifest())
    m.update(name=f"{SITE_NAME} desk · {LEAGUE.short}", short_name="HB Desk", id="./desk.html",
             description="File a Fieldhouse Notes dispatch: dictate it, add photos, publish.", start_url="./desk.html")
    # Installed on a computer (Chrome or Edge: Install app), the desk opens stories written elsewhere:
    # right-click a Word, text or Markdown file > Open with > HB Desk and it lands in the form (Dec 12 2026).
    m["file_handlers"] = [{"action": "./desk.html", "accept": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
        "text/plain": [".txt"], "text/markdown": [".md", ".markdown"], "text/html": [".html", ".htm"]}}]
    m["launch_handler"] = {"client_mode": "navigate-new"}
    return json.dumps(m, indent=1)


# Author-desk shortcuts (desk.html?game=..., ?player=..., ?by=...) are noindex tool links. They are NOT
# blocked here: a Disallow (tried Dec 11 2026) stops Google reading the noindex, and Search Console then
# reported "Indexed, though blocked by robots.txt". Pages now carry them in data-go instead of href.
DESK_SHORTCUTS = ""


def robots() -> str:
    if SITE_NOINDEX:
        return "User-agent: *\nDisallow: /\n"
    return f"User-agent: *\nAllow: /\n{DESK_SHORTCUTS}Sitemap: {SITE_URL}sitemap.xml\n"


def forward(href: str) -> str:
    """A tiny page that sends readers and crawlers on to `href` (a retired address that should not 404)."""
    h = html.escape(href, quote=True)
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Moved</title>'
            f'<meta name="robots" content="noindex, follow">'
            f'<meta http-equiv="refresh" content="0; url={h}"></head>'
            f'<body><p><a href="{h}">This page has moved.</a></p></body></html>\n')


def news_sitemap(items: Iterable[tuple[str, str, str]], now: datetime, days: float = 2.0) -> str:
    """Google News sitemap: game recaps published in the last two days (Google reads no older).

    Search Console calls an empty file an error (seen Dec 28 2026 on days with no finals), so a quiet edition
    lists its newest story, or its front page, as a plain address with no news tags.
    """
    items = list(items)
    cut = now.astimezone(timezone.utc).timestamp() - days * 86400
    rows = []
    for path, title, pub in sorted(items, key=lambda x: x[2], reverse=True):
        try:
            ts = datetime.fromisoformat(pub.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        if ts < cut:
            continue
        rows.append(f"<url><loc>{html.escape(SITE_URL + path)}</loc><news:news><news:publication><news:name>{SITE_NAME}</news:name>"
                    f"<news:language>en</news:language></news:publication><news:publication_date>{html.escape(pub)}</news:publication_date>"
                    f"<news:title>{html.escape(title)}</news:title></news:news></url>")
    if not rows:
        newest = max(items, key=lambda x: x[2])[0] if items else ""
        rows = [f"<url><loc>{html.escape(SITE_URL + newest)}</loc></url>"]
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
            'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">' + "".join(rows[:1000]) + "</urlset>\n")


def sitemap(paths: Iterable[str], lastmod: dict[str, str] | None = None) -> str:
    # A folder's index.html is listed as the folder, matching its canonical link.
    # lastmod: path -> the page's own dateModified (game recaps). Google only trusts <lastmod> when it is
    # accurate, so pages rebuilt every run without a real change get none (Matthew, Dec 11 2026: recaps in search).
    lastmod = lastmod or {}
    def row(p: str) -> str:
        lm = f"<lastmod>{html.escape(lastmod[p])}</lastmod>" if lastmod.get(p) else ""
        return f"<url><loc>{html.escape(SITE_URL + (p[:-10] if p.endswith('index.html') else p))}</loc>{lm}</url>"
    urls = "".join(row(p) for p in paths)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
