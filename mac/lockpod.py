"""The Lock Call on YouTube: each full episode as a 16:9 video in the channel's podcast (Matthew, Nov 28 2026).

    python -m mac.lockpod --out out [--episode 2026-11-28] [--upload]

Renders the whole episode over a hold plate: the show's cover beside the day's title and blurb on a
blurred copy of the cover. Under the blurb the four anchors' faces sit in a row and the one talking
lights up (from data/podcast/timings/<id>.json, written at publish), and a row of basketballs bounces
with the sound. The first frame is the full plate, so previews read as a cover. With --upload it goes to the Hardwood Bricks channel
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

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import alert
from . import youtube as yt
from .config import ROOT
from .lockcall import EPISODES, SHOW, TIMINGS
from .lockclip import CREAM, DISCLOSURE, GAMBLING, GOLD, MUTED, PAGE, _font, balanced

W, H, FPS = 1920, 1080, 24
COVER, LEFT, TOP = 760, 110, 96
TEXT_X = LEFT + COVER + 90
PX, PY, PW, PH = TEXT_X, 506, 850, 356  # the live panel: the four faces above, the bouncing balls below
FACE_Y, FACE_GAP, FACE_OFF, FACE_ON = 96, 212, 132, 180
BALLS, BALL, FLOOR, BOUNCE, LAG = 14, 44, PH - 6, 76, 0.055
TAGS = ["The Lock Call", "Tops and Bottoms", "Hardwood Bricks", "mid-major basketball", "college basketball", "picks", "podcast"]
CAST = (("leslie", "leslie", "LESLIE PHYLLIS"), ("brett", "brett", "BRETT BUSBERGER"),
        ("merv", "merv", "MERV CRUTCH"), ("edwin", "shark", "EDWIN \"THE SHARK\" SINCLAIR"))  # voice key, portrait, name
ART = ROOT / "templates" / "static" / "art" / "tops"
ORANGE, SEAM = (224, 112, 38), (48, 26, 14)


def episode(ep_id: str | None = None) -> dict:
    eps = json.loads(EPISODES.read_text())
    return next(e for e in eps if e["id"] == ep_id) if ep_id else eps[-1]


def plate(ep: dict) -> Image.Image:
    """The still part of every frame; the faces and the balls are drawn over it, so it also works as the thumbnail."""
    cover = Image.open(ROOT / "templates" / SHOW["cover"]).convert("RGB")
    bg = cover.resize((W, W)).crop((0, (W - H) // 2, W, (W - H) // 2 + H)).filter(ImageFilter.GaussianBlur(45))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (14, 10, 8)), 0.68)
    bg.paste(cover.resize((COVER, COVER), Image.LANCZOS), (LEFT, TOP))
    d = ImageDraw.Draw(bg)
    day = date.fromisoformat(ep["date"])
    kicker = "LOCK CALL BONUS" if ep.get("bonus") else "TODAY'S LOCK CALL"
    d.text((TEXT_X, TOP + 6), kicker, font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 48), fill=GOLD)
    head = ep["title"].split(": ", 1)[1] if ep.get("bonus") and ": " in ep["title"] else f"{day:%A}, {day:%B} {day.day}"
    y = TOP + 78
    for line in balanced(head, 22)[:2]:
        d.text((TEXT_X, y), line, font=_font("ZillaSlab-SemiBold.ttf", 84), fill=CREAM)
        y += 98
    y += 18
    for line in balanced(ep["blurb"], 52)[:4]:
        d.text((TEXT_X, y), line, font=_font("SofiaSans-Regular.ttf", 36), fill=MUTED)
        y += 48
    d.text((LEFT, TOP + COVER + 26), PAGE.upper(), font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 40), fill=GOLD)
    d.text((LEFT, H - 70), f"{DISCLOSURE} {GAMBLING}", font=_font("SofiaSans-Regular.ttf", 26), fill=MUTED)
    return bg


def description(ep: dict) -> str:
    return (f"{ep['blurb']}\n\n{SHOW['title']}: the daily show from The Window at Hardwood Bricks. "
            f"Picks, the board and the Big Mid: https://{PAGE}\n\n{ep.get('disclosure', DISCLOSURE)} {GAMBLING}\n\n#Midmaxxing #CollegeBasketball #Podcast")


def _ball(size: int) -> Image.Image:
    """A basketball: drawn large and scaled down so the seams stay smooth."""
    n = size * 4
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse((2, 2, n - 3, n - 3), fill=ORANGE, outline=SEAM, width=n // 22)
    w = n // 26
    d.line((n // 2, 2, n // 2, n - 3), fill=SEAM, width=w)
    d.line((2, n // 2, n - 3, n // 2), fill=SEAM, width=w)
    d.arc((-n * 0.42, 2, n * 0.30, n - 3), -62, 62, fill=SEAM, width=w)
    d.arc((n * 0.70, 2, n * 1.42, n - 3), 118, 242, fill=SEAM, width=w)
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).ellipse((2, 2, n - 3, n - 3), fill=255)
    im.putalpha(mask)
    return im.resize((size, size), Image.LANCZOS)


def _face(key: str, size: int, lit: float) -> Image.Image:
    """A round portrait; lit 0 is dimmed, 1 is full with a gold ring."""
    src = Image.open(ART / f"{key}.webp").convert("RGB").resize((size, size), Image.LANCZOS)
    src = Image.blend(Image.new("RGB", src.size, (14, 10, 8)), src, 0.42 + 0.58 * lit)
    big = Image.new("L", (size * 3, size * 3), 0)
    ImageDraw.Draw(big).ellipse((0, 0, size * 3 - 1, size * 3 - 1), fill=255)
    out = src.convert("RGBA")
    out.putalpha(big.resize((size, size), Image.LANCZOS))
    ring = max(2, round(2 + 5 * lit))
    ImageDraw.Draw(out).ellipse((1, 1, size - 2, size - 2), outline=tuple(round(m + (g - m) * lit) for m, g in zip((90, 80, 66), GOLD)), width=ring)
    return out


def loudness(audio: Path, frames: int) -> np.ndarray:
    """How loud the episode is at each video frame, 0 to 1."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768
    step = 8000 // FPS
    pcm = np.pad(pcm, (0, max(0, frames * step - len(pcm))))[: frames * step].reshape(frames, step)
    rms = np.sqrt((pcm ** 2).mean(axis=1))
    return np.clip(np.cbrt(rms / max(float(np.percentile(rms, 98)), 1e-6)), 0, 1)


