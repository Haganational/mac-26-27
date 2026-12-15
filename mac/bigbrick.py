"""The Big Brick: the national weekly on the front-page newsstand (Matthew, Dec 6 2026).

One magazine across all 27 conferences: the previous week's biggest upsets, biggest comebacks and most
compelling stories, leaning local and toward the at-large contenders, with every conference's standings
in fine print on one page, like the FOR THE RECORD page of a metro daily.

The issue is a hand-edited file, data/bigbrick/NNN.json (newest shows), written from the facts sheet:

    python -m mac.bigbrick brief [YYYY-MM-DD]     # facts for the week ending the Saturday on or before that day

    {"issue": 1, "date": "2026-12-06", "week": "Nov. 29 - Dec. 5",
     "cover": {"kicker", "headline", "deck", "game_id", "body": [paragraphs],
               "image": {"file" (in templates/static/bigbrick/), "caption", "credit"}},  # the long-lens picture
     "upsets":    [{"headline", "score", "body", "conf"}],
     "comebacks": [{"headline", "score", "body", "conf"}],
     "stories":   [{"kicker", "headline", "body": [paragraphs], "lean": "local" | "at-large"}],
     "byline": "Hardwood Bricks staff"}

The weekly run (Dec 15 2026): a scheduled task every Monday morning asks `python -m mac.bigbrick due`, writes the
issue from the facts sheet by data/bigbrick/WRITING.md, and merges it. The Mid-Nationals box is not written by
hand: it is read from the awards snapshot of the issue's own date (data/awards/YYYY-MM-DD.json), so it stays put too.

The issue stays put for the week. The standings page does not: it is read from every edition's data.json
at each build, so it is current every day (Matthew, Dec 6 2026).
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .config import SHARED_DIR

DIR = SHARED_DIR / "bigbrick"
NAME = "The Big Brick"
# Its own faces (Matthew, Dec 6 2026: "new font and feel", then "alter typeface in the middle of the copy and all over",
# newspaper and magazine era faces): Bodoni Moda nameplate; Libre Franklin gothic for kickers and lines; the cover in
# Abril Fatface over Libre Caslon; the Upsets in Oswald tabloid heads over Libre Baskerville; the Comebacks in Playfair
# over EB Garamond; the Stories in DM Serif Display over Old Standard; For the Record in Pathway Gothic agate.
FONTS = "https://fonts.googleapis.com/css2?family=Bodoni+Moda:ital,opsz,wght@0,6..96,500..900;1,6..96,500..700&family=Libre+Caslon+Text:ital,wght@0,400;0,700;1,400&family=Libre+Franklin:wght@500;600;700;800;900&family=League+Gothic&family=Abril+Fatface&family=Oswald:wght@500;600;700&family=Libre+Baskerville:ital@0;1&family=Playfair+Display:ital,wght@0,700;0,900;1,900&family=EB+Garamond:ital@0;1&family=DM+Serif+Display:ital@0;1&family=Old+Standard+TT:ital@0;1&family=Pathway+Gothic+One&display=swap"


def issues(root: Path = DIR) -> list[Path]:
    return sorted(root.glob("[0-9][0-9][0-9].json")) if root.exists() else []


def latest(root: Path = DIR, today: date | None = None) -> dict[str, Any] | None:
    """The newest issue whose date has come (Eastern). An issue dated tomorrow stays off the site until then."""
    if today is None:
        from .schedule_view import ET
        today = datetime.now(timezone.utc).astimezone(ET).date()
    for f in reversed(issues(root)):
        d = json.loads(f.read_text())
        if date.fromisoformat(d["date"]) <= today:
            return d
        if d.get("preview_from") and date.fromisoformat(d["preview_from"]) <= today:
            return {**d, "preview": True}  # Matthew, Dec 6 2026: a preview edition can go up before the issue's date
    return None


# ---------------------------------------------------------------- the standings page (daily)


def standings(eds: list[Any], site_root: Path) -> list[dict[str, Any]]:
    """Every conference's table from the data.json its edition wrote on this build, ordered by short name.
    Rows: team, conference W-L, overall W-L, streak; the leader is marked."""
    out = []
    for lg in sorted(eds, key=lambda lg: lg.short.lower()):
        f = (site_root / lg.path if lg.path else site_root) / "data.json"
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        rows = [{"team": r["team"], "key": r["key"], "cw": r.get("cw", 0), "cl": r.get("cl", 0), "w": r["w"], "l": r["l"],
                 "streak": r.get("streak", "-"), "href": f"{lg.path}teams/{r['key']}.html"} for r in d.get("standings") or []]
        if rows:
            out.append({"key": lg.key, "short": lg.short, "name": lg.name, "rows": rows, "updated": d.get("generated_et", "")})
    return out


def _game_href(site_root: Path, game_id: str) -> str | None:
    from .leagues import ALL
    if not game_id:
        return None
    for lg in ALL.values():
        if (site_root / lg.path / "games" / f"{game_id}.html").exists():
            return f"{lg.path}games/{game_id}.html"
    return None


def _dates(week: list[str]) -> str:
    a, b = (date.fromisoformat(x) for x in week)
    fmt = lambda d: d.strftime("%b. %-d").replace("May.", "May").replace("Jun.", "June").replace("Jul.", "July").replace("Sep.", "Sept.")
    return f"{fmt(a)} – {fmt(b)}" if a.month != b.month else f"{fmt(a)} – {b.day}"


# Matthew's own lead feature (Dec 6 2026: "I will write"), kept apart from the issue file so the weekly run never
# writes or edits it: data/bigbrick/feature/NNN.json shows with issue NNN, in his words, as he files it.
#   {"kicker", "title", "deck", "byline" (default Matthew Hagan), "body": [paragraphs],
#    "images": [{"file" (in templates/static/bigbrick/), "caption", "credit"}],
#    "table": "attendance-2025-26"}   # optional agate table from data/bigbrick/tables/<name>.csv
TABLES = {"attendance-2025-26": {"title": "The Gate", "sub": "Average home attendance, 2025-26, all 286 of our schools",
                                 "source": "ESPN game records, completed home games with a reported crowd. Neutral sites left out."}}


def feature(no: int, root: Path = DIR) -> dict[str, Any] | None:
    f = root / "feature" / f"{int(no):03d}.json"
    if not f.exists():
        return None
    b = json.loads(f.read_text())
    from .weekly import _inline
    import re

    def para(t: str) -> str:  # **bold**, *italic*, [words](site-relative link) for team pages and stories, [words](https://...) outside
        h = _inline(t)
        h = re.sub(r"\[([^\]]+)\]\((https://[A-Za-z0-9/._~#%-]+)\)",
                   r'<a href="\2" target="_blank" rel="noopener">\1</a>', h)  # outside links (videos) open in a new tab
        return re.sub(r"\[([^\]]+)\]\(([a-z0-9][a-z0-9/._#-]*)\)", r'<a href="\2">\1</a>', h)
    out = {"kicker": b.get("kicker", "The feature"), "title": b.get("title", ""), "deck": b.get("deck", ""), "id": slug(b.get("title", "")),
           "byline": b.get("byline") or "Matthew Hagan", "paras": [para(x) for x in b.get("body") or []],
           "images": [{"src": f"static/bigbrick/{i['file']}", "caption": i.get("caption", ""), "credit": i.get("credit", "")}
                      for i in b.get("images") or [] if i.get("file")], "table": None, "tease": None}
    try:  # Matthew, Dec 6 2026: his picture runs with a feature or column under his byline (masthead staff photo)
        mh = json.loads((SHARED_DIR / "masthead.json").read_text())
        out["by_photo"] = next((f"static/{p['photo'].removeprefix('static/')}" for p in mh.get("staff") or []
                                if p.get("name") == out["byline"] and p.get("photo")), "")
        out["by_title"] = next((p.get("title", "") for p in mh.get("staff") or [] if p.get("name") == out["byline"]), "")
    except (OSError, ValueError):
        out["by_photo"] = out["by_title"] = ""
    t = b.get("tease")
    if t:  # a teaser for a story to come, set under the feature
        out["tease"] = {"kicker": t.get("kicker", "Coming next"), "title": t.get("title", ""), "text": para(t.get("text", "")),
                        "href": t.get("href") or "index.html", "credit": t.get("credit", ""),
                        "images": [{"src": f"static/bigbrick/{i['file']}", "caption": i.get("caption", "")} for i in t.get("images") or [] if i.get("file")]}
    name = b.get("table")
    if name and name in TABLES and (root / "tables" / f"{name}.csv").exists():
        import csv
        with open(root / "tables" / f"{name}.csv", newline="") as fh:
            rows = [r for r in csv.DictReader(fh)]
        out["table"] = {**TABLES[name], "rows": [{"rank": r["rank"], "school": r["school"], "conf": r["conference"],
                                                   "avg": f"{int(r['avg_home_attendance']):,}" if r.get("avg_home_attendance") else "n/a",
                                                   "href": r.get("team_page", "").replace("https://hardwoodbricks.com/", "")} for r in rows]}
    return out


def published(root: Path = DIR, today: date | None = None) -> list[dict[str, Any]]:
    """Every issue whose date (or preview day) has come, oldest first. Each keeps a page of its own forever,
    bigbrick-N.html, so a story sent this week still opens the same issue next month (Dec 7 2026)."""
    if today is None:
        from .schedule_view import ET
        today = datetime.now(timezone.utc).astimezone(ET).date()
    out = []
    for f in issues(root):
        d = json.loads(f.read_text())
        if date.fromisoformat(d["date"]) <= today:
            out.append(d)
        elif d.get("preview_from") and date.fromisoformat(d["preview_from"]) <= today:
            out.append({**d, "preview": True})
    return out


def permalink(no: int) -> str:
    return f"bigbrick-{int(no)}.html"


def slug(s: str) -> str:
    import re
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:60] or "feature"


def page_context(site_root: Path, issue: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """An issue (the newest by default) with its links resolved, plus today's standings."""
    from .leagues import ALL
    issue = issue or latest()
    if not issue:
        return None
    for part in [issue.get("cover") or {}, *issue.get("upsets", []), *issue.get("comebacks", [])]:
        part["href"] = _game_href(site_root, part.get("game_id", ""))
    d = date.fromisoformat(issue["date"])
    img = (issue.get("cover") or {}).get("image") or {}
    if img.get("file"):
        issue["cover"]["img"] = {"src": f"static/bigbrick/{img['file']}", "caption": img.get("caption", ""), "credit": img.get("credit", "")}
    return {"issue": issue, "awards": awards_box(d), "no": int(issue["issue"]), "volume": 1, "dated": d.strftime("%A, %B %-d, %Y"), "preview": bool(issue.get("preview")),
            "week_label": _dates(issue["week"]), "tables": standings(list(ALL.values()), site_root), "fonts": FONTS,
            "feature": feature(int(issue["issue"])), "permalink": permalink(issue["issue"])}


