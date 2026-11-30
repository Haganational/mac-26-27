"""The JuiceBox Bi-Daily clip: a vertical Short of the day's episode for the socials (Matthew, Nov 30 2026).

    python -m mac.bidailyclip --out out [--episode 2026-11-30-bi-daily]

The still is the episode's Story art (mac/bidaily_art.py), held from the first frame so previews read as a
cover. The sound opens on Matthew: his cue, Brett's hand-off and the start of his editorial, cut to fit a
Short with the day's brand outro. An episode can name its own window with "clip": [start, end] in seconds.

Writes out/bidaily-<date>.mp4, -thumb.png, .txt and .tags for youtube.py and reels.py (show "bidaily").
"""
from __future__ import annotations

import argparse
import json
import subprocess
from datetime import date, datetime
from zoneinfo import ZoneInfo
from pathlib import Path

from PIL import Image

from . import outro
from .config import ROOT
from .lockcall import EPISODES, SHOW, TIMINGS

W, H, FPS = 1080, 1920, 30
MAX_SECONDS = 59.0
FADE = 0.8
PAGE = "hardwoodbricks.com/" + SHOW["page"]


def episode(ep_id: str | None = None) -> dict:
    """The episode named, else the newest Bi-Daily."""
    eps = [e for e in json.loads(EPISODES.read_text()) if e["id"].endswith("-bi-daily")]
    return next(e for e in eps if e["id"] == ep_id) if ep_id else eps[-1]


def window(ep: dict, secs: float) -> tuple[float, float]:
    """Where the clip starts in the episode: the episode's own "clip", else Matthew's first line."""
    if ep.get("clip"):
        a, b = ep["clip"]
        return float(a), min(float(b) - float(a), secs)
    tfile = TIMINGS / f"{ep['id']}.json"
    rows = json.loads(tfile.read_text()) if tfile.exists() else []
    start = next((r["start"] for r in rows if r["who"] == "matthew"), 0.0)
    return max(0.0, start - 0.3), secs


def description(ep: dict) -> str:
    """Blurb first: reels.py uses the first paragraph as the post's lead line."""
    return f"{ep['blurb']}\n\n{ep['title']}. The whole episode: https://{PAGE}"


def render(ep: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    stem = f"bidaily-{ep['date']}"
    mp4, still = out / f"{stem}.mp4", out / f"{stem}-thumb.png"
    art = ep.get("cover", "").replace("-square.jpg", "-story.jpg")
    Image.open(ROOT / "templates" / art).convert("RGB").resize((W, H), Image.LANCZOS).save(still)
    end = outro.for_day(date.fromisoformat(ep["date"]))
    start, secs = window(ep, round(MAX_SECONDS - outro.seconds(end), 2))
    fc = (f"[1:a]atrim={start}:{start + secs},asetpts=PTS-STARTPTS,afade=t=in:d=0.2,"
          f"afade=t=out:st={secs - FADE}:d={FADE}[a];[0:v]format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(still),
                    "-i", str(ROOT / "templates" / ep["audio"]), "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-t", str(secs), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-tune", "stillimage",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4)], check=True)
    outro.append(mp4, end, W, H, FPS)
    (out / f"{stem}.txt").write_text(description(ep) + "\n")
    (out / f"{stem}.tags").write_text("")
    return mp4


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--episode", default="", help="episode id from data/podcast/episodes.json (blank = newest Bi-Daily)")
    ap.add_argument("--only-today", action="store_true", help="do nothing unless the newest Bi-Daily is today's (ET)")
    a = ap.parse_args()
    ep = episode(a.episode or None)
    if a.only_today and ep["date"] != datetime.now(ZoneInfo("America/New_York")).date().isoformat():
        print(f"bidailyclip: newest Bi-Daily is {ep['date']}, not today's; nothing to post")
        return
    print(f"bidailyclip: {render(ep, Path(a.out))}")


if __name__ == "__main__":
    main()