def speaker_at(timings: list[dict], t: float) -> str | None:
    return next((r["who"] for r in timings if r["start"] - 0.15 <= t <= r["end"] + 0.25), None)


def panel_frames(ep: dict, frames: int, loud: np.ndarray, timings: list[dict]):
    """Yield the live panel for every frame, as RGBA bytes."""
    ball = _ball(BALL)
    name_font = _font("SofiaSansExtraCondensed-SemiBold.ttf", 30)
    lit = {k: 0.0 for k, _, _ in CAST}
    cache: dict[tuple[str, int], Image.Image] = {}
    xs = [FACE_GAP // 2 + i * FACE_GAP for i in range(len(CAST))]
    step = (PW - BALL) / (BALLS - 1)
    for f in range(frames):
        t = f / FPS
        who = speaker_at(timings, t)
        im = Image.new("RGBA", (PW, PH), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for (key, art, name), cx in zip(CAST, xs):
            lit[key] += ((1.0 if key == who else 0.0) - lit[key]) * 0.3
            q = round(lit[key] * 8)  # nine sizes are plenty and keep the cache small
            if (art, q) not in cache:
                cache[(art, q)] = _face(art, round(FACE_OFF + (FACE_ON - FACE_OFF) * q / 8), q / 8)
            face = cache[(art, q)]
            im.alpha_composite(face, (cx - face.width // 2, FACE_Y - face.height // 2))
            if key == who and lit[key] > 0.5:
                tw = d.textlength(name, font=name_font)
                d.text((min(max(cx - tw / 2, 0), PW - tw), FACE_Y + FACE_ON // 2 + 8), name, font=name_font, fill=GOLD)
        d.line((0, FLOOR + 2, PW, FLOOR + 2), fill=(*MUTED, 90), width=2)
        for i in range(BALLS):
            up = float(loud[max(0, f - round(i * LAG * FPS))]) * BOUNCE
            x = round(i * step)
            sh = round(BALL * (0.9 - 0.45 * up / BOUNCE))
            d.ellipse((x + (BALL - sh) // 2, FLOOR - 3, x + (BALL + sh) // 2, FLOOR + 5), fill=(0, 0, 0, round(150 - 90 * up / BOUNCE)))
            im.alpha_composite(ball, (x, round(FLOOR - BALL - up)))
        yield im.tobytes()


def render(ep: dict, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    stem = f"lockpod-{ep['id']}"
    mp4, still = out / f"{stem}.mp4", out / f"{stem}-thumb.png"
    audio = ROOT / "templates" / ep["audio"]
    frames = int(ep["seconds"] * FPS)
    tfile = TIMINGS / f"{ep['id']}.json"
    timings = json.loads(tfile.read_text()) if tfile.exists() else []
    if ep.get("plate"):  # a bonus with its own placard: that still for the whole run, and as the thumbnail
        Image.open(ROOT / "templates" / ep["plate"]).convert("RGB").resize((W, H), Image.LANCZOS).save(still)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "2", "-i", str(still), "-i", str(audio),
                        "-t", str(ep["seconds"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-tune", "stillimage",
                        "-r", str(FPS), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4)], check=True)
        return mp4
    base = plate(ep)
    base.save(out / f"{stem}-plate.png")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(out / f"{stem}-plate.png"),
                           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{PW}x{PH}", "-framerate", str(FPS), "-i", "-",
                           "-i", str(audio), "-filter_complex", f"[0:v][1:v]overlay={PX}:{PY}:shortest=1,format=yuv420p[v]",
                           "-map", "[v]", "-map", "2:a", "-t", str(ep["seconds"]), "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                           "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)
    first = None
    for raw in panel_frames(ep, frames, loudness(audio, frames), timings):
        first = first or raw
        ff.stdin.write(raw)
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError("ffmpeg failed")
    thumb = base.convert("RGBA")
    thumb.alpha_composite(Image.frombytes("RGBA", (PW, PH), first), (PX, PY))
    thumb.convert("RGB").save(still)
    (out / f"{stem}-plate.png").unlink()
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
                        ("podcast playlist", lambda: _add(token, vid)),
                        ("comment", lambda: _comment(token, vid, ep.get("comment", "")))):
        try:
            step()
        except Exception as e:  # noqa: BLE001  extras must not fail the upload
            print(f"::warning::youtube: {label} not set ({e})")
    return vid


def _comment(token: str, vid: str, text: str) -> None:
    """The channel's own first comment under the video (Matthew, Dec 17 2026), when the episode brings one."""
    if not text:
        return
    yt._call(f"{yt.API}/commentThreads?part=snippet", token, json.dumps(
        {"snippet": {"videoId": vid, "topLevelComment": {"snippet": {"textOriginal": text[:9000]}}}}).encode())
    print("youtube: comment posted")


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