def awards_box(day: date, root: Path | None = None) -> dict[str, Any] | None:
    """The Mid-Nationals as they stood the morning the issue came out: the newest awards snapshot on or before
    the issue's date, so an old issue keeps its own box. Top five players, top three coaches."""
    root = root or SHARED_DIR / "awards"
    best = None
    for f in root.glob("2*.json") if root.exists() else []:
        try:
            d = date.fromisoformat(f.stem)
        except ValueError:
            continue
        if d <= day and (best is None or d > best[0]):
            best = (d, f)
    if not best:
        return None
    a = json.loads(best[1].read_text())

    def move(r: dict[str, Any], key: str = "rank") -> str:
        was = r.get("rank_last_week")
        if not was:
            return "new"
        n = was - r[key]
        return "–" if n == 0 else (f"▲{n}" if n > 0 else f"▼{-n}")
    poy = [{"rank": p["rank"], "name": p["name"], "team": p["team"], "conf": p["conf"], "href": p["href"], "team_href": p["team_href"],
            "line": f"{p['ppg']:.1f} pts · {p['rpg']:.1f} reb · {p['apg']:.1f} ast", "move": move(p)} for p in (a.get("poy") or [])[:5]]
    coy = [{"rank": c["ballot_rank"], "coach": c["coach"], "team": c["team"], "conf": c["conf"], "href": c["href"], "record": c["record"],
            "climb": f"{c['start_rank']} → {c['rank']}", "move": move(c, "ballot_rank")} for c in (a.get("coy") or [])[:3]]
    return {"through": a.get("through", ""), "poy": poy, "coy": coy} if poy else None


