"""BricksIt Weekly: one newsletter per conference, laid out like an old Sunday sports page.

Each issue is a hand-edited file, data/weekly/<league key>/<NNN>.json:

    {"edition": 1, "date": "2026-11-16", "label": "",
     "lead":   {"kicker", "headline", "deck", "body": [paragraphs]},
     "column": {"dispatch": "<Fieldhouse Notes slug>"}            # a contributor's column, or
               {"label": "Look Ahead", "title", "byline", "body": [paragraphs]},
     "notes":  [{"headline", "body"}, ...],                       # below the fold
     "art":    "<team key>"}            # optional: the team graphic beside the lead (else the team the lead names)

The infographic (the model's pecking order, with each team's record) is drawn from the
build's own data, so it is always current to the issue's build. The page is weekly.html in
each edition; the newest issue is the one shown.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from .config import LEAGUE, SHARED_DIR

WEEKLY_DIR = SHARED_DIR / "weekly"
NAME = "BricksIt Weekly"


def issues(league_key: str | None = None, root: Path = WEEKLY_DIR) -> list[Path]:
    d = root / (league_key or LEAGUE.key)
    return sorted(d.glob("[0-9][0-9][0-9].json")) if d.exists() else []


def latest(league_key: str | None = None, root: Path = WEEKLY_DIR) -> dict[str, Any] | None:
    files = issues(league_key, root)
    return json.loads(files[-1].read_text()) if files else None


# Matthew's own pages (Dec 4 2026), kept apart from the issue file so the morning run never writes,
# edits or overwrites them: <league>/<folder>/<NNN>.json shows with the issue of the same number.
# Each page is archived by its first appearance (Vol., No.) at weekly/<NNN>-<slug>.html; a later issue
# can run it again as copy with {"reprint": <first edition>} in its own file.
EXTRA_PAGES = {"buried": ("Page 2", "Buried Copy", "page-2"), "nuisance": ("Back cover", "Nuisance Notes", "back-cover")}
VOLUME = 1  # the 2026-27 season


def extra_page(kind: str, edition: int, league_key: str | None = None, root: Path = WEEKLY_DIR) -> dict[str, Any] | None:
    """Buried Copy (Page 2, an essay) or Nuisance Notes (the back cover). Body paragraphs and/or short
    {headline, body} items; byline defaults to Matthew. Photos: images [{file, caption, credit}], with each
    file in templates/static/weekly/ (fit: lead = one photo across the page, wide = a chart or graphic shown whole across the page, tall = a phone screenshot shown whole). `first` is the edition it first ran in; `href` its archived page."""
    folder = root / (league_key or LEAGUE.key) / kind
    f = folder / f"{int(edition):03d}.json"
    if not f.exists():
        return None
    b = json.loads(f.read_text())
    first = int(edition)
    if b.get("reprint") is not None:
        first = int(b["reprint"])
        orig = folder / f"{first:03d}.json"
        if first >= int(edition) or not orig.exists():
            return None
        b = json.loads(orig.read_text())
    page, kicker, slug = EXTRA_PAGES[kind]
    return {"kind": kind, "page": page, "slug": slug, "kicker": b.get("kicker") or kicker, "title": b.get("title", ""),
            "deck": b.get("deck", ""), "byline": b.get("byline") or "Matthew Hagan",
            "first": first, "volume": VOLUME, "reprint": first != int(edition),
            "href": f"weekly/{first:03d}-{slug}.html",
            "paras": [_inline(x) for x in b.get("body") or []],
            "images": [{"src": f"static/weekly/{i['file']}", "caption": i.get("caption", ""), "credit": i.get("credit", ""), "fit": i.get("fit", "")}
                       for i in b.get("images") or [] if i.get("file")],
            "entries": [{"headline": n.get("headline", ""), "html": _inline(n.get("body", ""))} for n in b.get("items") or []]}


def archive(league_key: str | None = None, root: Path = WEEKLY_DIR) -> list[dict[str, Any]]:
    """Every original page (not reprints), newest first, for the archive index."""
    out = []
    for kind in EXTRA_PAGES:
        d = root / (league_key or LEAGUE.key) / kind
        for f in sorted(d.glob("[0-9][0-9][0-9].json")) if d.exists() else []:
            x = extra_page(kind, int(f.stem), league_key, root)
            if x and not x["reprint"]:
                out.append(x)
    return sorted(out, key=lambda x: (-x["first"], x["kind"] != "buried"))


def _inline(text: str) -> str:
    """Escape, then allow **bold** and *italic*, the only markup a column needs."""
    t = html.escape(text, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", t)


def chart(standings: list[dict[str, Any]], model: dict[str, dict[str, Any]], width: int = 320) -> dict[str, Any]:
    """The pecking order: each team's model rating (net points per 100 possessions against an average
    D-I team), best first, with its record. Returned as rows for the template to draw as SVG bars."""
    rows = []
    for s in standings:
        m = model.get(s["key"]) or {}
        if "adj_em" not in m:
            continue
        rows.append({"key": s["key"], "team": s["team"], "rec": f"{s['w']}-{s['l']}", "em": round(m["adj_em"], 1) + 0.0,
                     "rk": m.get("rk_adj_em")})
    rows.sort(key=lambda r: r["em"], reverse=True)
    if not rows:
        return {"rows": [], "height": 0}
    hi = max(max(r["em"] for r in rows), 1.0)
    lo = min(min(r["em"] for r in rows), -1.0)
    label_w, pad = 118, 8
    val_w = 34
    plot = width - label_w - pad * 2 - val_w
    zero = label_w + pad + plot * (-lo) / (hi - lo)
    row_h = 20
    for i, r in enumerate(rows):
        x = label_w + pad + plot * (min(r["em"], 0) - lo) / (hi - lo)
        r["x"], r["w"] = round(x, 1), round(max(plot * abs(r["em"]) / (hi - lo), 1.5), 1)
        r["y"] = 26 + i * row_h
        r["pos"] = r["em"] >= 0
    return {"rows": rows, "zero": round(zero, 1), "width": width, "height": 26 + len(rows) * row_h + 8,
            "label_w": label_w, "row_h": row_h, "bar_h": 11}


def context(issue: dict[str, Any], data: dict[str, Any], dispatches: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything weekly.html needs: the issue with its text ready to print, the column, and the chart."""
    lead = dict(issue.get("lead") or {})
    lead["paras"] = [_inline(p) for p in lead.get("body") or []]
    col = dict(issue.get("column") or {})
    if col.get("dispatch"):
        d = next((x for x in dispatches if x.get("slug") == col["dispatch"]), None)
        if d:
            col.update({"title": d["title"], "byline": d.get("author") or col.get("byline") or "Matthew Hagan",
                        "html": d["html"], "href": d.get("href") or f"notes/{d['slug']}.html"})
    if "html" not in col:
        col["html"] = "".join(f"<p>{_inline(p)}</p>" for p in col.get("body") or [])
    notes = [{"headline": n.get("headline", ""), "html": _inline(n.get("body", ""))} for n in issue.get("notes") or []]
    try:
        when = date.fromisoformat(issue.get("date", ""))
        dateline = when.strftime("%A, %B %-d, %Y")
    except ValueError:
        dateline = issue.get("date", "")
    return {"issue": issue, "lead": lead, "column": col, "notes": notes, "dateline": dateline,
            "chart": chart(data.get("standings") or [], data.get("model_mac") or {}), "name": NAME,
            "number": f"{int(issue.get('edition', 0)):03d}", "paper": paper(),
            "extras": [x for k in EXTRA_PAGES if (x := extra_page(k, issue.get("edition", 0)))]}


