"""Page 3: a quirky standing page on every school's landing page (Matthew, Dec 5 2026: "a quality page 3
listing for every school every town... Harper's Index number-quick quip style or something else quirky...
I don't want 286 copycats"; "286 living yearbooks").

data/page3/<team key>.json holds one page, filed by that conference's desk stringer:
  {"key", "filed": "2026-12-05", "title", "dek"?, "style": {...}, "blocks": [...], "design_ideas": [...]}

Each block picks a `form` from FORMS, so no two pages need the same build. Facts carry `src` (a URL);
jokes do not need one. `pitches` (Matthew, Dec 5: arena stories, local sports, the team in the community good or
bad, social justice, anti-corruption, local architecture) are the stringer's story ideas beyond the page:
[{"beat", "headline", "pitch", "sources": [urls], "still_to_check"}], kept for Matthew and never printed. `style` lets the stringer dress the page for its town (frame, ornament, stamp,
columns, an accent color); the sheet itself wears the conference's BricksIt paper stock and display face
(mac.weekly.PAPERS). `design_ideas` are the stringer's pitches for Matthew and are not shown on the site.
"""
from __future__ import annotations

import json
import re
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import SHARED_DIR

DIR = SHARED_DIR / "page3"

# form -> (item fields that must be present, whether every item must carry a source)
FORMS: dict[str, tuple[tuple[str, ...], bool]] = {
    "index": (("label", "value"), True),        # Harper's Index: a line of setup, then the number
    "talk": ((), False),                        # Talk of the Town: `paras`, sourced in `sources`
    "cartoon": ((), False),                     # a described drawing (`scene`) and its `caption`
    "cw": (("who", "arrow", "line"), False),    # 1990s Newsweek Conventional Wisdom: up / down / flat
    "list": (("text",), False),                 # an Esquire-style numbered list (rules, dubious honors)
    "superlatives": (("award", "who"), False),  # yearbook: Most Likely To...
    "ledger": (("left", "right"), True),        # two columns set against each other (then/now, us/them)
    "classifieds": (("head", "text"), False),   # mock want ads from the hometown paper
    "quote": ((), True),                        # one pull quote: `text`, `by`, `src`
    "timeline": (("year", "text"), True),       # dated entries down a rule
    "bars": (("label", "value"), True),         # a small bar chart of sourced numbers
}
FRAMES = ("rule", "box", "double", "ticket", "scallop", "tape", "ledgerline", "postcard")
ORNAMENTS = ("❦", "✶", "◆", "☞", "§", "✠", "❧", "✦", "⁂", "♦", "☙", "✽", "▲", "●", "")
BEATS = ("arena", "local-sports", "community", "social-justice", "anti-corruption", "architecture", "other")
ARROWS = {"up": "▲", "down": "▼", "flat": "◀▶"}
MONTHS = ("Jan.", "Feb.", "March", "April", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec.")

# Matthew, Dec 4 2026: scrub the Claude-isms before anything prints.
BANNED = (r"here'?s the thing", r"here'?s the rub", r"\bfrom [^.;:]{3,40} to [^.;:]{3,40}, (?:and|the|it|this)",
          r"let that sink in", r"not just [^.]{3,60}, but", r"it'?s not [^.]{3,60}, it'?s", r"\btapestry\b",
          r"\btestament to\b", r"\bdelve\b", r"in a world where", r"—", r"\bboasts\b", r"\bnestled\b",
          r"make no mistake", r"at the end of the day", r"needless to say", r"\bvibrant\b", r"rich history")


def _host(url: str) -> str:
    h = urlparse(url or "").netloc.lower()
    return h[4:] if h.startswith("www.") else h


def _date(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    return f"{MONTHS[d.month - 1]} {d.day}, {d.year}"


def texts(page: dict[str, Any]) -> list[str]:
    """Every string a reader sees, for the copy desk checks."""
    out = [page.get("title", ""), page.get("dek", ""), (page.get("style") or {}).get("stamp", "")]
    for b in page.get("blocks", []):
        out += [b.get("title", ""), b.get("note", ""), b.get("scene", ""), b.get("caption", ""), b.get("text", ""), b.get("by", "")]
        out += list(b.get("paras", []))
        out += list(b.get("heads", []))
        for i in b.get("items", []):
            out += [str(v) for k, v in i.items() if k != "src"]
    return [t for t in out if t]


def check(page: dict[str, Any], key: str) -> list[str]:
    """What is wrong with a filed page; an empty list means it can print."""
    bad: list[str] = []
    if page.get("key") != key:
        bad.append(f"key is {page.get('key')!r}, file is {key}")
    if not page.get("title"):
        bad.append("no title")
    if not _date(page.get("filed", "")):
        bad.append("filed is not a date")
    st = page.get("style") or {}
    if st.get("frame", "rule") not in FRAMES:
        bad.append(f"frame {st.get('frame')!r} not in {FRAMES}")
    if st.get("ornament", "") not in ORNAMENTS:
        bad.append(f"ornament {st.get('ornament')!r} not in the case")
    if st.get("accent") and not re.fullmatch(r"#[0-9a-fA-F]{6}", st["accent"]):
        bad.append("accent must be #rrggbb")
    if len(st.get("stamp", "")) > 34:
        bad.append("stamp over 34 characters")
    blocks = page.get("blocks") or []
    if not 2 <= len(blocks) <= 5:
        bad.append(f"{len(blocks)} blocks; a page runs 2 to 5")
    for n, b in enumerate(blocks):
        form = b.get("form")
        if form not in FORMS:
            bad.append(f"block {n}: unknown form {form!r}")
            continue
        need, sourced = FORMS[form]
        if form == "talk":
            if not b.get("paras"):
                bad.append(f"block {n}: talk without paras")
            if not all(str(s).startswith("http") for s in b.get("sources", [])) or not b.get("sources"):
                bad.append(f"block {n}: talk needs sources (URLs) for its facts")
        elif form == "cartoon":
            if not (b.get("scene") and b.get("caption")):
                bad.append(f"block {n}: cartoon needs scene and caption")
        elif form == "quote":
            if not (b.get("text") and b.get("by") and str(b.get("src", "")).startswith("http")):
                bad.append(f"block {n}: quote needs text, by and src")
        else:
            items = b.get("items") or []
            if not items:
                bad.append(f"block {n}: no items")
            for i in items:
                miss = [f for f in need if i.get(f) in (None, "")]
                if miss:
                    bad.append(f"block {n}: item missing {miss}: {str(i)[:60]}")
                if sourced and not str(i.get("src", "")).startswith("http"):
                    bad.append(f"block {n} ({form}): unsourced item: {str(i)[:60]}")
                if i.get("src") and not str(i["src"]).startswith("http"):
                    bad.append(f"block {n}: src is not a URL: {i['src']}")
                if form == "cw" and i.get("arrow") not in ARROWS:
                    bad.append(f"block {n}: arrow must be up, down or flat")
                if form == "bars" and not isinstance(i.get("value"), (int, float)):
                    bad.append(f"block {n}: bars value must be a number: {str(i)[:60]}")
            if form == "ledger" and len(b.get("heads", [])) != 2:
                bad.append(f"block {n}: ledger needs two heads")
    for n, x in enumerate(page.get("pitches") or []):
        if x.get("beat") not in BEATS or not (x.get("headline") and x.get("pitch")):
            bad.append(f"pitch {n}: needs beat in {BEATS}, headline and pitch")
    for t in texts(page):
        for pat in BANNED:
            if re.search(pat, t, re.I):
                bad.append(f"copy desk: /{pat}/ in: {t[:70]}")
        if "{" in t or "}" in t:
            bad.append(f"brace in copy: {t[:60]}")
    return bad


@lru_cache(maxsize=512)
def load(key: str) -> dict[str, Any] | None:
    try:
        page = json.loads((DIR / f"{key}.json").read_text())
    except (OSError, ValueError):
        return None
    return page if not check(page, key) else None


def view(key: str, paper: dict[str, Any] | None = None, desk: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The page ready for templates/_page3.html, wearing the conference paper's stock, or None."""
    page = load(key)
    if not page:
        return None
    st = page.get("style") or {}
    stock = (paper or {}).get("stock") or {"p": "#f4efe4", "p2": "#fffcf6", "ink": "#1a1410"}
    blocks = []
    for b in page["blocks"]:
        b = {**b}
        if b["form"] == "talk":
            b["sources"] = [{"url": u, "host": _host(u)} for u in b.get("sources", [])]
        if b["form"] == "quote":
            b["host"] = _host(b["src"])
        items = []
        for i in b.get("items", []):
            i = {**i, "host": _host(i.get("src", ""))}
            if b["form"] == "cw":
                i["glyph"] = ARROWS[i["arrow"]]
            items.append(i)
        if b["form"] == "bars" and items:
            top = max(abs(i["value"]) for i in items) or 1
            for i in items:
                i["pct"] = max(2, round(abs(i["value"]) / top * 100))
                i["shown"] = i.get("show") or (f"{i['value']:,}" if isinstance(i["value"], int) else f"{i['value']:,.1f}")
        b["items"] = items
        blocks.append(b)
    return {"title": page["title"], "dek": page.get("dek", ""), "filed": _date(page["filed"]),
            "frame": st.get("frame", "rule"), "ornament": st.get("ornament", "❦"), "stamp": st.get("stamp", ""),
            "cols": 2 if st.get("cols") == 2 and len(blocks) > 1 else 1,
            "accent": st.get("accent") or (paper or {}).get("accent") or "#a8441c",
            "second": (paper or {}).get("second") or "#5b2a17", "stock": stock,
            "face": (paper or {}).get("face"), "face_url": (paper or {}).get("face_url"),
            "paper": (desk or {}).get("paper"), "editor": (desk or {}).get("name"),
            "weekly": (paper or {}).get("plain"), "stringer": page.get("stringer", ""), "blocks": blocks}


def _cli() -> None:
    """python -m mac.page3 [key ...]: check filed pages (all when no key), and flag repeated lines."""
    import sys
    keys = sys.argv[1:] or sorted(p.stem for p in DIR.glob("*.json"))
    seen: dict[str, str] = {}
    fails = 0
    for k in keys:
        try:
            page = json.loads((DIR / f"{k}.json").read_text())
        except (OSError, ValueError) as e:
            print(f"{k}: cannot read ({e})")
            fails += 1
            continue
        bad = check(page, k)
        for t in texts(page):
            norm = re.sub(r"[^a-z ]", "", t.lower()).strip()
            if len(norm) > 30:
                if norm in seen and seen[norm] != k:
                    bad.append(f"same line as {seen[norm]}: {t[:60]}")
                seen.setdefault(norm, k)
        fails += bool(bad)
        print(f"{k}: " + ("ok · " + " + ".join(b["form"] for b in page["blocks"]) if not bad else "\n  " + "\n  ".join(bad)))
    print(f"{len(keys) - fails} of {len(keys)} pages can print")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    _cli()