def cover(issue: dict[str, Any] | None) -> dict[str, Any] | None:
    """What the newsstand needs: the cover line and the week."""
    if not issue:
        return None
    f = feature(int(issue["issue"]))
    return {"headline": (f or {}).get("title") or (issue.get("cover") or {}).get("headline", ""), "week": _dates(issue["week"]),
            "no": int(issue["issue"]), "preview": bool(issue.get("preview")), "date": issue["date"],
            "dek": (f or {}).get("deck") or (issue.get("cover") or {}).get("deck", ""),
            "photo": next((i["src"] for i in ((f or {}).get("tease") or {}).get("images") or [] if i.get("src")),
                          next((i["src"] for i in (f or {}).get("images") or []),
                               f"static/bigbrick/{img}" if (img := ((issue.get("cover") or {}).get("image") or {}).get("file")) else ""))}


def issue_card(path: Path, ctx: dict[str, Any]) -> None:
    """1200x630 link preview for an issue, set like the issue: a cream sheet on brick, the nameplate in a fat Didone,
    a double rule, then the lead (his feature when there is one, else the cover story) and its deck."""
    from PIL import Image, ImageDraw
    from . import site_chrome as sc
    W, H, m = 1200, 630, 26
    img = Image.new("RGB", (W, H), sc.MORTAR)
    d = ImageDraw.Draw(img)
    sc._bricks(d, 0, 0, W, H, brick=60, course=22, gap=3)
    paper, ink, ink2, brick, blue = "#f7eee0", "#241812", "#4e3d33", "#7a3a26", "#23508f"
    d.rectangle([m, m, W - m, H - m], fill=paper)
    x0, x1 = m + 48, W - m - 48
    fd = sc.FONT_DIR

    def face(name: str, size: int):
        from PIL import ImageFont
        try:
            return ImageFont.truetype(str(fd / name), size)
        except OSError:
            return sc._font(size)
    top = face("SofiaSansExtraCondensed-SemiBold.ttf", 26)
    no = f"VOL. {ctx.get('volume', 1)} · NO. {ctx['no']}"
    sc._spaced(d, (x0, m + 30), no, top, "#85705f", 0.16)
    right = (ctx.get("dated") or "").upper()
    sc._spaced(d, (x1 - sc._spaced_len(d, right, top, 0.16), m + 30), right, top, "#85705f", 0.16)
    plate = face("AbrilFatface-Regular.ttf", 92)
    words = [("The ", brick), ("Big ", ink), ("Brick", brick)]
    tw = sum(d.textlength(w, font=plate) for w, _ in words)
    x = (W - tw) / 2
    for w, c in words:
        d.text((x, m + 58), w, font=plate, fill=c)
        x += d.textlength(w, font=plate)
    y = m + 178
    d.rectangle([x0, y, x1, y + 6], fill=ink)
    d.rectangle([x0, y + 11, x1, y + 12], fill=ink)
    f = ctx.get("feature") or {}
    c = (ctx.get("issue") or {}).get("cover") or {}
    kicker = (f.get("kicker") or c.get("kicker") or "This week").upper()
    head = f.get("title") or c.get("headline") or ""
    deck = f.get("deck") or c.get("deck") or ""
    y += 40
    sc._spaced(d, (x0, y), kicker, face("SofiaSansExtraCondensed-SemiBold.ttf", 28), blue, 0.18)
    y += 42
    hf = sc._fit(d, head, x1 - x0, 96, face="serif")
    hf = face("AbrilFatface-Regular.ttf", hf.size)
    while d.textlength(head, font=hf) > x1 - x0 and hf.size > 40:
        hf = face("AbrilFatface-Regular.ttf", hf.size - 4)
    d.text((x0 - 3, y), head, font=hf, fill=ink)
    y += int(hf.size * 1.28) + 6
    df = face("OldStandard-Italic.ttf", 34)
    for line in sc._wrap(d, deck, df, x1 - x0)[:2]:
        d.text((x0, y), line, font=df, fill=ink2)
        y += 44
    foot = f"BY {f['byline'].upper()}  ·  " if f.get("byline") else ""
    foot += f"ALL 27 CONFERENCES  ·  {sc.SITE_URL.split('//', 1)[-1].rstrip('/').upper()}"
    ff = face("SofiaSansExtraCondensed-SemiBold.ttf", 24)
    sc._spaced(d, (x0, H - m - 52), foot, ff, "#85705f", 0.14)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