# ------------------------------------------------------------------ the papers
# Matthew, Nov 25 2026: 27 individual weekly papers, each with its own name, capital and look.
# A conference without an entry here keeps the BricksIt Weekly nameplate. `name` may mark one
# word with *asterisks* for the accent. `style` picks the nameplate and ornament in weekly.html.
PAPERS: dict[str, dict[str, Any]] = {
    "mac": {"name": "The Brick Street *Bugle*", "capital": "Athens, Ohio", "backup": "Kalamazoo, Mich.",
            "motto": "Keep it mid. Keep it real.", "style": "bugle", "accent": "#a8441c", "second": "#5b2a17",
            "sidebar": "right", "photo": True, "tone": "sepia"},
    "horizon": {"name": "The Steel *Rim*", "capital": "Cleveland, Ohio", "backup": "Milwaukee, Wis.",
                "motto": "Every miss clangs, and we print the clang.", "style": "steel", "accent": "#3f5368", "second": "#c0612b",
                "sidebar": "left", "photo": True, "tone": "newsprint"},
    "asun": {"name": "The River City *Rebound*", "capital": "Jacksonville, Fla.", "backup": "Fort Myers, Fla.",
             "motto": "Young league. Always coming back.", "style": "river", "accent": "#1d6b74", "second": "#d08a3a",
             "sidebar": "right", "photo": False, "tone": "cream"},
    "mw": {"name": "Pit *Report*", "capital": "Albuquerque, N.M.", "backup": "Las Vegas, Nev.",
           "motto": "High desert. Thin air. Loud nights.", "style": "mesa", "accent": "#23827f", "second": "#b9572c",
           "sidebar": "left", "photo": False, "tone": "aged"},
    "pac12": {"name": "The Timberline *Telegraph*", "capital": "Boise, Idaho", "backup": "Spokane, Wash.",
              "motto": "Wires from the high timber, sent from Boise.", "style": "timber", "accent": "#2f5d3a", "second": "#a3502b",
              "sidebar": "left", "photo": False, "tone": "ivory"},
    "wcc": {"name": "The Mission *Bell*", "capital": "San Francisco, Calif.", "backup": "Portland, Ore.",
            "motto": "Fog on the bay. Bells in the tower.", "style": "mission", "accent": "#a9502e", "second": "#b8913a",
            "sidebar": "right", "photo": False, "tone": "sepia"},
    "american": {"name": "The Weekly *American*", "capital": "Wichita, Kan.", "backup": "Memphis, Tenn.",
                 "motto": "Big cities. One front page.", "style": "american", "accent": "#1f3a68", "second": "#a8322d",
                 "sidebar": "left", "photo": False, "tone": "newsprint"},
    "sunbelt": {"name": "The Live Oak *Ledger*", "capital": "Mobile, Ala.", "backup": "Boone, N.C.",
                "motto": "Porch talk under the Spanish moss.", "style": "oak", "accent": "#4f6b3a", "second": "#8a5a2b",
                "sidebar": "right", "photo": False, "tone": "cream"},
    "metro": {"name": "Hudson *Line*", "capital": "Poughkeepsie, N.Y.", "backup": "Buffalo, N.Y.",
              "motto": "Thirteen stops from Buffalo to Emmitsburg. All aboard.", "style": "hl-timetable", "accent": "#1f5e4a", "second": "#d49a1f",
              "sidebar": "right", "photo": True, "tone": "ivory",
              "image": {"file": "paper-metro-walkway.jpg", "caption": "The Poughkeepsie Bridge over the Hudson, now the Walkway Over the Hudson",
                        "credit": "Historic American Engineering Record, Library of Congress", "license": "No known restrictions",
                        "source": "https://www.loc.gov/item/ny1265/"}},
    "bigwest": {"name": "The Pyramid *Press*", "capital": "Long Beach, Calif.", "backup": "Santa Barbara, Calif.",
                "motto": "Sun, salt and a blue pyramid by the sea.", "style": "pyramid", "accent": "#1d4e89", "second": "#e2673f",
                "sidebar": "right", "photo": True, "tone": "bluewash", "banner": True,
                "image": {"file": "paper-bigwest-pier.jpg", "caption": "The pier and the beach at Long Beach, about 1908",
                          "credit": "Panoramic Photographs collection, Library of Congress", "license": "No known restrictions",
                          "source": "https://www.loc.gov/item/2007660455/"}},
    "mvc": {"name": "Valley *Almanac*", "capital": "Des Moines, Iowa", "backup": "Terre Haute, Ind.",
            "motto": "Records, weather and who's in the Valley this week.", "style": "almanac", "accent": "#8e2b1f", "second": "#b88a35",
            "sidebar": "left", "photo": True, "tone": "aged", "banner": True,
            "image": {"file": "paper-mvc-desmoines.jpg", "caption": "Des Moines looking east toward the Iowa State Capitol, 1907",
                      "credit": "Panoramic Photographs collection, Library of Congress", "license": "No known restrictions",
                      "source": "https://www.loc.gov/item/2007660957/"}},
    "a10": {"name": "Fall Line *Dispatch*", "capital": "Richmond, Va.", "backup": "Dayton, Ohio",
            "motto": "Where the river drops, the league runs.", "style": "survey", "accent": "#2f4f6f", "second": "#b23a2a",
            "sidebar": "right", "photo": True, "tone": "newsprint",
            "image": {"file": "paper-a10-falls.jpg", "caption": "Belle Isle and the falls of the James River at Richmond, about 1908",
                      "credit": "Detroit Publishing Co., Library of Congress", "license": "No known restrictions",
                      "source": "https://www.loc.gov/item/2016814704/"}},
    "bigsky": {"name": "The Clark Fork *Mercury*", "capital": "Missoula, Mont.", "backup": "Flagstaff, Ariz.",
               "motto": "Under the big sky, every road trip is a long one.", "style": "bigsky", "accent": "#26425a", "second": "#b3302a",
               "sidebar": "left", "photo": True, "tone": "newsprint", "sky": True,
               "image": {"file": "paper-bigsky-missoula.jpg", "caption": "Missoula and the Clark Fork from the Penwell Block, 1922",
                         "credit": "R. H. McKay, Panoramic Photographs collection, Library of Congress", "license": "No known restrictions",
                         "source": "https://www.loc.gov/item/2007662448/"}},
    "southland": {"name": "River Walk *Review*", "capital": "San Antonio, Texas", "backup": "Lake Charles, La.",
                  "motto": "From the River Walk to the bayou, Texas and Louisiana in one breath.", "style": "riverwalk", "accent": "#12707a", "second": "#c4512f",
                  "sidebar": "right", "photo": True, "tone": "aged",
                  "image": {"file": "paper-southland-riverwalk.jpg", "caption": "A tourist barge rounds the bend of the San Antonio River on the River Walk",
                            "credit": "Carol M. Highsmith Archive, Library of Congress", "license": "No known restrictions",
                            "source": "https://www.loc.gov/item/2011633329/"}},
    "summit": {"name": "The Prairie *Press*", "capital": "Sioux Falls, S.D.", "backup": "Fargo, N.D.",
               "motto": "Plainspoken from the prairie, cut from Sioux Falls stone.", "style": "quartzite", "accent": "#9c4a3e", "second": "#c4932b",
               "sidebar": "left", "photo": True, "tone": "ivory",
               "image": {"file": "paper-summit-falls.jpg", "caption": "The falls of the Big Sioux River over pink quartzite in Falls Park, Sioux Falls, 2009",
                         "credit": "Carol M. Highsmith Archive, Library of Congress", "license": "No known restrictions",
                         "source": "https://www.loc.gov/item/2010630512/"}},
    "uac": {"name": "The *Silo*", "capital": "Little Rock, Ark.", "backup": "Abilene, Texas",
            "motto": "A new league, built from two old ones and stored up for March.", "style": "silo", "accent": "#8f2a1e", "second": "#5f696e",
            "sidebar": "right", "photo": True, "tone": "cream", "banner": True,
            "image": {"file": "paper-uac-junction.jpg", "caption": "Morning mist under the Junction Bridge on the Arkansas River, Little Rock, 2020",
                      "credit": "Carol M. Highsmith Archive, Library of Congress", "license": "No known restrictions",
                      "source": "https://www.loc.gov/item/2020741634/"}},
    "bigsouth": {"name": "The Front *Porch*", "capital": "Asheville, N.C.", "backup": "High Point, N.C.",
                 "motto": "Pull up a rocker. The Blue Ridge will wait.", "style": "porch", "accent": "#2c4766", "second": "#3f7f8c",
                 "sidebar": "left", "photo": True, "tone": "sepia",
                 "image": {"file": "paper-bigsouth-asheville.jpg", "caption": "Asheville and the Blue Ridge, about 1902",
                           "credit": "Detroit Publishing Co., Library of Congress", "license": "No known restrictions",
                           "source": "https://www.loc.gov/item/2008679595/"}},
    "ovc": {"name": "The Riverboat *Gazette*", "capital": "Cape Girardeau, Mo.", "backup": "Nashville, Tenn.",
            "motto": "River towns, deep water and long nights, by the mark.", "style": "riverboat", "accent": "#9a2a22", "second": "#a8823a",
            "sidebar": "right", "photo": True, "tone": "aged",
            "image": {"file": "paper-ovc-riverfront.jpg", "caption": "The Cape Girardeau riverfront under Mississippi floodwater, April 19, 1927",
                      "credit": "Library of Congress", "license": "No known restrictions",
                      "source": "https://www.loc.gov/item/2002707598/"}},
    "americaeast": {"name": "The Covered *Bridge*", "capital": "Burlington, Vt.", "backup": "Albany, N.Y.",
                    "motto": "New England reserve, until somebody beats Vermont.", "style": "coveredbridge", "accent": "#9e2b25", "second": "#2f4f3a",
                    "sidebar": "left", "photo": True, "tone": "ivory", "banner": True,
                    "image": {"file": "paper-americaeast-champlain.jpg", "caption": "The harbor on Lake Champlain at Burlington, 2017",
                              "credit": "Carol M. Highsmith Archive, Library of Congress", "license": "No known restrictions",
                              "source": "https://www.loc.gov/item/2017884087/"}},
    "patriot": {"name": "Patriot *Broadside*", "capital": "Bethlehem, Pa.", "backup": "Annapolis, Md.",
                "motto": "Posted for the Patriot League, from the Lehigh to the academies.", "style": "broadside", "accent": "#7a1f1f", "second": "#1f2f4f",
                "sidebar": "right", "photo": True, "tone": "cream",
                "image": {"file": "paper-patriot-bethlehem.jpg", "caption": "Bethlehem houses and the steel mill, November 1935",
                          "credit": "Walker Evans, Farm Security Administration, Library of Congress", "license": "No known restrictions",
                          "source": "https://www.loc.gov/item/2017759352/"}},
    "nec": {"name": "The *Lamplighter*", "capital": "Brooklyn, N.Y.", "backup": "Erie, Pa.",
            "motto": "A lamp in every window, from Brooklyn to Erie.", "style": "lamplight", "accent": "#a8691c", "second": "#141c2e",
            "sidebar": "left", "photo": True, "tone": "newsprint",
            "image": {"file": "paper-nec-bridge.jpg", "caption": "The Brooklyn Bridge over the East River, about 1904",
                      "credit": "Detroit Publishing Co., Library of Congress", "license": "No known restrictions",
                      "source": "https://www.loc.gov/item/2016800397/"}},
    "meac": {"name": "The Chesapeake *Crier*", "capital": "Baltimore, Md.", "backup": "Norfolk, Va.",
             "motto": "Called out from the harbor, with HBCU pride.", "style": "crier", "accent": "#b8432c", "second": "#1e3550",
             "sidebar": "right", "photo": True, "tone": "ivory", "banner": True,
             "image": {"file": "paper-meac-harbor.jpg", "caption": "The harbor of Baltimore, about 1905",
                       "credit": "Panoramic Photographs collection, Library of Congress", "license": "No known restrictions",
                       "source": "https://www.loc.gov/item/2007662241/"}},
    "swac": {"name": "The Fifth *Quarter*", "capital": "Jackson, Miss.", "backup": "Baton Rouge, La.",
             "motto": "After the final horn, the band plays on.", "style": "fq-poster", "accent": "#b3261e", "second": "#1a1410",
             "sidebar": "right", "photo": False, "tone": "aged"},
    "ivy": {"name": "The *Footnote*", "capital": "Princeton, N.J.", "backup": "Ithaca, N.Y.",
            "motto": "Annotated, overthought and very well cited.", "style": "footnote", "accent": "#8c1d2c", "second": "#24375e",
            "sidebar": "left", "photo": False, "tone": "ivory"},
    "caa": {"name": "Battery *Brief*", "capital": "Charleston, S.C.", "backup": "Wilmington, N.C.",
            "motto": "Ports from the harbor wall, in brief.", "style": "battery", "accent": "#21506b", "second": "#b48a3c",
            "sidebar": "right", "photo": False, "tone": "newsprint"},
    "cusa": {"name": "Water Tower *Weekly*", "capital": "Murfreesboro, Tenn.", "backup": "Bowling Green, Ky.",
             "motto": "Every town's name up on the tower.", "style": "tower", "accent": "#3b6c8c", "second": "#c4862c",
             "sidebar": "left", "photo": False, "tone": "aged"},
    "socon": {"name": "Choo‑Choo *Chronicle*", "capital": "Chattanooga, Tenn.", "backup": "Greenville, S.C.",
              "motto": "Old league. Mountain towns. Long memories.", "style": "rail", "accent": "#7b2e2a", "second": "#3e4c5a",
              "sidebar": "right", "photo": False, "tone": "sepia"},
}


