"""Town photos on the magazine covers of the front-page newsstand (Matthew, Dec 4 2026).

Each conference weekly wears a faded photo of one of its college towns. The town changes when that magazine's
new issue lands, so a town holds the cover for a week. An issue can name its town with "cover_town" (a town slug
like "athens-oh") when it carries an evergreen story about the place; otherwise the cover walks through the
conference's towns that have a photo, one per edition.

data/covers/covers.json lists the photos: {"photos": {"<town slug>": {"file", "town", "title", "year", "credit",
"source"}}}; a photo of
the paper's home city carries "league" so it can run even when no school of ours plays there. Every photo is public domain or free-licensed and credited; the files are templates/static/covers/<file>.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import SHARED_DIR

DATA = SHARED_DIR / "covers" / "covers.json"


def load(path: Path | None = None) -> dict[str, dict[str, Any]]:
    try:
        return json.loads((path or DATA).read_text()).get("photos") or {}
    except (OSError, ValueError):
        return {}


def pick(lg: Any, issue: dict[str, Any] | None, photos: dict[str, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """This week's cover photo for a league's magazine, or None when none of its towns has one yet."""
    from . import towns
    photos = load() if photos is None else photos
    if not photos:
        return None
    slugs: list[str] = [s for s, p in photos.items() if p.get("league") == lg.key]  # the paper's home city leads
    for t in lg.teams:
        tl = towns.team_link(t.key)
        slug = tl["href"].rsplit("/", 1)[-1][:-5] if tl else ""
        if slug and slug in photos and slug not in slugs:
            slugs.append(slug)
    named = (issue or {}).get("cover_town")
    if named in photos:
        slug = named
    elif slugs:
        slug = slugs[int((issue or {}).get("edition") or 0) % len(slugs)]
    else:
        return None
    return {"slug": slug, **photos[slug], "src": f"static/covers/{photos[slug]['file']}"}