LEAD_DAYS = 1  # a new issue leads the front page from its preview through the day after its date


def front_lead(c: dict[str, Any] | None, today: date) -> dict[str, Any] | None:
    """The front page's big picture while the issue is new: preview day, issue day and the day after."""
    if not c or today > date.fromisoformat(c["date"]) + timedelta(days=LEAD_DAYS):
        return None
    return {"title": c["headline"], "href": "bigbrick.html", "photo": c["photo"], "dek": c["dek"]}


# ---------------------------------------------------------------- the facts sheet (weekly)


def _week(day: date) -> tuple[date, date]:
    """Sunday to Saturday, ending on the Saturday on or before `day`."""
    end = day - timedelta(days=(day.weekday() - 5) % 7)
    return end - timedelta(days=6), end


def _results(start: date, end: date) -> list[dict[str, Any]]:
    from .leagues import ALL
    from .schedule_view import ET

    seen, out = set(), []
    files = [SHARED_DIR / "schedule.json", *sorted((SHARED_DIR / "leagues").glob("*/schedule.json"))]
    for f in files:
        for g in json.loads(f.read_text()).get("games", []):
            if not g.get("completed") or g["game_id"] in seen or g["home"].get("score") is None:
                continue
            d = datetime.fromisoformat(g["date"].replace("Z", "+00:00")).astimezone(ET).date()
            if start <= d <= end:
                seen.add(g["game_id"])
                out.append({**g, "day_et": d.isoformat()})
    return out