# Paper stock (Matthew, Nov 25 2026: "randomize the sepia and newspaper tone"). Each is the sheet
# color, a second shade for the chart box, and the ink. A paper without a set tone, sidebar side
# or photo choice gets one drawn from a generator seeded on its key, so it differs from its
# neighbors but stays the same paper week to week.
TONES: dict[str, dict[str, str]] = {
    "cream":     {"p": "#f4efe4", "p2": "#fffcf6", "ink": "#1a1410"},
    "sepia":     {"p": "#efe3cb", "p2": "#f6ecd8", "ink": "#2a1d12"},
    "newsprint": {"p": "#ebeae4", "p2": "#f4f3ee", "ink": "#16171a"},
    "aged":      {"p": "#e9d9b8", "p2": "#f1e4c8", "ink": "#2b2014"},
    "ivory":     {"p": "#f7f3e8", "p2": "#fdfaf2", "ink": "#1b1916"},
    # Faded blue newsprint, like a sun-bleached beach-town sheet (Matthew, Nov 29: Long Beach).
    "bluewash":  {"p": "#dce6eb", "p2": "#e9f0f3", "ink": "#14202c"},
}
# Tones a paper can draw at random. Hand-picked stocks such as bluewash stay out of the draw.
RANDOM_TONES = ("aged", "cream", "ivory", "newsprint", "sepia")


