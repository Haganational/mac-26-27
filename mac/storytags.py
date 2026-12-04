"""Tags on Fieldhouse Notes and articles (Matthew, Dec 4 2026: "Let's tag them appropriately. Not for who we are
today. But for where we are going").

Every dispatch is tagged with the people, teams and conference it names, with no work from the author:
the tagger reads the headline and the body and looks for names it knows (every team and head coach in all 27
conferences, every player an edition's search lists, and data/storytags/extra.json for people the live data no longer
lists). "tags: A, B" in a dispatch's front matter adds more; a name the tagger does not know becomes a plain topic.

Each tag with at least one story gets a page, tags/<slug>.html, that collects those stories and links to the
team, player or conference page. Search engines get one address per person, and a path from it to every story.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .config import LEAGUES, SEARCH, SHARED_DIR, SITE_BASE, SITE_NOINDEX, SITE_ROOT, TEMPLATES_DIR

ET = ZoneInfo("America/New_York")
FOLDER = "tags"
EXTRA = SHARED_DIR / "storytags" / "extra.json"
COACHES = SHARED_DIR / "coaches.json"
ORDER = {"Coach": 0, "Player": 1, "Team": 2, "Conference": 3, "Topic": 4}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _tag(name: str, kind: str, sub: str = "", href: str = "", league: str = "", match: tuple[str, ...] = (),
         near: tuple[str, ...] = ()) -> dict[str, Any]:
    return {"name": name, "kind": kind, "slug": slug(name), "sub": sub, "href": href, "league": league,
            "match": match or (name,), "near": near}


@lru_cache(maxsize=4)
def vocabulary(site_root: Path | None = None) -> tuple[dict[str, Any], ...]:
    """Every name the tagger knows. Players come from the editions already built under site_root, so a build
    with no site yet simply knows no players."""
    site_root = site_root or SITE_ROOT
    out: list[dict[str, Any]] = []
    for x in (_read(EXTRA).get("tags") or []):
        if x.get("name"):
            out.append(_tag(x["name"], x.get("kind") or "Topic", x.get("sub") or "", x.get("href") or "", x.get("league") or ""))
    coaches = _read(COACHES).get("coaches") or {}
    for lg in LEAGUES.values():
        out.append(_tag(lg.name, "Conference", f"{len(lg.teams)} teams", f"{lg.path}index.html", lg.key, match=(lg.name,)))
        for t in lg.teams:
            # A team's short name ("Ohio", "Buffalo") is also a place, so it only counts inside its own edition.
            out.append(_tag(t.name, "Team", lg.short, f"{lg.path}teams/{t.key}.html", lg.key, match=(t.name,), near=(t.short,)))
            c = (coaches.get(t.key) or {}).get("name")
            if c:
                out.append(_tag(c, "Coach", f"{t.short} head coach", f"{lg.path}teams/{t.key}.html", lg.key))
        for it in (_read(site_root / lg.path / "search.json").get("items") or []):
            if it.get("k") == "Player" and it.get("t") and it.get("u") and len(it["t"].split()) > 1:
                out.append(_tag(it["t"], "Player", (it.get("s") or "").split(" · ")[0], lg.path + it["u"], lg.key))
    seen: set[str] = set()
    return tuple(t for t in out if not (t["slug"] in seen or seen.add(t["slug"])))  # first wins: extra.json, then coaches


def _has(text: str, name: str, place: bool = False) -> bool:
    """The name as whole words. place=True skips "Athens, Ohio": a short team name after a comma is a state or city."""
    return re.search(rf"{'(?<!, )' if place else ''}(?<!\w){re.escape(name)}(?!\w)", text) is not None


def detect(meta: dict[str, str], body: str, league: str = "mac", site_root: Path | None = None) -> list[dict[str, Any]]:
    """The tags on one dispatch, people first. Each is {name, kind, slug, sub, href}."""
    vocab = vocabulary(site_root)
    text = f"{meta.get('title') or ''}\n{body}"
    filed = {k.strip() for k in (meta.get("team") or "").split(",") if k.strip()}
    m = re.match(r"/(?:[\w-]+/)?teams/([\w-]+)\.html", (meta.get("ref") or "").split("|")[0].strip())
    if m:
        filed.add(m.group(1))
    found: dict[str, dict[str, Any]] = {}
    for t in vocab:
        hit = any(_has(text, n) for n in t["match"])
        if not hit and t["kind"] == "Team" and t["league"] == league:
            hit = any(_has(text, n, place=True) for n in t["near"]) or t["href"].rsplit("/", 1)[-1][:-5] in filed
        if hit:
            found[t["slug"]] = t
    by_name = {t["name"].lower(): t for t in vocab}
    for raw in (meta.get("tags") or "").split(","):
        name = raw.strip()
        if name:
            t = by_name.get(name.lower()) or _tag(name, "Topic")
            found.setdefault(t["slug"], t)
    if found and league in LEAGUES and (meta.get("filing") or "").lower() != "none":
        lg = LEAGUES[league]
        found.setdefault(slug(lg.name), by_name[lg.name.lower()])
    tags = sorted(found.values(), key=lambda t: (ORDER.get(t["kind"], 9), t["name"]))
    return [{k: t[k] for k in ("name", "kind", "slug", "sub", "href")} for t in tags if t["slug"]]


def collect(site_root: Path | None = None) -> list[dict[str, Any]]:
    """Every tag that has a story, each with its stories, newest first."""
    from . import notes
    site_root = site_root or SITE_ROOT
    tags: dict[str, dict[str, Any]] = {}
    if not notes.NOTES_DIR.exists():
        return []
    for path in sorted(notes.NOTES_DIR.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        meta, body = notes.parse(path.read_text(encoding="utf-8"))
        if not body or meta.get("draft", "").lower() in ("true", "yes", "1"):
            continue
        lg = LEAGUES.get((meta.get("league") or "mac").lower())
        if lg is None:
            continue
        article = (meta.get("format") or "").lower() == "article"
        words = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", body)).strip().split()
        story = {"title": meta.get("title") or "From the fieldhouse", "league": lg.short,
                 "href": f"{lg.path}articles/{path.stem}.html" if article else f"{lg.path}notes.html#n-{path.stem}",
                 "published": notes._published(meta, path.stem), "date": meta.get("date") or path.stem[:10],
                 "dek": " ".join(words[:40]) + ("…" if len(words) > 40 else ""), "author": meta.get("author") or ""}
        for t in detect(meta, body, lg.key, site_root):
            tags.setdefault(t["slug"], {**t, "stories": []})["stories"].append(story)
    for t in tags.values():
        t["stories"].sort(key=lambda s: s["published"], reverse=True)
    return sorted(tags.values(), key=lambda t: (ORDER.get(t["kind"], 9), t["name"]))


def json_ld(t: dict[str, Any], base: str = SITE_BASE) -> dict[str, Any]:
    about: dict[str, Any] = {"@type": {"Coach": "Person", "Player": "Person", "Team": "SportsTeam",
                                       "Conference": "SportsOrganization"}.get(t["kind"], "Thing"), "name": t["name"]}
    if t["href"]:
        about["url"] = base + t["href"]
    return {"@context": "https://schema.org", "@type": "CollectionPage", "@id": f"{base}{FOLDER}/{t['slug']}.html",
            "url": f"{base}{FOLDER}/{t['slug']}.html", "name": f"{t['name']}: news and notes", "about": about,
            "isPartOf": {"@id": base + "#site"},
            "mainEntity": {"@type": "ItemList", "numberOfItems": len(t["stories"]), "itemListElement": [
                {"@type": "ListItem", "position": i + 1, "name": s["title"], "url": base + s["href"]}
                for i, s in enumerate(t["stories"])]}}


def sitemap(tags: list[dict[str, Any]], base: str = SITE_BASE) -> str:
    urls = "".join(f"<url><loc>{base}{FOLDER}/{t['slug']}.html</loc><lastmod>{t['stories'][0]['published'][:10]}</lastmod></url>" for t in tags)
    return ('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"<url><loc>{base}{FOLDER}/</loc></url>{urls}</urlset>\n")


def build(site_root: Path | None = None, base: str = SITE_BASE, eds: list[dict[str, Any]] | None = None,
          now: datetime | None = None) -> list[dict[str, Any]]:
    site_root = site_root or SITE_ROOT
    now = now or datetime.now(timezone.utc)
    vocabulary.cache_clear()  # every edition is built by now, so the players are all there
    tags = collect(site_root)
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html"]))
    env.globals["search"] = SEARCH
    out = site_root / FOLDER
    out.mkdir(parents=True, exist_ok=True)
    common = dict(eds=eds or [], base=base, noindex=SITE_NOINDEX, built=now.astimezone(ET).strftime("%B %-d, %Y"))
    tpl = env.get_template("tag.html")
    for t in tags:
        (out / f"{t['slug']}.html").write_text(tpl.render(tag=t, ld_json=json.dumps(json_ld(t, base)).replace("</", "<\\/"), **common))
    groups = [{"kind": k, "tags": [t for t in tags if t["kind"] == k]} for k in ORDER if any(t["kind"] == k for t in tags)]
    (out / "index.html").write_text(env.get_template("tags.html").render(groups=groups, n=len(tags), **common))
    (out / "sitemap.xml").write_text(sitemap(tags, base))
    return tags


if __name__ == "__main__":
    for t in build():
        print(f"{t['kind']:<11}{t['name']}: {len(t['stories'])}")
