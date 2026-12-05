"""Video on Fieldhouse Notes dispatches (Matthew, Dec 5 2026: "Can we add video from dispatch? ... in the site. But email too").

The repo is already several GB, so a clip never lands on main. The author desk uploads it to its own throwaway
branch, clip/<dispatch stem>, at clips/<file>, and writes one line in the dispatch:

    clip: 2026-12-04-401920281-2015.mp4 | Caption

When the dispatch is published, .github/workflows/dispatch_clip.yml runs this module. For each dispatch with a
clip: line and no video: line yet, it
  1. fetches the clip from its branch,
  2. puts a cover frame in the first second (house rule: every video opens with one; the clip's own first frame
     with the headline over it),
  3. uploads it to the Hardwood Bricks YouTube channel, public or unlisted as Matthew set it on the desk for that
     clip (clip_privacy:, Dec 5 2026: "I'll choose per clip"; unlisted when the line is missing),
     declared as real footage, not synthetic,
  4. writes "video: <id> | <title>" and "clip_shape: vertical|wide" into the dispatch and pushes to main, which
     republishes the site with the player on the dispatch's page (and the newsletter can use the same id),
  5. deletes the clip branch.

Until step 4 lands, the site's "Just in" card plays the clip straight from its branch.

python -m mac.dispatch_clip            upload every pending clip
python -m mac.dispatch_clip --dry-run  list them
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
from pathlib import Path

from . import alert, notes, youtube

CLIP_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(mp4|mov|m4v|webm)$", re.I)
FONT = Path(__file__).resolve().parent.parent / "templates" / "static" / "fonts" / "ZillaSlab-Bold.ttf"
TAGS = ["Fieldhouse Notes", "Hardwood Bricks", "mid-major basketball", "college basketball", "Midmaxxing"]


def clip_of(meta: dict[str, str]) -> tuple[str, str] | None:
    """'file.mp4 | Caption' -> (file, caption); anything that isn't a plain video file name is ignored."""
    name, _, cap = (meta.get("clip") or "").partition("|")
    name = name.strip()
    return (name, cap.strip()) if CLIP_RE.match(name) else None


def pending(notes_dir: Path | None = None) -> list[tuple[Path, dict[str, str], str]]:
    """Published dispatches with a clip and no YouTube video yet: (path, meta, body)."""
    notes_dir = notes_dir or notes.NOTES_DIR
    out = []
    for path in sorted(notes_dir.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        meta, body = notes.parse(path.read_text(encoding="utf-8"))
        if meta.get("draft", "").lower() in ("true", "yes", "1") or meta.get("video") or not clip_of(meta):
            continue
        out.append((path, meta, body))
    return out


def game_line(meta: dict[str, str]) -> str:
    """"Rider at Canisius · Koessler Athletic Center, Buffalo, NY · Dec 4, 2026" when the dispatch is filed to a game."""
    gid = meta.get("game")
    if not gid:
        return ""
    from .build import post_line
    from .config import ROOT
    for f in [ROOT / "data" / "schedule.json", *sorted((ROOT / "data" / "leagues").glob("*/schedule.json"))]:
        try:
            games = json.loads(f.read_text()).get("games", [])
        except (OSError, ValueError):
            continue
        g = next((x for x in games if str(x.get("game_id")) == str(gid)), None)
        if g:
            return post_line(g)
    return ""


def privacy_of(meta: dict[str, str], default: str = "unlisted") -> str:
    """The clip's own choice from the desk (clip_privacy: public | unlisted), else the default."""
    v = (meta.get("clip_privacy") or "").strip().lower()
    return v if v in ("public", "unlisted") else (default if default in ("public", "unlisted", "private") else "unlisted")


def metadata(meta: dict[str, str], body: str, stem: str, privacy: str) -> dict:
    from .config import LEAGUES
    from .site_chrome import SITE_URL
    lg = LEAGUES.get((meta.get("league") or "mac").lower())
    page = f"{SITE_URL}{lg.path if lg else ''}{notes.href_of(meta, stem)}"
    headline = meta.get("title") or "From the fieldhouse"
    where = game_line(meta)
    title = f"{headline} | {where.split(' · ')[0]}" if where else headline
    text = re.sub(r"\s+", " ", re.sub(r"[*_>#\[\]]|\(https?://[^)]*\)", "", body)).strip()
    desc = "\n\n".join(x for x in (where, text[:1500], f"The full dispatch: {page}",
                                   "Fieldhouse Notes from Hardwood Bricks. Keep it mid. Keep it real.", "#Midmaxxing #CollegeBasketball") if x)
    return {"snippet": {"title": title[:100], "description": desc[:5000], "tags": TAGS, "categoryId": youtube.SPORTS,
                        "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": {"privacyStatus": privacy if privacy in ("public", "unlisted", "private") else "unlisted",
                       "selfDeclaredMadeForKids": False, "containsSyntheticMedia": False}}  # his own footage


def shape(src: Path) -> str:
    """vertical or wide, from the clip's display size (phone rotation included)."""
    try:
        info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                          "stream=width,height:stream_side_data=rotation:stream_tags=rotate", "-of", "json", str(src)],
                                         capture_output=True, text=True, check=True).stdout)["streams"][0]
    except (subprocess.CalledProcessError, KeyError, IndexError, ValueError):
        return "wide"
    w, h = info.get("width", 16), info.get("height", 9)
    rot = abs(int(float((info.get("tags") or {}).get("rotate") or next((s.get("rotation") for s in info.get("side_data_list", []) if "rotation" in s), 0) or 0)))
    if rot in (90, 270):
        w, h = h, w
    return "vertical" if h > w else "wide"