def _layout(key: str, p: dict[str, Any]) -> dict[str, Any]:
    import random
    rnd = random.Random(f"bricksit:{key}")
    side, photo, tone = rnd.choice(("left", "right")), rnd.random() < .5, rnd.choice(RANDOM_TONES)
    return {"sidebar": p.get("sidebar", side), "photo": p.get("photo", photo), "tone": p.get("tone", tone)}


# Display faces (Matthew, Dec 4 2026: "font diversity on our cards as well as our page landers"). A few papers
# set their nameplate in a face of their own (Google Fonts, OFL); the rest keep the house faces.
# family: the Google Fonts name; stack: CSS font-family; case: "none" keeps lowercase where a style shouts;
# scale shrinks a wide face so the name still fits the card and nameplate.
FACES: dict[str, dict[str, str]] = {
    "swac": {"family": "Alfa Slab One", "stack": "'Alfa Slab One', var(--serif)", "lh": "1"},
    "ovc": {"family": "UnifrakturMaguntia", "stack": "'UnifrakturMaguntia', var(--serif)", "case": "none"},
    "mw": {"family": "Rye", "stack": "'Rye', var(--serif)"},
    "ivy": {"family": "Special Elite", "stack": "'Special Elite', var(--serif)"},
    "mvc": {"family": "IM Fell English", "stack": "'IM Fell English', var(--serif)", "case": "none"},
    "patriot": {"family": "IM Fell English SC", "stack": "'IM Fell English SC', var(--serif)", "case": "none"},
    "nec": {"family": "Limelight", "stack": "'Limelight', var(--serif)", "scale": ".8"},
    "bigsky": {"family": "Old Standard TT", "stack": "'Old Standard TT', var(--serif)", "case": "none"},
    "socon": {"family": "Ultra", "stack": "'Ultra', var(--serif)", "scale": ".78"},
}


