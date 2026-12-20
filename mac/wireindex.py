"""The wire desk: an index of every wire service story we run (hardwoodbricks.com/wire/).

Matthew, Dec 20 2026: "can we start an article index for our wire service articles... We have AAO now, might add
one". Every dispatch with `wire: <key>` (mac/wire.py files AAO's as `wire: aao`) is listed newest first on
wire/index.html, grouped by service, and each service gets its own page, wire/<key>.html. A second service only needs
an entry in SERVICES and `wire: <its key>` on its stories; an unknown key still gets listed under its own name.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any
from xml.sax.saxutils import escape

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import SITE_BASE, SITE_NOINDEX, TEMPLATES_DIR
from .notes import NOTES_DIR, href_of, parse

FOLDER = "wire"
ET = __import__("zoneinfo").ZoneInfo("America/New_York")

# key -> how the service is named and described. Add the next service here.
SERVICES: dict[str, dict[str, str]] = {
    "aao": {"name": "AAO News Service",
            "about": "An outside news service filing history, venue and game stories on the mid-major schools we cover. "
                     "Every story is checked against its sources before it runs and carries the AAO credit."},
}


def service(key: str) -> dict[str, str]:
    return {"key": key, **SERVICES.get(key, {"name": key.upper(), "about": ""})}


def _teams() -> dict[tuple[str, str], str]:
    from .config import LEAGUES
    return {(lg.key, t.key): t.short for lg in LEAGUES.values() for t in lg.teams}


def _leagues() -> dict[str, tuple[str, str]]:
    from .config import LEAGUES
    return {lg.key: (lg.short if hasattr(lg, "short") else lg.name, lg.path) for lg in LEAGUES.values()}


def collect(notes_dir: Path | None = None) -> list[dict[str, Any]]:
    """Every published wire story, newest first."""
    notes_dir = notes_dir or NOTES_DIR
    teams, leagues = _teams(), _leagues()
    out = []
    for path in sorted(notes_dir.glob("*.md")):
        meta, body = parse(path.read_text(encoding="utf-8"))
        key = (meta.get("wire") or "").strip().lower()
        if not key or not body or (meta.get("draft") or "").lower() in ("true", "yes", "1"):
            continue
        lk = (meta.get("league") or "mac").lower()
        lname, lpath = leagues.get(lk, (lk.upper(), f"{lk}/"))
        team = (meta.get("team") or "").split(",")[0].strip()
        first = next((p for p in body.split("\n\n") if p.strip() and not p.lstrip().startswith(("*", "!", "#"))), "")
        dek = next((p.strip().strip("*") for p in body.split("\n\n") if p.strip().startswith("*") and not p.strip().startswith("**")), "")
        plain = re.sub(r"\s+", " ", re.sub(r"\]\([^)]*\)|[\[\]*_#>]", "", dek or first)).strip()
        # the story's own dateline lead ("FLORENCE, Ala. •", "KANSAS CITY, Mo., Dec. 19, 2026 —") is already in the slug
        plain = re.sub(r"^[A-Z][A-Z .'’-]+(?:, [A-Z][A-Za-z.]*)?\.?(?:, [A-Z][a-z]{2}\.? \d{1,2}, \d{4})?\s*[•—–]\s*", "", plain)
        out.append({
            "slug": path.stem, "service": key, "title": meta.get("title") or path.stem,
            "date": meta.get("date") or path.stem[:10], "sort": path.stem,
            "href": lpath + href_of(meta, path.stem),
            "league": lk, "league_name": lname, "league_href": lpath + "index.html" if lpath else "mac/index.html",
            "team": teams.get((lk, team), ""), "team_href": (lpath + f"teams/{team}.html") if team else "",
            "dateline": (meta.get("dateline") or "").split("·")[0].strip(),
            "dek": plain[:220] + ("…" if len(plain) > 220 else ""),
        })
    out.sort(key=lambda s: (s["date"], s["sort"]), reverse=True)
    return out


def _pretty(d: str) -> str:
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b. %-d, %Y").replace("May.", "May")
    except ValueError:
        return d


def sitemap(stories: list[dict[str, Any]], keys: list[str], base: str) -> str:
    urls = [f"{base}{FOLDER}/"] + [f"{base}{FOLDER}/{k}.html" for k in keys]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{escape(u)}</loc></url>\n" for u in urls) + "</urlset>\n")


def build(site_root: Path, base: str = SITE_BASE, eds: list[dict[str, Any]] | None = None,
          now: datetime | None = None, notes_dir: Path | None = None) -> list[dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    stories = collect(notes_dir)
    for s in stories:
        s["pretty_date"] = _pretty(s["date"])
    keys = list(dict.fromkeys([k for k in SERVICES] + [s["service"] for s in stories]))
    groups = [{**service(k), "stories": [s for s in stories if s["service"] == k]} for k in keys]
    groups = [g for g in groups if g["stories"]]
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    out = site_root / FOLDER
    out.mkdir(parents=True, exist_ok=True)
    common = dict(eds=eds or [], base=base, noindex=SITE_NOINDEX, built=now.astimezone(ET).strftime("%B %-d, %Y"),
                  services=groups)
    tpl = env.get_template("wire.html")

    def ld(name: str, url: str, items: list[dict[str, Any]]) -> str:
        return json.dumps({"@context": "https://schema.org", "@type": "CollectionPage", "name": name, "url": url,
                           "mainEntity": {"@type": "ItemList", "itemListElement": [
                               {"@type": "ListItem", "position": i + 1, "url": base + s["href"], "name": s["title"]}
                               for i, s in enumerate(items[:100])]}}).replace("</", "<\\/")

    (out / "index.html").write_text(tpl.render(page=None, groups=groups, n=len(stories),
                                               ld_json=ld("Wire desk", f"{base}{FOLDER}/", stories), **common))
    for g in groups:
        (out / f"{g['key']}.html").write_text(tpl.render(page=g, groups=[g], n=len(g["stories"]),
                                                         ld_json=ld(g["name"], f"{base}{FOLDER}/{g['key']}.html", g["stories"]),
                                                         **common))
    (out / "sitemap.xml").write_text(sitemap(stories, [g["key"] for g in groups], base))
    return stories


if __name__ == "__main__":
    for s in collect():
        print(s["date"], s["service"], s["league"], s["team"], s["title"])
