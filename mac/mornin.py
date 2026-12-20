"""Mid-Major Mid-Mornin': the daily email. Three Plays on top, then the morning's four BricksIt Weekly
papers boiled down to a few bites each.

Matthew, Dec 11 2026: "The daily newsletter is now going to have the 4 BricksIt weeklies condensed and jammed
into that great newsletter format beneath the 3 picks of the day ... make it awesome for newslettering and
engagement, retention, and fun sauce."

Look follows the Dec 4 Mid-Major Mid-Mornin' mock (project files newsletter/mock/): paper, brick and walnut,
Zilla Slab + Sofia Sans with Georgia/Arial fallback, 600px table layout, inline styles only (Gmail).

Every fact comes from mac.plays (the card) or the BricksIt issue files (data/weekly/<key>/NNN.json),
which the 5:45 AM run already checked. Nothing is written here that those files don't say.

  python -m mac.mornin [--day YYYY-MM-DD] [--at HH:MM] [--out DIR]   # writes <day>.html/.txt/.json
"""
from __future__ import annotations

import argparse
import html
import json
import re
from datetime import date as Date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any

from . import plays, tops, weekly
from .leagues import ALL, ROOT

ET = tops.ET
SITE = "https://hardwoodbricks.com"
FIRST_SEND = Date(2026, 12, 9)  # first Three Plays email; the ledger counts from here
NAME = "Mid-Major Mid-Mornin'"
# On the site (Matthew, Dec 11 2026): "as a story, should own our site from press until 7:30. Living as a posted
# article, links and all, it will be catalogued daily too." Press = the 7:52 AM ET send; 7:30 PM ET it steps aside.
PRESS, LEAD_UNTIL = time(7, 52), time(19, 30)
WEB_FIRST = Date(2026, 12, 11)  # first issue in this format; the catalogue starts here
ISSUES = ROOT / "data" / "morning" / "issues"
PRESS_ON = True  # tests switch the daily freeze off

BRICK, WALNUT, PAPER, INK, INK2, RULE = "#8c2311", "#33200f", "#f4efe4", "#1a1410", "#6b5d50", "#d9cfbd"
SERIF = "'Zilla Slab',Georgia,'Times New Roman',serif"
SANS = "'Sofia Sans',Arial,Helvetica,sans-serif"

# House P.S. lines, one a day in turn. Matthew's own from the Dec 4 mock comes first.
PS = [
    "If you're gonna be mid, be the best. Forward this to the one friend who still thinks the Horizon League is a cruise line.",
    "Got a better play than ours? Hit reply. We read every one, and we keep receipts.",
    "Forward this to the friend who bets every over. They need supervision, and we need readers.",
    "The Summit League has a team called the Mastodons. Plan your day accordingly.",
    "Somewhere tonight a 2-9 team covers by 20 and nobody is watching. We will be.",
    "Reply with your favorite gym under 5,000 seats. We're keeping a list.",
]

EARS = [("Weather: mid.", "Price: free. Worth it."), ("Forecast: chalk, then chaos.", "Price: still free."),
        ("Weather: gym-warm.", "Price: one forward."), ("Outlook: road dogs.", "Price: free. Worth it.")]


# ---------------------------------------------------------------- data


def _shorts() -> dict[str, str]:
    out = {}
    for lg in ALL.values():
        for t in lg.teams:
            if t.espn_id and t.short:
                out[t.name] = t.short
    return out


def shorten(text: str, names: dict[str, str]) -> str:
    for full in sorted(names, key=len, reverse=True):
        if full in text:
            text = text.replace(full, names[full])
    return text


def papers(day: Date) -> list[dict[str, Any]]:
    """The morning's BricksIt issues, condensed. An issue counts if it is dated today or yesterday."""
    out = []
    for key in weekly.due(day):
        files = weekly.issues(key)
        if not files:
            continue
        iss = json.loads(files[-1].read_text())
        if iss.get("date") not in (day.isoformat(), (day - timedelta(days=1)).isoformat()):
            continue
        lg = ALL[key]
        pp = weekly.paper(key) or {}
        notes = iss.get("notes") or []
        circle = next((n for n in notes if n["headline"].lower().startswith("circle it")), None)
        bites = [n for n in notes if n is not circle][:2]
        out.append({
            "key": key, "short": lg.short, "paper": pp.get("plain") or f"{lg.short} {weekly.NAME}",
            "accent": pp.get("accent") or BRICK, "edition": iss["edition"],
            "href": f"{SITE}/{lg.path}weekly/{files[-1].stem}.html",
            "kicker": iss["lead"].get("kicker", ""), "headline": iss["lead"]["headline"], "deck": iss["lead"].get("deck", ""),
            "bites": [{"headline": n["headline"], "body": first_sentence(n["body"])} for n in bites],
            "circle": circle and {"headline": circle["headline"].split(":", 1)[-1].strip(), "body": first_sentence(circle["body"], 2)},
        })
    return out


ABBR = {"Dec.", "Jan.", "Feb.", "Mar.", "Nov.", "St.", "vs.", "Mt.", "Jr.", "Sr.", "No.", "a.m.", "p.m.", "U.S."}


def first_sentence(text: str, n: int = 1) -> str:
    """The first n sentences. Splits after . ? ! before a capital, but not after an abbreviation like Dec. or St."""
    words, out, count = text.strip().split(" "), [], 0
    for i, w in enumerate(words):
        out.append(w)
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if (w.endswith((".", "?", "!", '."', '?"')) and w not in ABBR and not w.endswith(("p.m.", "a.m."))
                and (not nxt or nxt[:1].isupper() or nxt[:1].isdigit() or nxt[:1] == "*")):
            count += 1
            if count == n:
                break
    return " ".join(out)


