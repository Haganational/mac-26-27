"""Anchor Cards (Matthew, Dec 14 2026: "Spinning card, glossy, complete a set").

Every Hardwood Bricks anchor gets a trading card: the portrait on a holo field in team colors on the front, the
bio, catchphrase, rival and a hot take on the back. Readers open one pack a day on cards.html and keep what they
pull in the browser (localStorage, nothing on a server). Pull one anchor from each of the 27 conferences ("The 27")
and the Golden Brick, a one-of-one card, is theirs.

Card numbers run by conference (short name A to Z), then school A to Z, so a conference's cards sit together in
the binder. The roster, bios and catchphrases are canon (data/anchors.json, anchor_dossiers.json, anchor_color.json).
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from . import anchors
from .leagues import ALL

BIO_MAX = 420  # characters on the card back; longer bios stop at the last full sentence that fits
SERIES = "2026-27 Anchor Series"


def _ink(bg: str) -> str:
    from .site_chrome import ink_on
    try:
        return ink_on(bg)
    except (ValueError, IndexError):
        return "#ffffff"


def trim(text: str, limit: int = BIO_MAX) -> str:
    """Whole sentences up to the limit; one long first sentence is cut at a word with an ellipsis."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= limit:
        return text
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    return out or text[:limit].rsplit(" ", 1)[0] + "…"


def homer_records(site_root: Path | None) -> dict[str, dict[str, Any]]:
    """Each anchor's Homer Ledger (they back their own school every night it plays) for the stat line on the back."""
    if site_root is None:
        return {}
    from . import den_connect, pickem
    try:
        ledgers = [x for p in sorted(den_connect.LEDGER_DIR.glob("*.json")) for x in [pickem._load(p)] if x]
        results = {p.stem.removeprefix("results-"): r for p in (Path(site_root) / "den").glob("results-*.json") for r in [pickem._load(p)] if r}
        return {r["key"]: r for r in den_connect.standings(ledgers, results)["homer"]}
    except (OSError, ValueError, KeyError):
        return {}


def deck(homer: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Every anchor with a portrait, numbered 1..N in binder order."""
    roster, colors, doss = anchors.roster(), anchors.color(), anchors.dossiers()
    school = {t.key: t.short for lg in ALL.values() for t in lg.teams}
    rows = []
    for lg in sorted(ALL.values(), key=lambda lg: lg.short.lower()):
        for t in sorted(lg.teams, key=lambda t: t.short.lower()):
            a = roster.get(t.key)
            if not a or anchors.portrait(t.key) is None:
                continue
            c, d = colors.get(t.key, {}), doss.get(t.key, {})
            takes = d.get("hot_takes") or []
            rows.append({
                "k": t.key, "n": a["name"], "s": t.short, "lg": lg.key, "c": t.color, "c2": t.color2, "i": _ink(t.color),
                "age": a.get("age", ""), "catch": c.get("catch", ""), "off": c.get("signoff", ""),
                "rival": school.get(c.get("rival", ""), ""), "bio": trim(d.get("bio", "")),
                "take": takes[0] if takes else "", "href": f"{lg.path}teams/{t.key}.html"})
            h = (homer or {}).get(t.key)
            if h and h.get("games"):
                rows[-1]["hw"], rows[-1]["hl"] = h["wins"], h["games"] - h["wins"]
    for i, r in enumerate(rows, 1):
        r["no"] = i
    return rows


def conferences(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The 27 slots, in binder order, with how many cards each conference has."""
    have: dict[str, int] = {}
    for r in rows:
        have[r["lg"]] = have.get(r["lg"], 0) + 1
    return [{"k": lg.key, "short": lg.short, "name": lg.name, "n": have.get(lg.key, 0)}
            for lg in sorted(ALL.values(), key=lambda lg: lg.short.lower()) if have.get(lg.key)]


def page_context(site_root: Path | None = None) -> dict[str, Any] | None:
    rows = deck(homer_records(site_root))
    if not rows:
        return None
    confs = conferences(rows)
    return {"cards": rows, "confs": confs, "total": len(rows), "series": SERIES,
            "set_json": json.dumps({"cards": rows, "confs": confs}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")}


def build(env: Any, site_root: Path, **common: Any) -> int:
    """Write site/cards.html. Portraits and head crops are already published under den/anchors/ by the Den build."""
    ctx = page_context(site_root)
    if not ctx:
        return 0
    (Path(site_root) / "cards.html").write_text(env.get_template("cards.html").render(**ctx, **common))
    return ctx["total"]