def _comeback(events: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The winner's biggest deficit at any point, and its lowest win probability (ESPN's, when the book has it)."""
    if not events:
        return None
    fh, fa = events[-1]["h"], events[-1]["a"]
    if fh == fa:
        return None
    home = fh > fa
    worst, at, low = 0, None, None
    for e in events:
        d = (e["a"] - e["h"]) if home else (e["h"] - e["a"])
        if d > worst:
            worst, at = d, e
        wp = e.get("wb")
        if wp is not None and 0 <= wp <= 1000:
            p = wp if home else 1000 - wp
            low = p if low is None else min(low, p)
    if not at:
        return None
    from .clutch import period_end
    return {"deficit": worst, "score_then": [at["h"], at["a"]], "half": at["per"], "secs_left_in_period": int(round(max(0.0, period_end(at["per"]) - at["t"]))),
            "winner_low_win_prob_pct": round(low / 10, 1) if low is not None else None}


def brief(day: date | None = None) -> dict[str, Any]:
    from . import atlarge as A
    from . import book, polls as P
    from .leagues import ALL

    day = day or datetime.now(timezone.utc).date()
    start, end = _week(day)
    rt = A.load_ratings(SHARED_DIR) or {"teams": [], "hca": 0}
    by_id = {t["id"]: t for t in rt["teams"]}
    ours = {t.espn_id: (t, lg) for lg in ALL.values() for t in lg.teams}
    snap = P.load(SHARED_DIR / "rankings" / "polls.json")
    ap = P.ranks(snap, "ap")

    def side(s: dict[str, Any]) -> dict[str, Any]:
        r = by_id.get(s.get("espn_id")) or {}
        t, lg = ours.get(s.get("espn_id"), (None, None))
        return {"team": t.short if t else s.get("name"), "ours": bool(t), "conf": lg.short if lg else None,
                "score": s.get("score"), "rank_di": r.get("rk_poll") or r.get("rk_adj_em"), "adj_em": r.get("adj_em"),
                "ap": (ap.get(t.key) or {}).get("rank") if t else None}

    # The book's play-by-play, for comebacks
    events: dict[str, list[dict[str, Any]]] = {}
    gd = book.games_dir(2027)
    d = start - timedelta(days=1)
    while d <= end + timedelta(days=1):
        p = gd / f"{d.isoformat()}.json.gz"
        if p.exists():
            for gid, g in book.read_gz(p).items():
                events[gid] = [{"t": e[0], "per": e[1], "h": e[2], "a": e[3], "wb": e[6]} for e in g.get("e") or []]
        d += timedelta(days=1)

    games = []
    for g in _results(start, end):
        h, a = side(g["home"]), side(g["away"])
        exp = None
        if h["adj_em"] is not None and a["adj_em"] is not None:
            exp = round((h["adj_em"] - a["adj_em"]) * 0.68 + (0 if g.get("neutral_site") else rt.get("hca", 0)), 1)
        home_won = g["home"]["score"] > g["away"]["score"]
        row = {"game_id": g["game_id"], "day_et": g["day_et"], "home": h, "away": a, "neutral": bool(g.get("neutral_site")),
               "venue": g.get("venue"), "city": ", ".join(x for x in (g.get("venue_city"), g.get("venue_state")) if x),
               "conference_game": bool(g.get("conference_game")), "detail": g.get("detail"),
               "model_home_margin": exp, "winner": "home" if home_won else "away"}
        if exp is not None:
            row["upset_by"] = round(-exp if home_won else exp, 1)  # points the winner was expected to lose by
        cb = _comeback(events.get(g["game_id"], []))
        if cb:
            row["comeback"] = cb
        games.append(row)

    upsets = sorted((g for g in games if (g.get("upset_by") or 0) > 0), key=lambda g: -g["upset_by"])[:20]
    comebacks = sorted((g for g in games if g.get("comeback") and g["comeback"]["deficit"] >= 8), key=lambda g: -g["comeback"]["deficit"])[:20]
    contenders = sorted(({"team": t.short, "conf": lg.short, "rank_di": (by_id.get(t.espn_id) or {}).get("rk_poll") or (by_id.get(t.espn_id) or {}).get("rk_adj_em"),
                          "ap": (ap.get(t.key) or {}).get("rank"), "games": (by_id.get(t.espn_id) or {}).get("games")}
                         for t, lg in ours.values() if by_id.get(t.espn_id)), key=lambda r: r["rank_di"] or 999)[:30]
    for c in contenders:
        c["week"] = []
        for g in games:
            if c["team"] not in (g["home"]["team"], g["away"]["team"]):
                continue
            me, op = ("home", "away") if g["home"]["team"] == c["team"] else ("away", "home")
            c["week"].append(f"{'W' if g['winner'] == me else 'L'} {g[me]['score']}-{g[op]['score']} {'vs' if me == 'home' else 'at'} {g[op]['team']}")
    return {"week": [start.isoformat(), end.isoformat()], "built_utc": datetime.now(timezone.utc).isoformat(timespec="minutes"),
            "ratings_as_of": rt.get("as_of"), "games": len(games), "upsets": upsets, "comebacks": comebacks,
            "at_large_contenders_top30_of_ours": contenders,
            "note": "upset_by = how many points our rating expected the winner to lose by (rating gap x 0.68 + home court). "
                    "Comebacks need the book's play-by-play; games it lacks are missing. Check any line against the ratings before using it."}


# ---------------------------------------------------------------- the brick print


def brick_svg(seed: int = 1927, width: int = 480, course: int = 20, rows: int = 12) -> str:
    """The backdrop: an irregular running bond in creamy red-browns. Each course has its own brick lengths and
    its own offset, and wraps at the tile edge so the joints never line up into a seam. Written once to
    templates/static/bigbrick/brick.svg (python -m mac.bigbrick svg)."""
    import random
    rnd = random.Random(seed)
    fills = ("#b97c63", "#b3765d", "#bf866b", "#ad735b", "#bb8166", "#b57a60", "#c38c71", "#b0775f", "#b77d62", "#a96f58")
    mortar, gap = "#e3cdb4", 2.5
    h = course * rows
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{h}" viewBox="0 0 {width} {h}">',
           f'<rect width="{width}" height="{h}" fill="{mortar}"/>']
    for r in range(rows):
        widths, total = [], 0
        while total < width:
            w = rnd.choice((42, 50, 56, 60, 64, 68, 72, 78, 86, 94))
            if width - total - w < 36 and width - total - w != 0:
                w = width - total
            widths.append(w)
            total += w
        x = rnd.randint(0, 70)
        for w in widths:
            fill, y = rnd.choice(fills), r * course + rnd.choice((0, 0, .5, 1))
            hh = course - gap - rnd.choice((0, 0, .5, 1))
            for bx in (x % width, x % width - width):
                if bx + w > 0 and bx < width:
                    out.append(f'<rect x="{bx:g}" y="{y:g}" width="{w - gap:g}" height="{hh:g}" rx="1.5" fill="{fill}"/>')
            x += w
    out.append("</svg>")
    return "".join(out)


def write_svg(root: Path | None = None) -> Path:
    from .config import TEMPLATES_DIR
    d = root or (TEMPLATES_DIR / "static" / "bigbrick")
    d.mkdir(parents=True, exist_ok=True)
    p = d / "brick.svg"
    p.write_text(brick_svg())
    (d / "lines.svg").write_text(lines_svg())
    return p


def lines_svg(opacity: float = 0.11) -> str:
    """The same brick lay as brick.svg, drawn as faint mortar lines for behind the text (Matthew, Dec 6: option B)."""
    import re
    s = brick_svg()
    head = re.match(r"<svg[^>]*>", s).group(0)
    rects = re.findall(r'<rect x="[^"]+" y="[^"]+" width="[^"]+" height="[^"]+" rx="[^"]+" fill="[^"]+"/>', s)
    body = "".join(re.sub(r'fill="[^"]+"', 'fill="none"', r) for r in rects)
    return f'{head}<g stroke="#7a3a26" stroke-opacity="{opacity}" stroke-width="1">{body}</g></svg>'


def due(today: date | None = None, root: Path = DIR) -> dict[str, Any]:
    """What the Monday run should write: the next issue number, its date (today, Eastern) and the Sunday-Saturday
    week it covers. `written` is true when an issue for that week already exists, so a rerun does nothing."""
    if today is None:
        from .schedule_view import ET
        today = datetime.now(timezone.utc).astimezone(ET).date()
    start, end = _week(today)
    have = [json.loads(f.read_text()) for f in issues(root)]
    done = any((h.get("week") or [None])[0] == start.isoformat() for h in have)
    no = max((int(h["issue"]) for h in have), default=0) + (0 if done else 1)
    return {"issue": no, "file": f"data/bigbrick/{no:03d}.json", "date": today.isoformat(), "week": [start.isoformat(), end.isoformat()],
            "written": done, "feature_from_matthew": (root / "feature" / f"{no:03d}.json").exists()}


def main() -> None:
    args = sys.argv[1:]
    if args and args[0] == "due":
        day = date.fromisoformat(args[1]) if len(args) > 1 else None
        print(json.dumps(due(day), indent=1))
    elif args and args[0] == "brief":
        day = date.fromisoformat(args[1]) if len(args) > 1 else None
        json.dump(brief(day), sys.stdout, indent=1, default=str)
        print()
    elif args and args[0] == "svg":
        print(write_svg())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