def face_css_url(keys: list[str]) -> str | None:
    """One Google Fonts stylesheet for the faces these papers use."""
    fams = sorted({FACES[k]["family"] for k in keys if k in FACES})
    if not fams:
        return None
    return "https://fonts.googleapis.com/css2?" + "&".join("family=" + f.replace(" ", "+") for f in fams) + "&display=swap"


def paper(league_key: str | None = None) -> dict[str, Any] | None:
    """This conference's paper with its name split for the nameplate, or None for the BricksIt default."""
    key = league_key or LEAGUE.key
    p = PAPERS.get(key)
    if not p:
        return None
    parts = [{"text": t, "accent": i % 2 == 1} for i, t in enumerate(p["name"].split("*")) if t]
    lay = _layout(key, p)
    return {**p, **lay, "stock": TONES[lay["tone"]], "parts": parts, "plain": p["name"].replace("*", ""),
            "face": FACES.get(key), "face_url": face_css_url([key])}


def photo(issue: dict[str, Any], teams: list[Any], backdrops: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The above-the-fold picture: a free-licensed backdrop of a school the lead story names, else one of
    the conference's backdrops in turn by edition number. None when the conference has none."""
    have = [t for t in teams if t.key in backdrops]
    if not have:
        return None
    lead = issue.get("lead") or {}
    text = " ".join([lead.get("kicker", ""), lead.get("headline", ""), lead.get("deck", "")])
    named = [t for t in have if t.short in text]
    t = named[0] if named else have[int(issue.get("edition", 0) or 0) % len(have)]
    return {**backdrops[t.key], "team": t.short}


# ------------------------------------------------------------------ team art (graphics desk, Dec 19 2026)
# One 4:5 graphic per team (1200 x 1500 WebP) in weeklyart/<conference>/, with weeklyart/manifest.json giving each
# its headline, stat, alt text, source and snapshot. Rules from the desk's START-HERE: the lead shows the team the
# lead actually discusses (never a conference's first row), the art carries its date and metric, and art that
# would contradict the issue (snapshot after the issue, or more than ART_MAX_AGE days before it) is held.
ART_DIR = Path(__file__).resolve().parent.parent / "weeklyart"
ART_MAX_AGE = 8


def art_manifest(root: Path = ART_DIR) -> dict[str, dict[str, dict[str, Any]]]:
    f = root / "manifest.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _snap(row: dict[str, Any]) -> date | None:
    try:
        return date.fromisoformat((row.get("snapshot") or "")[:10])
    except ValueError:
        return None


def art_card(row: dict[str, Any], root_up: str = "") -> dict[str, Any]:
    """A manifest row ready for the page: image path from the site root, alt text, and a dated caption."""
    snap = _snap(row)
    when = snap.strftime("%b. %-d, %Y").replace("May.", "May").replace("Jun.", "June").replace("Jul.", "July") if snap else ""
    if row.get("stat") == "Ivy beta":
        caption = f"Official Ivy League overall stats through {when}."
    else:
        caption = f"{row.get('stat', '')}: {row.get('value', '')}. {row.get('supporting', '')} All completed games through {when}, from our final-score feed."
    return {"team_key": row["team_key"], "team": row["team"], "src": f"{root_up}weeklyart/{row['asset']}",
            "alt": row.get("alt", ""), "headline": row.get("headline", ""), "caption": caption, "snapshot": snap,
            "source": row.get("stat_source_url", "")}


def art_ok(row: dict[str, Any], issue_date: str) -> bool:
    """True when the art's snapshot can sit beside an issue of this date without contradicting it."""
    snap = _snap(row)
    try:
        day = date.fromisoformat(issue_date)
    except (TypeError, ValueError):
        return False
    return bool(snap) and 0 <= (day - snap).days <= ART_MAX_AGE


def lead_art(issue: dict[str, Any], league_key: str, teams: list[Any], manifest: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The team graphic for the lead: issue["art"] names it (a team key; false/"" for none), else the first of
    the conference's teams the kicker, headline or deck names. None when nothing fits or the art is held."""
    rows = (art_manifest() if manifest is None else manifest).get(league_key) or {}
    pick = issue.get("art", None)
    if isinstance(pick, dict):
        pick = pick.get("team")
    if pick is None:
        lead = issue.get("lead") or {}
        text = " ".join([lead.get("kicker", ""), lead.get("headline", ""), lead.get("deck", "")])
        hits = sorted(((text.find(t.short), t.key) for t in teams if t.short in text and t.key in rows))
        pick = hits[0][1] if hits else None
    row = rows.get(pick) if pick else None
    if not row or not art_ok(row, issue.get("date", "")):
        return None
    return art_card(row)


def publish_art(site_root: Path, league_key: str, root: Path = ART_DIR) -> int:
    """Copy this conference's team art to <site root>/weeklyart/<conference>/ (edition pages reach it through site_up)."""
    import shutil
    src = root / league_key
    if not src.is_dir():
        return 0
    dest = Path(site_root) / "weeklyart" / league_key
    dest.mkdir(parents=True, exist_ok=True)
    n = 0
    for p in src.glob("*.webp"):
        shutil.copy2(p, dest / p.name)
        n += 1
    return n


def gallery(league_key: str, teams: list[Any], manifest: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every team's card for the conference's team-card page, in site order."""
    rows = (art_manifest() if manifest is None else manifest).get(league_key) or {}
    return [art_card(rows[t.key]) for t in teams if t.key in rows]


# ------------------------------------------------------------------ the weekly rotation
# One issue per conference per week, four conferences a morning (three on Sunday), so each
# day's run stays small and a bad day costs four conferences, not 27. Every issue covers its
# own trailing seven days, so the day a conference lands on drops no games.
ROTATION: dict[str, tuple[str, ...]] = {
    "Mon": ("mac", "horizon", "asun", "mw"),
    "Tue": ("metro", "bigwest", "mvc", "a10"),
    "Wed": ("pac12", "wcc", "american", "sunbelt"),
    "Thu": ("ivy", "caa", "cusa", "socon"),
    "Fri": ("bigsky", "southland", "summit", "uac"),
    "Sat": ("bigsouth", "ovc", "americaeast", "patriot"),
    "Sun": ("nec", "meac", "swac"),
}


def due(day: date) -> tuple[str, ...]:
    """The conferences whose issue comes out on this (Eastern) day."""
    return ROTATION[day.strftime("%a")]


def check(issue: dict[str, Any], league_key: str, root: Path = WEEKLY_DIR, path: Path | None = None) -> list[str]:
    """Problems that would keep an issue off the site; empty means it is ready to publish.
    `path` is the issue's own file when it is already in the folder, so it isn't its own predecessor."""
    bad = []
    own = path.resolve() if path else None
    files = [f for f in issues(league_key, root) if f.resolve() != own]
    prev = json.loads(files[-1].read_text()) if files else None
    want = int(prev["edition"]) + 1 if prev else 0
    if issue.get("edition") != want:
        bad.append(f"edition should be {want}")
    try:
        date.fromisoformat(issue.get("date", ""))
    except (TypeError, ValueError):
        bad.append("date must be YYYY-MM-DD")
    lead = issue.get("lead") or {}
    for k in ("kicker", "headline", "deck"):
        if not (lead.get(k) or "").strip():
            bad.append(f"lead.{k} is empty")
    if not (3 <= len(lead.get("body") or []) <= 7):
        bad.append("lead.body needs 3 to 7 paragraphs")
    col = issue.get("column") or {}
    if not (col.get("dispatch") or (col.get("label") and col.get("title") and col.get("byline") and col.get("body"))):
        bad.append("column needs a dispatch slug, or label, title, byline and body")
    if col.get("byline", "").strip().lower() == "matthew hagan":
        bad.append("scheduled issues run under the staff byline, not Matthew's name")
    notes = issue.get("notes") or []
    if not (3 <= len(notes) <= 5) or not all((n.get("headline") or "").strip() and (n.get("body") or "").strip() for n in notes):
        bad.append("notes needs 3 to 5 items, each with a headline and body")
    pick = issue.get("art")
    if isinstance(pick, dict):
        pick = pick.get("team")
    if pick:
        row = (art_manifest().get(league_key) or {}).get(pick)
        if not row:
            bad.append(f"art: no team graphic for {pick!r} in {league_key}")
        elif not art_ok(row, issue.get("date", "")):
            bad.append(f"art: {pick} graphic is dated {row.get('snapshot', '')[:10]}, too far from the issue date; drop \"art\" or refresh it")
    return bad


def _cli() -> None:
    import sys
    from zoneinfo import ZoneInfo
    from datetime import datetime
    args = sys.argv[1:]
    if args[:1] == ["due"]:
        day = date.fromisoformat(args[1]) if len(args) > 1 else datetime.now(ZoneInfo("America/New_York")).date()
        print(" ".join(due(day)))
    elif args[:1] == ["check"] and len(args) == 3:
        problems = check(json.loads(Path(args[2]).read_text()), args[1], path=Path(args[2]))
        print("\n".join(problems) or "ok")
        sys.exit(1 if problems else 0)
    else:
        sys.exit("usage: python -m mac.weekly due [YYYY-MM-DD] | check <league> <issue.json>")


if __name__ == "__main__":
    _cli()