def _size(src: Path) -> tuple[int, int]:
    """Display width and height (a phone's rotation applied, as ffmpeg's autorotate does)."""
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                              "-of", "csv=p=0", str(src)], capture_output=True, text=True, check=True).stdout
        w, h = (int(x) for x in out.strip().splitlines()[0].split(",")[:2])
    except (subprocess.CalledProcessError, ValueError, IndexError):
        return 1920, 1080
    if (shape(src) == "vertical") != (h > w):
        w, h = h, w
    return w, h


def _esc(s: str) -> str:
    return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def with_cover(src: Path, dst: Path, headline: str, kicker: str) -> Path:
    """The clip with a 0.8-second cover frame first: its own first frame, darkened, with the headline over it.
    If ffmpeg can't build it, the clip goes up as it is (the upload matters more than the cover)."""
    wd, ht = _size(src)
    short = min(wd, ht)
    per = 16 if ht > wd else 24  # characters a line holds: narrower on a vertical clip
    words, lines, cur = headline.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > per and cur:
            lines.append(cur)
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    lines.append(cur)
    lines = lines[:4]
    font = str(FONT) if FONT.exists() else ""
    size, step = short // 11, int(short // 11 * 1.25)
    top = ht // 2 - step * len(lines) // 2
    parts = []
    if font:
        parts.append(f"drawtext=text='{_esc(kicker)}':fontfile='{font}':fontcolor=0xE8B04A:fontsize={short // 26}:"
                     f"x=(w-text_w)/2:y={top - short // 10}:box=1:boxcolor=black@0.55:boxborderw={short // 60}")
        for i, line in enumerate(lines):
            parts.append(f"drawtext=text='{_esc(line)}':fontfile='{font}':fontcolor=white:fontsize={size}:"
                         f"x=(w-text_w)/2:y={top + i * step}:box=1:boxcolor=black@0.55:boxborderw={short // 50}")
    draw = ",".join(parts) or "null"
    fc = (f"[0:v]fps=30,setsar=1,format=yuv420p,split=2[v0][v1];[v0]trim=end_frame=1,loop=loop=23:size=1:start=0,setpts=N/FRAME_RATE/TB,"
          f"eq=brightness=-0.25,{draw}[cv];[cv][v1]concat=n=2:v=1:a=0[v];"
          f"aevalsrc=0:d=0.8:s=48000:c=stereo[sil];[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];[sil][a0]concat=n=2:v=0:a=1[a]")
    base = ["ffmpeg", "-y", "-v", "error", "-i", str(src)]
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(dst)]
    try:
        subprocess.run(base + ["-filter_complex", fc, "-map", "[v]", "-map", "[a]"] + enc, check=True)
        return dst
    except subprocess.CalledProcessError:
        try:  # a clip with no sound: cover frame, video only
            fc_v = fc.split(";aevalsrc")[0]
            subprocess.run(base + ["-filter_complex", fc_v, "-map", "[v]"] + enc, check=True)
            return dst
        except subprocess.CalledProcessError as e:
            print(f"dispatch_clip: no cover frame ({e}); uploading the clip as it is")
            return src


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def fetch_clip(stem: str, name: str, work: Path) -> Path | None:
    branch = f"clip/{stem}"
    try:
        _git("fetch", "-q", "--depth=1", "origin", branch)
        out = work / name
        with open(out, "wb") as f:
            subprocess.run(["git", "show", f"FETCH_HEAD:clips/{name}"], stdout=f, check=True)
        return out
    except subprocess.CalledProcessError as e:
        print(f"dispatch_clip: {stem}: clip not found on {branch} ({e})")
        return None