def pressed_card(day: Date) -> dict[str, Any] | None:
    """The card the site froze for that morning, if it has gone to press."""
    f = ISSUES / f"{day.isoformat()}.json"
    try:
        return json.loads(f.read_text())["card"] if f.exists() else None
    except (ValueError, KeyError):
        return None


def _printed(day: Date) -> dict[str, Any]:
    """The card readers saw that morning: the pressed one, else a rebuild by the same rules. One card a day,
    so the site, the email and the record all grade the same three plays (Matthew, Dec 18 2026)."""
    c = pressed_card(day)
    if c is None:
        return plays.card(day.isoformat(), plays.send_time(day.isoformat()), replay=True)
    for p in c["plays"]:  # grade afresh
        p.pop("result", None)
        p.pop("final", None)
    return c


def ledger(day: Date, scores: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Every graded play since the first send, rebuilt from the same rules as each morning's card."""
    out, d = [], FIRST_SEND
    while d < day:
        out += plays.grade(_printed(d), scores)["plays"]
        d += timedelta(days=1)
    return out


def _count_word(n: int) -> str:
    """The papers headline counts what is actually in the issue (Sunday's rotation has three)."""
    return {1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five"}.get(n, str(n))


def press_time(day: Date) -> datetime:
    return datetime.combine(day, PRESS, ET).astimezone(timezone.utc)


COLUMN = ("column", "top", "lead", "yes", "true")


def top_notes(day: Date, now: datetime) -> list[dict[str, Any]]:
    """Matthew's own copy and Fieldhouse Notes go at the top (Matthew, Dec 11 2026). Everything published since the
    last press counts. A dispatch marked `mornin: column` (the desk's "Mid-Mornin' column" box) runs in full;
    the rest run as a bite with a link."""
    from . import notes
    if not notes.NOTES_DIR.exists():
        return []
    start, out = press_time(day - timedelta(days=1)), []
    for path in notes.NOTES_DIR.glob("*.md"):
        if path.name.lower() == "readme.md":
            continue
        meta, body = notes.parse(path.read_text(encoding="utf-8"))
        if meta.get("draft", "").lower() in ("true", "yes", "1") or not body.strip():
            continue
        if (meta.get("kind") or "").strip().lower() == "wire":
            continue  # wire stories (AAO) have their own pages; the top of the issue is Matthew's copy and notes
        try:
            pub = datetime.fromisoformat(notes._published(meta, path.stem))
        except ValueError:
            continue
        if not start < pub <= now:
            continue
        lg = ALL.get((meta.get("league") or "mac").lower())
        if lg is None:
            continue
        unlinked = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", body)  # keep link words, drop any target (site-relative too)
        plain = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", unlinked)).strip()
        column = (meta.get("mornin") or "").strip().lower() in COLUMN
        out.append({"title": meta.get("title") or "From the fieldhouse", "author": notes.byline_of(meta),
                    "league": "" if notes.unfiled(meta) else lg.short, "column": column,
                    "href": f"{SITE}/{lg.path}{notes.href_of(meta, path.stem)}", "published": pub.isoformat(),
                    "bite": first_sentence(plain, 2), "html": notes.render_markdown(body) if column else "",
                    "text": plain if column else ""})
    out.sort(key=lambda n: (not n["column"], n["published"]))
    return out


SPOTIFY = "https://open.spotify.com/show/6BaVf8OcQ7o9DolUwjXzFG"  # same show link as mac/lockcall.py
POD_PAGE = f"{SITE}/tops.html"


def pod(day: Date) -> dict[str, Any] | None:
    """The newest daily show on or before this issue's day (data/podcast/episodes.json). The email goes out a little
    before the day's show at 8 AM, so most mornings this is yesterday's and the copy says when today's lands."""
    try:
        eps = json.loads((ROOT / "data" / "podcast" / "episodes.json").read_text())
    except (OSError, ValueError):
        return None
    eps = [x for x in eps if not x.get("pilot") and x.get("date", "9999") <= day.isoformat()]
    if not eps:
        return None
    ep = max(eps, key=lambda x: (x["date"], x.get("published", "")))
    m, sec = divmod(int(ep.get("seconds") or 0), 60)
    return {"title": ep["title"], "blurb": ep.get("blurb", ""), "length": f"{m}:{sec:02d}", "today": ep["date"] == day.isoformat(),
            "audio": f"{SITE}/{ep['audio']}", "page": POD_PAGE, "spotify": SPOTIFY}


def build_data(day: str, now: datetime) -> dict[str, Any]:
    d0 = Date.fromisoformat(day)
    scores = tops.final_scores()
    card = (pressed_card(d0) if now > press_time(d0) else None) or plays.card(day, now)
    y = plays.grade(_printed(d0 - timedelta(days=1)), scores)
    led = ledger(d0, scores)
    names = _shorts()
    for p in card["plays"] + y["plays"]:
        p["short_label"] = shorten(p["label"], names)
        p["short_matchup"] = shorten(p["matchup"], names)
    return {"day": day, "card": card, "yesterday": y, "ledger": led, "papers": papers(d0),
            "issue_no": (d0 - FIRST_SEND).days + 1, "top": top_notes(d0, now), "pod": pod(d0)}


# ---------------------------------------------------------------- copy


def _w(plays_: list[dict[str, Any]]) -> tuple[int, int]:
    return (sum(p.get("result") == "win" for p in plays_), sum(p.get("result") == "loss" for p in plays_))


def yesterday_say(y: dict[str, Any]) -> str:
    w, l = _w(y["plays"])
    if w + l == 0:
        return "No card yesterday. Rested and ready."
    if l == 0:
        return "Clean sweep. Don't get used to it."
    if w == 0:
        return "Swept. The books send their regards."
    return "Split the difference. Very on brand." if w < l else "Winning morning. Act normal."


def final_say(p: dict[str, Any]) -> str:
    """The final from the pick's side: "won 63-60" for a side, "total 154" for a total."""
    a, h = (float(x) for x in p["final"].split("-"))
    if p["kind"] == "total":
        return f"total {a + h:g}"
    mine, theirs = (h, a) if p["side"] == "home" else (a, h)
    return f"{'won' if mine > theirs else 'lost' if mine < theirs else 'tied'} {mine:g}-{theirs:g}"


def numbers(data: dict[str, Any]) -> list[tuple[str, str]]:
    c, y, led = data["card"], data["yesterday"], data["ledger"]
    out = []
    w, l = _w(y["plays"])
    out.append((f"{w}-{l}" if w + l else "0-0", f"Yesterday's three. {yesterday_say(y)}"))
    lw, ll = _w(led)
    out.append((f"{lw}-{ll}" if lw + ll else "0-0", "Since the first send, Dec. 9. We print the losses too."))
    if c["plays"]:
        out.append((f"{c['plays'][0]['edge']:g}", "Points between our model and the best number on today's top play."))
    else:
        out.append((str(c["games"]), "Games on our board tonight. None worth your money."))
    return out


def _why(p: dict[str, Any]) -> str:
    if p["kind"] == "side":
        team = p["short_label"].rsplit(" ", 1)[0]
        m = p["model"]
        mine = f"{team} {tops._num(m)}" if m else "a pick'em"
        return f"Our model makes it {mine}. The best number out there is {tops._num(p['line'])}."
    return f"Our model's total is {p['model']:g}. The best {p['side']} number is {p['line']:g}."


def _md(text: str) -> str:
    return weekly._inline(text)


def _plain(text: str) -> str:
    return re.sub(r"\*+", "", text)


# ---------------------------------------------------------------- html


def _section(label: str, color: str = BRICK) -> str:
    return (f'<div style="font:700 11px/16px {SANS};letter-spacing:.16em;text-transform:uppercase;color:{color};'
            f'padding-bottom:8px">{html.escape(label)}</div>')


def _row(inner: str, pad: str = "22px 32px", top: str = f"1px solid {RULE}") -> str:
    return f'<tr><td style="padding:{pad};border-top:{top}">{inner}</td></tr>'


def html_body(data: dict[str, Any], plate_src: str | None = "cid:att0", web: bool = False) -> str:
    """The issue. web=True gives just the 600px table for the site's page, with <!--PLATE--> where the nameplate
    goes (the page's own moving one) and <!--SIGNUP--> in place of "hit reply"."""
    e = html.escape
    d0 = Date.fromisoformat(data["day"])
    c, y = data["card"], data["yesterday"]
    ear_l, ear_r = EARS[d0.toordinal() % len(EARS)]
    rows = []

    # nameplate: the moving GIF (tools/mornin_plate), sent inline as cid:att0; its first frame is the whole plate
    toc = " &middot; ".join(e(p["short"]) for p in data["papers"])
    plate = (f'<img src="{plate_src}" width="536" alt="Mid-Major Mid-Mornin. Keep it mid. Keep it real." '
             'style="display:block;width:100%;max-width:536px;height:auto;border:0">')
    if web:
        plate = "<!--PLATE-->"
    elif not plate_src:  # no GIF today: the still, text nameplate
        plate = (f'<div style="font:700 10px/14px {SANS};letter-spacing:.22em;color:{WALNUT}">HARDWOOD BRICKS PRESENTS</div>'
                 f'<div style="font:800 40px/44px {SERIF};color:{BRICK};padding-top:4px">Mid-Major <span style="color:{WALNUT}">Mid-Mornin\'</span></div>'
                 f'<div style="font:italic 400 14px/20px {SERIF};color:{BRICK};padding-bottom:8px">Keep it mid. Keep it real.</div>')
    rows.append(f"""<tr><td style="padding:14px 32px 0;text-align:center">
{plate}</td></tr>
<tr><td style="padding:6px 32px 0"><div style="border-bottom:1px solid {INK};padding:7px 0">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="120" style="font:italic 12px/15px {SERIF};color:#4f453d">{e(ear_l)}</td>
<td align="center" style="font:700 11px/15px {SANS};letter-spacing:.14em;text-transform:uppercase;color:{INK}">No. {data['issue_no']} &middot; {e(d0.strftime('%A, %B %-d, %Y'))}</td>
<td width="120" align="right" style="font:italic 12px/15px {SERIF};color:#4f453d">{e(ear_r)}</td></tr></table></div>
{f'<div style="font:12px/18px {SANS};color:{INK2};text-align:center;padding-top:8px">Inside: Three Plays &middot; {toc}</div>' if toc else ''}</td></tr>""")

    # Matthew's copy and Fieldhouse Notes lead the issue when there are any
    cols = [n for n in data.get("top", []) if n["column"]]
    bites = [n for n in data.get("top", []) if not n["column"]]
    for n in cols:
        rows.append(_row(_section("From the Editor") + f'<div style="font:800 28px/32px {SERIF};color:{INK}">'
                         f'<a href="{n["href"]}" style="color:{INK};text-decoration:none">{e(n["title"])}</a></div>'
                         + (f'<div style="font:700 11px/18px {SANS};letter-spacing:.14em;text-transform:uppercase;color:{WALNUT};padding-top:4px">'
                            f'By {e(n["author"])}</div>' if n["author"] else "")
                         + f'<div class="mm-col" style="font:17px/27px {SERIF};color:{INK};padding-top:6px">'
                         + n["html"].replace("<p>", '<p style="margin:0 0 14px">').replace("<a ", f'<a style="color:{BRICK}" ') + '</div>',
                         top=f"3px solid {INK}", pad="20px 32px"))
    if bites:
        items = "".join(
            f'<div style="padding-top:{0 if i == 0 else 12}px"><div style="font:700 11px/16px {SANS};letter-spacing:.14em;'
            f'text-transform:uppercase;color:{INK2}">{e(" · ".join(x for x in (n["league"], n["author"]) if x))}</div>'
            f'<div style="font:700 19px/24px {SERIF}"><a href="{n["href"]}" style="color:{INK};text-decoration:none">{e(n["title"])}</a></div>'
            f'<div style="font:15px/22px {SERIF};color:{INK};padding-top:2px">{e(n["bite"])} '
            f'<a href="{n["href"]}" style="font:700 13px {SANS};color:{BRICK}">Read the note &rarr;</a></div></div>'
            for i, n in enumerate(bites))
        rows.append(_row(_section("From the Fieldhouse") + items, top=f"{'1px solid ' + RULE if cols else '3px solid ' + INK}", pad="20px 32px"))

    # the numbers
    cells = []
    for i, (big, small) in enumerate(numbers(data)):
        border = "" if i == 0 else f"border-left:1px solid {RULE};"
        color = BRICK if i == 0 else INK
        cells.append(f'<td width="33%" valign="top" style="{border}padding:0 10px">'
                     f'<div style="font:800 34px/40px {SERIF};color:{color}">{e(big)}</div>'
                     f'<div style="font:13px/18px {SANS};color:{INK2}">{e(small)}</div></td>')
    rows.append(_row(_section("The Numbers", WALNUT) + '<table role="presentation" width="100%" cellpadding="0" '
                     f'cellspacing="0" style="margin-left:-10px"><tr>{"".join(cells)}</tr></table>', pad="22px 32px 20px",
                     top=f"3px solid {INK}" if data.get("top") else "0"))

    # three plays
    if not c["plays"]:
        body = f'<div style="font:17px/26px {SERIF};color:{INK}">Nothing on tonight\'s board clears the bar. The best bet is the one you don\'t make.</div>'
    else:
        items = []
        for i, p in enumerate(c["plays"], 1):
            sharp = plays._sharp(p)
            items.append(
                f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:{0 if i == 1 else 16}px"><tr>'
                f'<td width="40" valign="top" style="font:800 34px/34px {SERIF};color:{BRICK}">{i}</td><td valign="top">'
                f'<div style="font:700 21px/26px {SERIF};color:{INK}">{e(p["short_label"])} '
                f'<span style="font:600 14px {SANS};color:{WALNUT}">{e(plays._fmt_price(p["price"]))}</span></div>'
                f'<div style="font:700 12px/18px {SANS};letter-spacing:.08em;text-transform:uppercase;color:{BRICK}">Best book: {e(", ".join(p["books"]))}</div>'
                f'<div style="font:14px/20px {SANS};color:{INK2}">{e(p["short_matchup"])} &middot; {e(plays._tip_et(p["tip"]))}</div>'
                f'<div style="font:15px/22px {SERIF};color:{INK};padding-top:3px">{e(_why(p))} That\'s {p["edge"]:g} points of daylight.'
                + (f' <span style="color:{INK2}">{e(sharp.replace("Pinnacle (sharp reference):", "Pinnacle, the sharp book, has"))}.</span>' if sharp else "")
                + '</div></td></tr></table>')
        body = "".join(items)
    rows.append(_row(_section("Three Plays") + f'<div style="font:800 28px/32px {SERIF};color:{INK};padding-bottom:14px">'
                     f'The model\'s three biggest leans</div>' + body, top=f"3px solid {INK}"))

    # yesterday, in agate
    if y["plays"]:
        ag = []
        for p in y["plays"]:
            r = p.get("result")
            tag, col = {"win": ("WIN", "#2e6b3a"), "loss": ("LOSS", BRICK), "push": ("PUSH", INK2), "void": ("OFF", INK2)}.get(r or "", ("PENDING", INK2))
            fin = f' <span style="color:{INK2};font-weight:400">({e(final_say(p))})</span>' if p.get("final") else ""
            ag.append(f'<tr><td style="padding:6px 0;border-bottom:1px solid {RULE};font:600 14px/20px {SANS};color:{INK}">'
                      f'{e(p["short_label"])}{fin}</td><td align="right" style="padding:6px 0;border-bottom:1px solid {RULE};'
                      f'font:700 11px/20px {SANS};letter-spacing:.12em;color:{col}">{tag}</td></tr>')
        rows.append(_row(_section("Yesterday, in agate", WALNUT) + '<table role="presentation" width="100%" cellpadding="0" '
                         f'cellspacing="0">{"".join(ag)}</table>', pad="16px 32px 20px"))

    # the daily show
    pd = data.get("pod")
    if pd:
        when = "Today's show" if pd["today"] else "Latest show &middot; today's lands at 8 AM ET"
        rows.append(_row(
            _section("On the Air") + f'<div style="font:700 11px/16px {SANS};letter-spacing:.14em;text-transform:uppercase;color:{INK2}">'
            f'{when} &middot; {e(pd["length"])}</div>'
            f'<div style="font:800 24px/29px {SERIF};padding-top:2px"><a href="{pd["spotify"]}" style="color:{INK};text-decoration:none">{e(pd["title"])}</a></div>'
            f'<div style="font:15px/22px {SERIF};color:{INK};padding-top:4px">{e(pd["blurb"])}</div>'
            f'<div style="padding-top:10px;font:700 13px/18px {SANS}"><a href="{pd["spotify"]}" style="color:{BRICK}">Listen on Spotify &rarr;</a>'
            f' &nbsp;&middot;&nbsp; <a href="{pd["audio"]}" style="color:{BRICK}">Play it here</a>'
            f' &nbsp;&middot;&nbsp; <a href="{pd["page"]}" style="color:{BRICK}">The crew\'s page</a></div>',
            top=f"3px solid {INK}", pad="20px 32px"))

    # the papers
    if data["papers"]:
        rows.append(_row(_section("This Morning's Papers") + f'<div style="font:800 28px/32px {SERIF};color:{INK}">'
                         f'{_count_word(len(data["papers"]))} league{"" if len(data["papers"]) == 1 else "s"} before your second coffee</div><div style="font:14px/20px {SANS};color:{INK2};padding-top:4px">'
                         f'BricksIt Weekly drops conference papers every morning. Here are the bites. The full papers are a tap away.</div>',
                         top=f"3px solid {INK}", pad="22px 32px 6px"))
        for pp in data["papers"]:
            bites = "".join(
                f'<div style="font:14px/21px {SERIF};color:{INK};padding-top:6px"><b>{_md(b["headline"])}.</b> {_md(b["body"])}</div>'
                for b in pp["bites"])
            circle = (f'<div style="margin-top:10px;padding:8px 10px;background:#efe7d8;font:13px/19px {SANS};color:{INK}">'
                      f'<b style="color:{pp["accent"]};letter-spacing:.08em">CIRCLE IT</b> &nbsp;{_md(pp["circle"]["headline"])}. '
                      f'{_md(pp["circle"]["body"])}</div>') if pp["circle"] else ""
            rows.append(_row(
                f'<div style="border-left:4px solid {pp["accent"]};padding-left:14px">'
                f'<div style="font:700 11px/16px {SANS};letter-spacing:.14em;text-transform:uppercase;color:{pp["accent"]}">'
                f'{e(pp["paper"])} &middot; {e(pp["short"])}</div>'
                + (f'<div style="font:italic 14px/20px {SERIF};color:{INK2};padding-top:4px">{_md(pp["kicker"])}</div>' if pp["kicker"] else "")
                + f'<div style="font:700 20px/25px {SERIF};padding-top:2px"><a href="{pp["href"]}" style="color:{INK};text-decoration:none">{_md(pp["headline"])}</a></div>'
                f'<div style="font:15px/22px {SERIF};color:{INK};padding-top:6px">{_md(pp["deck"])}</div>{bites}{circle}'
                f'<div style="padding-top:10px;font:700 13px/18px {SANS}"><a href="{pp["href"]}" style="color:{pp["accent"]}">Read the full {e(re.sub(r"^The ", "", pp["paper"]))} &rarr;</a></div>'
                '</div>', pad="18px 32px"))

    # your call + sign-off (on the site, the sign-up takes this spot)
    if web:
        rows.append(_row("<!--SIGNUP-->", top=f"3px solid {INK}"))
    else:
        rows.append(_row(f'<div style="background:{WALNUT};padding:16px 18px;color:#fbf8f1">'
                         f'<div style="font:700 11px/16px {SANS};letter-spacing:.16em;color:#f0a37e">YOUR CALL</div>'
                         f'<div style="font:700 19px/25px {SERIF};padding-top:4px">Think our model is cooked? Hit reply with your own play.</div>'
                         f'<div style="font:14px/20px {SANS};color:#e9dccb;padding-top:4px">We read every one, and we keep score.</div></div>',
                         top=f"3px solid {INK}"))
    ps = PS[d0.toordinal() % len(PS)]
    rows.append(_row(f'<div style="font:italic 16px/22px {SERIF};color:{INK}">Keep it mid. Keep it real.</div>'
                     f'<div style="font:700 11px/18px {SANS};letter-spacing:.14em;color:{WALNUT}">HARDWOOD BRICKS STAFF</div>'
                     f'<div style="font:15px/22px {SERIF};color:{INK};padding-top:12px"><b>P.S.</b> {e(ps)}</div>', top="0", pad="4px 32px 22px"))
    rows.append(_row(f'<div style="font:12px/18px {SANS};color:{INK2};text-align:center">'
                     f'<b style="color:{BRICK}">Model leans, not locks.</b> Our model has never beaten the closing number over a full season. '
                     f'Lines as of {e(plays._asof(c))}, Ohio-legal books only; best book = best number, then best price. Odds move.<br>'
                     f'Picks are entertainment. 21+. Gambling problem? Call 1-800-GAMBLER.<br>'
                     f'<a href="{SITE}" style="color:{INK2}">hardwoodbricks.com</a></div>', top=f"3px double {WALNUT}", pad="16px 32px 26px"))

    if web:
        return (f'<table class="mm-issue" role="presentation" width="600" cellpadding="0" cellspacing="0" '
                f'style="width:600px;max-width:100%;margin:0 auto;background:{PAPER}">{"".join(rows)}</table>')
    return f"""<!DOCTYPE html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"></head>
<body style="margin:0;padding:0;background:{PAPER}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPER}"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:600px;max-width:600px;background:{PAPER}">
{''.join(rows)}
</table></td></tr></table></body></html>"""


# ---------------------------------------------------------------- text + subject


def text(data: dict[str, Any]) -> str:
    d0 = Date.fromisoformat(data["day"])
    c, y = data["card"], data["yesterday"]
    out = [f"{NAME.upper()} | No. {data['issue_no']} | {d0.strftime('%A, %B %-d, %Y')}", "Keep it mid. Keep it real.", ""]
    for n in data.get("top", []):
        if n["column"]:
            out += ["FROM THE EDITOR", n["title"].upper()] + ([f"By {n['author']}"] if n["author"] else []) + [n["text"], n["href"], ""]
        else:
            out += [f"FROM THE FIELDHOUSE: {n['title']}", n["bite"], n["href"], ""]
    out.append("THE NUMBERS")
    out += [f"  {big}  {small}" for big, small in numbers(data)]
    out += ["", "THREE PLAYS"]
    if not c["plays"]:
        out.append("Nothing on tonight's board clears the bar.")
    for i, p in enumerate(c["plays"], 1):
        out += [f"{i}. {p['short_label']} ({plays._fmt_price(p['price'])}) | Best book: {', '.join(p['books'])}",
                f"   {p['short_matchup']}, {plays._tip_et(p['tip'])}. {_why(p)}"]
    if y["plays"]:
        out += ["", "YESTERDAY: " + ", ".join(f"{p['short_label']} ({(p.get('result') or 'pending').upper()})" for p in y["plays"])]
    if data.get("pod"):
        pd = data["pod"]
        out += ["", "ON THE AIR: " + pd["title"] + f" ({pd['length']})" + ("" if pd["today"] else ". Today's show lands at 8 AM ET."),
                pd["blurb"], pd["spotify"]]
    for pp in data["papers"]:
        out += ["", f"{pp['paper'].upper()} ({pp['short']})", _plain(pp["headline"]), _plain(pp["deck"])]
        out += [f"- {_plain(b['headline'])}. {_plain(b['body'])}" for b in pp["bites"]]
        if pp["circle"]:
            out.append(f"Circle it: {_plain(pp['circle']['headline'])}. {_plain(pp['circle']['body'])}")
        out.append(pp["href"])
    out += ["", "YOUR CALL: think our model is cooked? Hit reply with your own play.", "",
            "Keep it mid. Keep it real.", "Hardwood Bricks staff", "", "P.S. " + PS[d0.toordinal() % len(PS)], "",
            "Model leans, not locks. Picks are entertainment. 21+. Gambling problem? Call 1-800-GAMBLER.", SITE]
    return "\n".join(out)


def subject(data: dict[str, Any]) -> str:
    c = data["card"]
    lead = c["plays"][0]["short_label"] if c["plays"] else "no play today"
    leagues = ", ".join(p["short"] for p in data["papers"])
    return f"Mid-Mornin': {lead}" + (f" + {leagues}" if leagues else "")


def ticker(data: dict[str, Any]) -> list[dict[str, str]]:
    """The band items for the moving nameplate: today's top play, yesterday, then each paper's kicker."""
    c, y = data["card"], data["yesterday"]
    out = []
    if c["plays"]:
        p = c["plays"][0]
        out.append({"k": "Top play", "v": f"{p['short_label']} · {p['books'][0]}"})
    else:
        out.append({"k": "Top play", "v": "None today. Pocket the money."})
    w, l = _w(y["plays"])
    if w + l:
        out.append({"k": "Yesterday", "v": f"{w}-{l}. " + yesterday_say(y).split(".")[0] + "."})
    for pp in data["papers"]:
        out.append({"k": pp["short"], "v": _plain(pp["kicker"] or pp["headline"])[:40]})
    return out


def make_plate(items: list[dict[str, str]], out: Path) -> bool:
    """Render the moving nameplate GIF with Playwright (tools/mornin_plate/plate.js). False if it can't."""
    import subprocess
    try:
        subprocess.run(["node", str(ROOT / "tools" / "mornin_plate" / "plate.js"), json.dumps(items), str(out)],
                       check=True, timeout=240, cwd=str(ROOT))
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"plate: failed ({exc})")
        return False
    return out.exists()


def build(day: str, now: datetime, out: Path, plate: bool = True) -> dict[str, Any]:
    data = build_data(day, now)
    out.mkdir(parents=True, exist_ok=True)
    gif = out / f"{day}-plate.gif"
    has_plate = plate and make_plate(ticker(data), gif)
    (out / f"{day}.html").write_text(html_body(data, "cid:att0" if has_plate else None))
    (out / f"{day}-preview.html").write_text(html_body(data, gif.name if has_plate else None))
    (out / f"{day}.txt").write_text(text(data))
    meta = {"subject": subject(data), "day": day, "games": data["card"]["games"],
            "plays": [p["short_label"] for p in data["card"]["plays"]], "papers": [p["key"] for p in data["papers"]],
            "plate": str(gif) if has_plate else None}
    (out / f"{day}.json").write_text(json.dumps(meta, indent=1))
    return meta



# ---------------------------------------------------------------- the site: a posted issue every morning


def issue_path(day: Date) -> Path:
    return ISSUES / f"{day.isoformat()}.json"


def press(now: datetime) -> list[Date]:
    """Freeze the morning's issue once press time passes (the site build calls this every run). Built for the
    press minute, so the page reads what the email said. Catches up to three missed mornings."""
    today, made = now.astimezone(ET).date(), []
    for k in range(3, -1, -1) if PRESS_ON else ():
        d = today - timedelta(days=k)
        if d < WEB_FIRST or now < press_time(d) or issue_path(d).exists():
            continue
        data = build_data(d.isoformat(), press_time(d))
        data["subject"], data["ticker"] = subject(data), ticker(data)
        ISSUES.mkdir(parents=True, exist_ok=True)
        issue_path(d).write_text(json.dumps(data, default=str))
        made.append(d)
    return made


def issues() -> list[dict[str, Any]]:
    """Every posted issue, newest first."""
    out = []
    for f in sorted(ISSUES.glob("*.json"), reverse=True) if ISSUES.exists() else []:
        try:
            out.append(json.loads(f.read_text()))
        except ValueError:
            continue
    return out


def web_headline(data: dict[str, Any]) -> tuple[str, str]:
    """The front page's headline and dek: his column if there is one, else the first paper's lead story."""
    c = data["card"]
    cols = [n for n in data.get("top", []) if n["column"]]
    play = ("Three plays: " + ", ".join(p["short_label"] for p in c["plays"]) + ".") if c["plays"] else "No play today."
    papers_ = [f"{p['paper']} ({p['short']})" for p in data["papers"]]
    if cols:
        return cols[0]["title"], f"{play} Plus this morning's papers: {', '.join(papers_)}." if papers_ else play
    if data["papers"]:
        n = len(data["papers"]) - 1
        words = ["", "one more paper", "two more papers", "three more papers", "four more papers"]
        extras = [x for x in ("three plays" if c["plays"] else "", words[n] if n < len(words) else f"{n} more papers") if x]
        return (_plain(data["papers"][0]["headline"]),
                _plain(data["papers"][0]["deck"]) + (f" Plus {' and '.join(extras)} in today's issue." if extras else ""))
    return "Three plays before your coffee", play


def leading(now: datetime) -> dict[str, Any] | None:
    """Today's issue while it owns the front page: press until 7:30 PM ET."""
    d = now.astimezone(ET).date()
    if not issue_path(d).exists() or not press_time(d) <= now < datetime.combine(d, LEAD_UNTIL, ET).astimezone(timezone.utc):
        return None
    return json.loads(issue_path(d).read_text())


PLATE_CSS = """
.mmn{position:relative;max-width:600px;margin:0 auto;text-align:center;background:#f4efe4;padding:12px 0 0;overflow:hidden;color:#33200f;container-type:inline-size}
.mmn-head{display:flex;align-items:center;justify-content:center;gap:16px}
.mmn-mid{min-width:0}
.mmn-side{display:none;flex:none;gap:6px;text-decoration:none}
.mmn-side img{display:block;width:54px;height:72px;object-fit:cover;border:3px solid #fbf8f1;outline:1px solid #33200f;box-shadow:0 2px 6px rgba(51,32,15,.25);
  filter:sepia(.18) saturate(.9);transition:transform .25s,filter .25s;animation:mmn-in .7s ease-out both}
.mmn-side.l img:nth-child(1){transform:rotate(-4deg)}.mmn-side.l img:nth-child(2){transform:rotate(2deg)}
.mmn-side.r img:nth-child(1){transform:rotate(-2deg)}.mmn-side.r img:nth-child(2){transform:rotate(4deg)}
.mmn-side.l img{animation-delay:.6s}.mmn-side.r img{animation-delay:.9s}
.mmn-side:hover img{filter:none;transform:rotate(0) scale(1.06)}
@keyframes mmn-in{from{opacity:0;translate:0 8px}to{opacity:1;translate:0 0}}
.mmn-pre{font:800 11px/14px 'Sofia Sans',Arial,sans-serif;letter-spacing:.32em}
.mmn-name{font:700 clamp(30px,8.4vw,50px)/1.12 'Zilla Slab',Georgia,serif;white-space:nowrap;letter-spacing:-.5px;margin-top:4px;
  animation:mmn-wipe 1.1s cubic-bezier(.2,.7,.2,1) both}
.mmn-name i{font-style:normal;color:#8c2311;background:linear-gradient(100deg,var(--c) 0 40%,#f0a37e 46%,#fff4e4 50%,#f0a37e 54%,var(--c) 60% 100%);
  background-size:300% 100%;background-position:100% 0;-webkit-background-clip:text;background-clip:text;-webkit-text-fill-color:transparent;
  animation:mmn-shine 7s ease-in-out 1.2s infinite}
.mmn-name i{--c:#8c2311}.mmn-name i.w{--c:#33200f}
.mmn-tag{font:italic 400 15px/22px 'Zilla Slab',Georgia,serif;color:#8c2311}
.mmn-band{position:relative;margin-top:10px;height:58px;background:#33200f;overflow:hidden;border-bottom:3px solid #1a1410}
.mmn-band:before,.mmn-band:after{content:"";position:absolute;left:10px;right:10px;height:1px;background:#d8b98f;opacity:.55;z-index:1}
.mmn-band:before{top:5px}.mmn-band:after{bottom:5px}
.mmn-track{display:flex;width:max-content;height:58px;align-items:center;animation:mmn-roll var(--t,40s) linear infinite}
.mmn-k{display:flex;align-items:center;white-space:nowrap;padding:0 34px 0 0;color:#f4efe4;font:800 22px/1 'Sofia Sans Extra Condensed','Sofia Sans',Arial Narrow,sans-serif;letter-spacing:.05em;text-transform:uppercase}
.mmn-k b{position:relative;isolation:isolate;color:#f0a37e;margin-right:10px;padding:4px 8px 3px;font-weight:800}
.mmn-k b:before{content:"";position:absolute;inset:0;background:#8c2311;z-index:-1;transform-origin:left;animation:mmn-hl 4s ease-in-out infinite}
.mmn-band:hover .mmn-track{animation-play-state:paused}
@keyframes mmn-wipe{from{clip-path:inset(0 100% 0 0);transform:translateX(-30px)}to{clip-path:inset(0 0 0 0);transform:none}}
@keyframes mmn-shine{0%,70%{background-position:100% 0}100%{background-position:0 0}}
@keyframes mmn-roll{to{transform:translateX(-50%)}}
@keyframes mmn-hl{0%{transform:scaleX(0)}25%,100%{transform:scaleX(1)}}
@container (min-width:500px){.mmn-side{display:flex}.mmn-side img:nth-child(2){display:none}.mmn-name{font-size:min(7.1cqi,50px)}}
@container (min-width:800px){.mmn-side img:nth-child(2){display:block}}
@media (prefers-reduced-motion:reduce){.mmn-name,.mmn-name i,.mmn-track,.mmn-k b:before,.mmn-side img{animation:none}}
"""


# Matthew's own photos either side of the nameplate (Dec 11 2026: "small thumbnail-sized ... pics from my library
# or things that I've already published ... from the Cleveland State game"). From his Nov 22 Fieldhouse Note,
# Kent State at Cleveland State; crops in templates/static/mornin/. Change the set here.
PLATE_LINK = "horizon/articles/2026-11-22-401921169-1136.html"
PLATE_PHOTOS = [("csu-wxovvr", "Free throws, Golden Flashes, Wolstein Center"), ("csu-lg2sin", "Kent State at the stripe"),
                ("csu-bd054a", "Cleveland State at the line"), ("csu-gfuohv", "Cleveland State")]


def plate_html(data: dict[str, Any]) -> str:
    """The site's moving nameplate: the same look as the email GIF, done in CSS so it never stops."""
    e = html.escape
    items = "".join(f'<span class="mmn-k"><b>{e(t["k"])}</b>{e(t["v"])}</span>' for t in data.get("ticker") or ticker(data))
    secs = max(24, 7 * len(data.get("ticker") or [1]))
    def side(pics: list[tuple[str, str]], cls: str) -> str:
        return (f'<a class="mmn-side {cls}" href="{PLATE_LINK}" title="From the Fieldhouse: Kent State at Cleveland State">'
                + "".join(f'<img src="static/mornin/{f}.jpg" alt="{e(alt)}" width="54" height="72" loading="lazy">' for f, alt in pics) + "</a>")
    half = len(PLATE_PHOTOS) // 2
    return ('<div class="mmn"><div class="mmn-head">' + side(PLATE_PHOTOS[:half], "l")
            + '<div class="mmn-mid" role="img" aria-label="Mid-Major Mid-Mornin\u2019. Keep it mid. Keep it real.">'
            '<div class="mmn-pre">HARDWOOD BRICKS PRESENTS</div>'
            '<div class="mmn-name"><i>Mid-Major</i> <i class="w">Mid-Mornin&rsquo;</i></div>'
            '<div class="mmn-tag">Keep it mid. Keep it real.</div></div>' + side(PLATE_PHOTOS[half:], "r") + '</div>'
            f'<div class="mmn-band"><div class="mmn-track" style="--t:{secs}s">{items}{items}</div></div></div>')


def publish(env: Any, site_root: Path, eds: list[dict[str, Any]], base: str, noindex: bool,
            morning: dict[str, Any] | None) -> list[dict[str, Any]]:
    """morning/<day>.html for every issue, morning/issues.html (the catalogue) and morning/today.html."""
    from markupsafe import Markup
    out_dir = site_root / "morning"
    out_dir.mkdir(parents=True, exist_ok=True)
    listing = []
    all_ = issues()
    for i, data in enumerate(all_):
        d0 = Date.fromisoformat(data["day"])
        head, dek = web_headline(data)
        body = html_body(data, web=True).replace("<!--PLATE-->", plate_html(data))
        item = {"day": data["day"], "no": data["issue_no"], "date": d0.strftime("%A, %B %-d, %Y"), "short_date": d0.strftime("%b %-d"),
                "href": f"morning/{data['day']}.html", "title": head, "dek": dek, "subject": data.get("subject") or subject(data),
                "papers": [{"short": p["short"], "paper": p["paper"], "href": p["href"], "accent": p["accent"]} for p in data["papers"]]}
        listing.append(item)
        page = env.get_template("mornin_issue.html").render(
            eds=eds, base=base, noindex=noindex, morning=morning, issue=item, body=Markup(body), plate_css=Markup(PLATE_CSS),
            newer=f"morning/{all_[i - 1]['day']}.html" if i else "", older=f"morning/{all_[i + 1]['day']}.html" if i + 1 < len(all_) else "")
        (out_dir / f"{data['day']}.html").write_text(page)
        if i == 0:
            (out_dir / "today.html").write_text(page)  # a link that always opens the newest issue
    (out_dir / "issues.html").write_text(env.get_template("mornin_issues.html").render(
        eds=eds, base=base, noindex=noindex, morning=morning, issues=listing))
    return listing


def front_lead(now: datetime) -> dict[str, Any] | None:
    """The front page's big picture from press until 7:30 PM ET (Matthew, Dec 11 2026)."""
    data = leading(now)
    if not data:
        return None
    head, dek = web_headline(data)
    return {"title": head, "dek": dek, "href": f"morning/{data['day']}.html", "plate": plate_html(data),
            "no": data["issue_no"]}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day")
    ap.add_argument("--at", help="HH:MM UTC on --day")
    ap.add_argument("--out", default=str(ROOT / "out" / "mornin"))
    ap.add_argument("--no-plate", action="store_true", help="skip the moving nameplate GIF")
    a = ap.parse_args(argv)
    now = datetime.now(timezone.utc)
    day = a.day or now.astimezone(ET).date().isoformat()
    if a.at:
        h, m = map(int, a.at.split(":"))
        now = datetime.combine(Date.fromisoformat(day), time(h, m), timezone.utc)
    print(json.dumps(build(day, now, Path(a.out), plate=not a.no_plate), indent=1))


if __name__ == "__main__":
    main()
