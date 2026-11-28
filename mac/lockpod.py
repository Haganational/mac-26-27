"""The Lock Call on YouTube: each full episode as a 16:9 video in the channel's podcast (Matthew, Nov 28 2026).

    python -m mac.lockpod --out out [--episode 2026-11-28] [--upload]

Renders the whole episode over a hold plate: the show's cover beside the day's title and blurb on a
blurred copy of the cover, with a gold waveform that moves with the voices. The first frame is the
full plate, so previews read as a cover. With --upload it goes to the Hardwood Bricks channel
(same YT_* secrets as mac/youtube.py), declared as synthetic media, and is added to the podcast
playlist named like the show. An episode whose title is already on the channel is skipped.

Writes out/lockpod-<id>.mp4 and -thumb.png.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from . import alert
from . import youtube as yt
from .config import ROOT
from .lockcall import EPISODES, SHOW
from .lockclip import CREAM, DISCLOSURE, GAMBLING, GOLD, MUTED, PAGE, _font, balanced

W, H, FPS = 1920, 1080, 15
COVER, LEFT, TOP = 760, 110, 120
TEXT_X = LEFT + COVER + 90
WAVE_W, WAVE_H, WAVE_Y = W - TEXT_X - 110, 150, 700
TAGS = ["The Lock Call", "Tops and Bottoms", "Hardwood Bricks", "mid-major basketball", "college basketball", "picks", "podcast"]


def episode(ep_id: str | None = None) -> dict:
    eps = json.loads(EPISODES.read_text())
    return next(e for e in eps if e["id"] == ep_id) if ep_id else eps[-1]


def plate(ep: dict) -> Image.Image:
    cover = Image.open(ROOT / "templates" / SHOW["cover"]).convert("RGB")
    bg = cover.resize((W, W)).crop((0, (W - H) // 2, W, (W - H) // 2 + H)).filter(ImageFilter.GaussianBlur(45))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (14, 10, 8)), 0.68)
    bg.paste(cover.resize((COVER, COVER), Image.LANCZOS), (LEFT, TOP))
    d = ImageDraw.Draw(bg)
    day = date.fromisoformat(ep["date"])
    kicker = "LOCK CALL BONUS" if ep.get("bonus") else "TODAY'S LOCK CALL"
    d.text((TEXT_X, TOP + 6), kicker, font=_font("BarlowCondensed-SemiBold.ttf", 48), fill=GOLD)
    head = ep["title"].split(": ", 1)[1] if ep.get("bonus") and ": " in ep["title"] else f"{day:%A}, {day:%B} {day.day}"
    y = TOP + 84
    for line in balanced(head, 22)[:2]:
        d.text((TEXT_X, y), line, font=_font("Newsreader-SemiBold.ttf", 84), fill=CREAM)
        y += 98
    y += 26
    for line in balanced(ep["blurb"], 44)[:5]:
        d.text((TEXT_X, y), line, font=_font("Barlow-Regular.ttf", 38), fill=MUTED)
        y += 52
    d.text((TEXT_X, TOP + COVER - 44), PAGE.upper(), font=_font("BarlowCondensed-SemiBold.ttf", 40), fill=GOLD)
    d.text((LEFT, H - 78), f"{DISCLOSURE} {GAMBLING}", font=_font("Barlow-Regular.ttf", 26), fill=MUTED)
    return bg


def description(ep: dict) -> str:
    return (f"{ep['blurb']}\n\n{SHOW['title']}: the daily show from The Window at Hardwood Bricks. "
            f"Picks, the board and the Big Mid: https://{PAGE}\n\n{DISCLOSURE} {GAMBLING}\n\n#Midmaxxing #CollegeBasketball #Podcast")


def render(ep: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    stem = f"lockpod-{ep['id']}"
    mp4, still = out / f"{stem}.mp4", out / f"{stem}-thumb.png"
    plate(ep).save(still)
    fc = (f"[1:a]asplit[a][w0];[w0]volume=2.5[w];"
          f"[w]showwaves=s={WAVE_W}x{WAVE_H}:mode=cline:draw=full:rate={FPS}:colors=#E8B64A:scale=cbrt,format=rgba,"
          f"colorchannelmixer=aa=0.9[wave];[0:v][wave]overlay={TEXT_X}:{WAVE_Y}:shortest=1,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(still),
                    "-i", str(ROOT / "templates" / ep["audio"]), "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                    "-t", str(ep["seconds"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                    "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4)], check=True)
    return mp4


def body(ep: dict, privacy: str) -> dict:
    return {"snippet": {"title": ep["title"][:100], "description": description(ep).replace("<", "").replace(">", "")[:5000],
                        "tags": TAGS, "categoryId": yt.SPORTS, "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": privacy if privacy in ("public", "unlisted", "private") else "public",
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}}


def podcast_playlist(token: str) -> str | None:
    """The channel playlist named like the show (the podcast made in YouTube Studio)."""
    items = yt._call(f"{yt.API}/playlists?part=snippet&mine=true&maxResults=50", token)[0].get("items", [])
    return next((p["id"] for p in items if p["snippet"]["title"].strip() == SHOW["title"]), None)


def upload(ep: dict, mp4: Path, token: str, privacy: str) -> str | None:
    meta = body(ep, privacy)
    if yt.already_up(token, meta["snippet"]["title"]):
        print(f"youtube: {meta['snippet']['title']!r} is already on the channel, not uploading again")
        return None
    _, head = yt._call(f"{yt.UPLOAD}/videos?uploadType=resumable&part=snippet,status", token, json.dumps(meta).encode())
    vid = yt._call(head.get("Location") or head.get("location"), token, mp4.read_bytes(), "video/mp4", "PUT")[0]["id"]
    print(f"youtube: uploaded https://youtu.be/{vid}")
    for label, step in (("thumbnail", lambda: yt._call(f"{yt.UPLOAD}/thumbnails/set?videoId={vid}&uploadType=media", token,
                                                        mp4.with_name(mp4.stem + "-thumb.png").read_bytes(), "image/png")),
                        ("podcast playlist", lambda: _add(token, vid))):
        try:
            step()
        except Exception as e:  # noqa: BLE001  extras must not fail the upload
            print(f"::warning::youtube: {label} not set ({e})")
    return vid


def _add(token: str, vid: str) -> None:
    pl = podcast_playlist(token)
    if not pl:
        raise LookupError(f"no playlist named {SHOW['title']!r}")
    yt._call(f"{yt.API}/playlistItems?part=snippet", token,
             json.dumps({"snippet": {"playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode())
    print(f"youtube: added to the podcast playlist {pl}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--episode", default="")
    ap.add_argument("--upload", action="store_true")
    a = ap.parse_args()
    ep = episode(a.episode.strip() or None)
    mp4 = render(ep, Path(a.out))
    print("wrote", mp4)
    if not a.upload:
        return
    cid, secret, refresh = (os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        print("::warning::YouTube upload skipped: the YT_* secrets are not set")
        return
    try:
        upload(ep, mp4, yt.access_token(cid, secret, refresh), os.environ.get("YT_PRIVACY", "").strip() or "public")
    except urllib.error.HTTPError as e:
        alert.send("The Lock Call did not upload to YouTube", f"YouTube answered {e.code}: {e.read().decode(errors='replace')[:600]}")
        sys.exit(1)
    except Exception as e:  # noqa: BLE001
        alert.send("The Lock Call did not upload to YouTube", repr(e))
        sys.exit(1)


if __name__ == "__main__":
    main()