def write_video(path: Path, vid: str, title: str, clip_shape: str) -> None:
    text = path.read_text(encoding="utf-8")
    head, sep, rest = text.partition("\n---")
    head += f"\nvideo: {vid} | {title.replace('#', ' ').replace(chr(10), ' ')}\nclip_shape: {clip_shape}"
    path.write_text(head + sep + rest, encoding="utf-8")


def run(dry: bool = False) -> int:
    todo = pending()
    if not todo:
        print("dispatch_clip: no clips waiting")
        return 0
    for path, meta, _ in todo:
        print(f"dispatch_clip: {path.stem}: {clip_of(meta)[0]}")
    if dry:
        return len(todo)
    cid, secret, refresh = (os.environ.get(k, "").strip() for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and secret and refresh):
        print("::warning::dispatch clips not uploaded: the YouTube secrets are not set")
        return 0
    token = youtube.access_token(cid, secret, refresh)
    privacy = os.environ.get("DISPATCH_CLIP_PRIVACY", "").strip() or "unlisted"  # only when a dispatch says nothing
    done = 0
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for path, meta, body in todo:
            name, _ = clip_of(meta)
            src = fetch_clip(path.stem, name, work)
            if not src:
                continue
            meta_yt = metadata(meta, body, path.stem, privacy_of(meta, privacy))
            title = meta_yt["snippet"]["title"]
            try:
                if youtube.already_up(token, title):
                    print(f"dispatch_clip: {title!r} is already on the channel; not uploading again")
                    continue
                kicker = (game_line(meta).split(" · ")[0] or "FIELDHOUSE NOTES").upper()
                mp4 = with_cover(src, work / f"{path.stem}-cover.mp4", meta.get("title") or "From the fieldhouse", kicker)
                _, head = youtube._call(f"{youtube.UPLOAD}/videos?uploadType=resumable&part=snippet,status", token, json.dumps(meta_yt).encode())
                session = head.get("Location") or head.get("location")
                vid = youtube._call(session, token, mp4.read_bytes(), "video/mp4", "PUT")[0]["id"]
            except urllib.error.HTTPError as e:
                alert.send("A dispatch clip did not upload to YouTube", f"{path.name}: YouTube answered {e.code}: {e.read().decode(errors='replace')[:600]}")
                continue
            print(f"dispatch_clip: {path.stem}: https://youtu.be/{vid} ({meta_yt['status']['privacyStatus']})")
            write_video(path, vid, meta.get("title") or title, shape(src))
            done += 1
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    n = run(a.dry_run)
    if os.environ.get("GITHUB_OUTPUT") and not a.dry_run:
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"uploaded={n}\n")


if __name__ == "__main__":
    sys.exit(main())
