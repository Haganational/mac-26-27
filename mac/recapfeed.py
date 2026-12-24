"""Getting new game pages in front of Google quickly.

Matthew, Dec 23 2026: a recap published that afternoon was "unknown to Google" in Search Console. Google
read our sitemaps only every three or four days, the news sitemaps hold two days, and just 9 of our 57
sitemaps had ever been submitted. Two root files fix the plumbing:

  sitemap-index.xml  one address that lists every edition's sitemap (submit once in Search Console)
  recaps.xml         an Atom feed of the newest game pages across all editions, newest first. Google reads
                     Atom feeds as sitemaps and polls them far more often; the feed names a WebSub hub and
                     `ping()` tells that hub when the feed has something new.

Both are built from the edition sitemaps already on disk, so they can never list a page the sitemaps hide.
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import DATA_DIR, SITE_BASE, SITE_NOINDEX, SITE_ROOT

HUB = "https://pubsubhubbub.appspot.com/"
FEED = "recaps.xml"
INDEX = "sitemap-index.xml"
LIMIT = 300  # entries in the feed: several days of finals in season
STATE = DATA_DIR / "indexnow" / "feed-ping.json"

_URL = re.compile(r"<url><loc>([^<]+)</loc><lastmod>([^<]+)</lastmod></url>")
_GAME = re.compile(r"/games/\d+\.html$")
_TITLE = re.compile(r"<title>(.*?)</title>", re.S)


def _sitemaps(site_root: Path) -> list[Path]:
    return sorted(p for p in site_root.rglob("sitemap.xml")) + sorted(site_root.rglob("news-sitemap.xml"))


def entries(site_root: Path, base: str = SITE_BASE, limit: int = LIMIT) -> list[dict[str, str]]:
    """The newest game pages by their own lastmod: [{url, updated, title}]."""
    found: dict[str, str] = {}
    for sm in site_root.rglob("sitemap.xml"):
        try:
            text = sm.read_text()
        except OSError:
            continue
        for url, lm in _URL.findall(text):
            url = html.unescape(url)
            if _GAME.search(url) and url.startswith(base) and lm > found.get(url, ""):
                found[url] = lm
    out = []
    for url, lm in sorted(found.items(), key=lambda kv: kv[1], reverse=True)[:limit]:
        try:
            m = _TITLE.search((site_root / url[len(base):]).read_text(errors="ignore")[:6000])
        except OSError:
            m = None
        if m:
            out.append({"url": url, "updated": lm, "title": html.unescape(m.group(1).strip())})
    return out


def atom(items: list[dict[str, str]], base: str = SITE_BASE, name: str = "Hardwood Bricks") -> str:
    newest = items[0]["updated"] if items else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = "".join(
        f'<entry><id>{html.escape(i["url"])}</id><title>{html.escape(i["title"])}</title>'
        f'<link href="{html.escape(i["url"])}"/><updated>{html.escape(i["updated"])}</updated></entry>' for i in items)
    return ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">'
            f'<id>{base}{FEED}</id><title>{html.escape(name)}: game recaps and previews</title>'
            f'<link rel="self" href="{base}{FEED}"/><link rel="hub" href="{HUB}"/><link href="{base}"/>'
            f'<author><name>{html.escape(name)}</name></author><updated>{html.escape(newest)}</updated>{rows}</feed>\n')


def index(site_root: Path, base: str = SITE_BASE) -> str:
    rows = "".join(f"<sitemap><loc>{html.escape(base + p.relative_to(site_root).as_posix())}</loc></sitemap>"
                   for p in _sitemaps(site_root))
    return f'<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</sitemapindex>\n'


def build(site_root: Path | None = None, base: str = SITE_BASE, name: str = "Hardwood Bricks") -> dict[str, int]:
    site_root = site_root or SITE_ROOT
    items = entries(site_root, base)
    (site_root / FEED).write_text(atom(items, base, name))
    maps = index(site_root, base)
    (site_root / INDEX).write_text(maps)
    return {"feed": len(items), "sitemaps": maps.count("<sitemap>")}


def ping(site_root: Path | None = None, base: str = SITE_BASE, post: Any = None) -> dict[str, Any]:
    """Tell the WebSub hub the live feed changed. Runs each collect; the hub fetches the feed that is live,
    which is the previous run's, so we ping when THIS build's newest entry differs from the last one pinged
    and remember it only after the next run has had time to deploy it (one run of lag, like IndexNow)."""
    if SITE_NOINDEX:
        return {"skipped": "noindex"}
    site_root = site_root or SITE_ROOT
    try:
        state = json.loads(STATE.read_text())
    except (OSError, ValueError):
        state = {}
    try:
        m = re.search(r"<entry><id>([^<]+)</id>.*?<updated>([^<]+)</updated>", (site_root / FEED).read_text())
    except OSError:
        m = None
    newest = f"{m.group(1)} {m.group(2)}" if m else ""
    out: dict[str, Any] = {"newest": newest}
    pending = state.get("pending", "")
    if pending and pending != state.get("pinged", ""):  # last run's build is live now: announce it
        if post is None:
            import requests
            post = requests.post
        try:
            r = post(HUB, data={"hub.mode": "publish", "hub.url": f"{base}{FEED}"}, timeout=20)
            out["code"] = r.status_code
            if r.status_code in (200, 202, 204):
                state["pinged"] = pending
        except Exception as exc:  # noqa: BLE001 - a ping must never fail the run
            out["error"] = str(exc)[:120]
    state["pending"] = newest
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state))
    return out


if __name__ == "__main__":
    print("recap feed ping:", ping())
    sys.exit(0)
