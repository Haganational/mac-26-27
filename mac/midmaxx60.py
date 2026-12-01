"""Render the MidMaxx60 video: one vertical card per script segment, voiced and stitched.

    python -m mac.midmaxx60 --out out/

Needs site/midmaxx60.json (written by `python -m mac.collect site`), a headless Chrome
and ffmpeg. The voice is Piper when PIPER_VOICE points at a .onnx voice, else
espeak-ng, else silence timed to the words (for layout checks only).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from . import alert, alumni, anchors, outro, pickem, studio, tags
from .config import LEAGUE, TEAMS, TEMPLATES_DIR

STALE_HOURS = 6  # data older than this at render time means the collector has stopped
MAX_SECS = 59.0  # a Short is 60 seconds at most; keep a second of margin
# Which segments go first when the read runs long: extras, then the latest previews, then the latest results.
DROP_FIRST = ("offcourt", "pickem", "tuneups_next", "tuneups", "note", "standings", "ou", "move")  # a game is never cut for a story

W, H = 1080, 1920
PAD = 0.45  # seconds of air after each segment
FPS = 30
COUNT_STEPS = 10  # frames in a score count-up
COUNT_SECS = 0.8  # how long the count-up takes
GOLD, CREAM = "f0c75e", "f6efe3"
BAR_Y, BAR_H = 342, 10  # progress bar, just under the team-color stripe
ANCHOR_W = 480  # the anchor sits at the desk, bottom-left; captions move right of them
DESK_H = 800  # the desk shot across the bottom of the card (mac/studio.py)
DESK_X = 0.27  # where the anchor sits along the desk


def spoken(text: str) -> str:
    """Script text as it should be read aloud."""
    t = text.replace("Miami (OH)", "Miami of Ohio").replace("MidMaxx60", "Mid Max Sixty").replace("ESPN+", "ESPN Plus")
    t = re.sub(r"\b(\d{2,3})-(\d{2,3})\b", r"\1 to \2", t)  # scores, not "4.5-point"
    t = t.replace("p.m.", "P M").replace("a.m.", "A M").replace("Hardwood Bricks dot com", "Hardwood Bricks dot com")
    return t


def textures() -> str:
    """Just the brick and parquet textures from the site stylesheet (the rest would clash with the card)."""
    src = (TEMPLATES_DIR / "static" / "site.css").read_text()
    out = []
    for var in ("--bricks", "--wood-parquet"):
        m = re.search(re.escape(var) + r":\s*(url\(\"data:[^\"]+\"\))", src)
        if m:
            out.append(f"{var}: {m.group(1)};")
    return ":root { " + " ".join(out) + " }"


FONT_DIR = TEMPLATES_DIR / "static" / "fonts"


def font_faces() -> str:
    """@font-face rules for the house faces, read from the vendored files so headless Chrome needs no network."""
    faces = (("Zilla Slab", 400, "normal", "ZillaSlab-Regular.ttf"), ("Zilla Slab", 600, "normal", "ZillaSlab-SemiBold.ttf"),
             ("Zilla Slab", 600, "italic", "ZillaSlab-SemiBoldItalic.ttf"), ("Zilla Slab", 400, "italic", "ZillaSlab-SemiBoldItalic.ttf"),
             ("Sofia Sans Extra Condensed", 500, "normal", "SofiaSansExtraCondensed-SemiBold.ttf"), ("Sofia Sans Extra Condensed", 600, "normal", "SofiaSansExtraCondensed-SemiBold.ttf"),
             ("Sofia Sans Extra Condensed", 700, "normal", "SofiaSansExtraCondensed-ExtraBold.ttf"), ("Sofia Sans", 400, "normal", "SofiaSans-Regular.ttf"),
             ("Sofia Sans", 600, "normal", "SofiaSans-SemiBold.ttf"))
    return "\n".join(f'@font-face {{ font-family: "{fam}"; font-weight: {w}; font-style: {st}; src: url("{(FONT_DIR / f).resolve().as_uri()}"); }}'
                     for fam, w, st, f in faces if (FONT_DIR / f).exists())


def chrome() -> str:
    for c in (os.environ.get("CHROME_BIN"), shutil.which("google-chrome"), shutil.which("chromium"), shutil.which("chromium-browser"),
              "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"):
        if c and Path(c).exists():
            return c
    raise SystemExit("no headless Chrome found; set CHROME_BIN")


def shoot(html: Path, png: Path, w: int = W, h: int = H) -> None:
    subprocess.run([chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--window-size={w},{h}", "--virtual-time-budget=8000", f"--screenshot={png}", html.as_uri()],
                   check=True, capture_output=True, timeout=120)


def wav_seconds(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / float(w.getframerate())


HOST = "host"
ANCHOR_TEMPO = 1.08  # anchors read a touch quicker than their auditions (Matthew, Nov 14); pitch is kept


def quicken(wav: Path, tempo: float = ANCHOR_TEMPO) -> None:
    """Speed a cloned anchor line up in place without changing the pitch."""
    tmp = wav.with_suffix(".fast.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-filter:a", f"atempo={tempo}", str(tmp)], check=True)
    tmp.replace(wav)


def clone_all(texts: list[str], wavs: list[Path], work: Path, refs: list[str | None] | None = None) -> bool:
    """Voice segments in cloned voices in one go (the model is slow to load).

    refs[i] is an anchor's audition clip (voices/anchors/<key>.wav), HOST for a host segment (cloned
    from VOICE_REF, Matthew's clip, when it is set), or None to leave that segment to Piper. Needs VOICE_CLONE_PY (a Python with
    Chatterbox installed). Returns whether the host was cloned. Anything not cloned falls back to Piper.
    """
    py, host_ref = os.environ.get("VOICE_CLONE_PY"), os.environ.get("VOICE_REF")
    host_ok = bool(host_ref and Path(host_ref).exists())
    refs = refs or [HOST] * len(texts)
    jobs = [{"text": t, "out": str(w.resolve()), **({} if r == HOST else {"ref": r})}
            for t, w, r in zip(texts, wavs, refs) if r and (r != HOST or host_ok)]
    if not (py and Path(py).exists() and jobs):
        return False
    path = work / "voice-jobs.json"
    path.write_text(json.dumps(jobs))
    tool = Path(__file__).resolve().parent.parent / "tools" / "clone_voice.py"
    r = subprocess.run([py, str(tool), *(["--ref", host_ref] if host_ok else []), "--jobs", str(path)], timeout=3000)
    done = [Path(j["out"]) for j in jobs]
    if r.returncode != 0 or not all(w.exists() and w.stat().st_size > 1000 for w in done):
        print("voice clone failed; falling back to Piper", file=sys.stderr)
        for w in done:
            w.unlink(missing_ok=True)
        return False
    return host_ok and any("ref" not in j for j in jobs)


def speak(text: str, out: Path, voice_name: str | None = None, pace: float | None = None) -> None:
    """Voice one segment. `voice_name` is an anchor's Piper voice (voices/<name>.onnx); without it,
    or when that voice wasn't downloaded, the default PIPER_VOICE reads it."""
    if out.exists():  # already voiced by clone_all()
        return
    voice = os.environ.get("PIPER_VOICE")
    if voice_name and (Path(voice).parent if voice else Path("voices")).joinpath(f"{voice_name}.onnx").exists():
        voice = str((Path(voice).parent if voice else Path("voices")) / f"{voice_name}.onnx")
    if voice and Path(voice).exists():
        speed = f"{pace:.2f}" if pace else os.environ.get("PIPER_SPEED", "0.95")
        subprocess.run([sys.executable, "-m", "piper", "-m", voice, "-f", str(out), "--length-scale", speed, "--sentence-silence", "0.2"],
                       input=text.encode(), check=True, capture_output=True)
    elif shutil.which("espeak-ng"):
        subprocess.run(["espeak-ng", "-s", "165", "-w", str(out), text], check=True, capture_output=True)
    else:  # silence, about 2.6 words a second, so the timing is still realistic
        secs = max(1.5, len(text.split()) / 2.6)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono", "-t", f"{secs:.2f}", str(out)], check=True)


def srt_time(s: float) -> str:
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def chunks(text: str, most: int = 5) -> list[list[str]]:
    """Caption-sized groups of words: at most `most`, breaking after punctuation when we can."""
    out, cur = [], []
    for w in text.split():
        cur.append(w)
        if len(cur) >= most or (len(cur) >= 2 and w[-1] in ".,;:!?"):
            out.append(cur)
            cur = []
    if cur:
        if out and len(cur) == 1 and len(out[-1]) < most + 1:
            out[-1].extend(cur)
        else:
            out.append(cur)
    return out


def _weight(w: str) -> float:
    """Rough speaking time of a word: its letters, plus a beat for punctuation."""
    return len(w) + 1.5 + (3.0 if w[-1] in ",;:" else 6.0 if w[-1] in ".!?" else 0.0)


def _ass_time(s: float) -> str:
    cs = int(round(s * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _ass_color(hex6: str) -> str:
    r, g, b = hex6[0:2], hex6[2:4], hex6[4:6]
    return f"&H00{b}{g}{r}".upper()


def _ass_escape(w: str) -> str:
    return w.replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def ass_events(text: str, start: float, speech: float, margin_l: int = 0, margin_r: int = 0) -> list[str]:
    """Karaoke caption lines for one segment: each chunk on screen while it is spoken, words filling gold as they are read."""
    groups = chunks(text)
    total = sum(_weight(w) for g in groups for w in g) or 1.0
    lead = min(0.12, speech * 0.05)  # Piper starts with a breath of silence
    per = (speech - lead) / total
    t, lines = start + lead, []
    for g in groups:
        ks = [max(1, round(_weight(w) * per * 100)) for w in g]
        end = t + sum(ks) / 100
        body = " ".join(f"{{\\kf{k}}}{_ass_escape(w)}" for w, k in zip(g, ks))
        lines.append(f"Dialogue: 0,{_ass_time(t)},{_ass_time(end)},Cap,,{margin_l},{margin_r},0,,{body}")
        t = end
    return lines


def ass_file(events: list[str], w: int = W, h: int = H, size: int = 86, margin_v: int = 430) -> str:
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        # Primary is the "already said" color, secondary the "coming up" color. Bottom-center, clear of the Shorts buttons.
        f"Style: Cap,Sofia Sans Extra Condensed,{size},{_ass_color(GOLD)},{_ass_color(CREAM)},&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,6,3,2,90,150,{margin_v},1",
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *events, ""])


def _counted(seg: dict, frac: float) -> dict:
    """A copy of a result segment with both scores scaled down, for the count-up frames."""
    card = dict(seg["card"])
    for side in ("away", "home"):
        s = dict(card[side])
        if isinstance(s.get("score"), (int, float)) or str(s.get("score", "")).isdigit():
            s["score"] = round(int(s["score"]) * frac)
        card[side] = s
    return {**seg, "card": card}


def fit(segments: list[dict], secs: list[float], budget: float = MAX_SECS) -> list[int]:
    """Indexes of the segments to keep so the voiced video runs `budget` seconds or less.

    `secs` is each segment's length with its pause. Extras go first (DROP_FIRST order), then the
    last result or preview from whichever list is longer; the intro and outro always stay.
    """
    keep = list(range(len(segments)))
    over = lambda: sum(secs[j] for j in keep) > budget  # noqa: E731
    for i in [i for k in DROP_FIRST for i, sg in enumerate(segments) if sg["kind"] == k]:
        if not over():
            return keep
        keep.remove(i)
    # Then trim results and previews from the end, the longer list first, so both nights stay on screen.
    while over():
        res = [j for j in keep if segments[j]["kind"] == "result"]
        pre = [j for j in keep if segments[j]["kind"] == "preview"]
        pick = pre if len(pre) >= len(res) else res
        if not pick:
            break
        keep.remove(pick[-1])
    return keep


def voice_all(segs: list[dict], wavs: list[Path], work: Path) -> dict:
    """Voice every segment: each school's anchor reads its own games; the host (Matthew's clone
    when it is set up, else the default voice) reads the rest. Sets seg["anchor"] for the cards."""
    for w in wavs:
        w.unlink(missing_ok=True)
    desk = [anchors.for_segment(sg) for sg in segs]
    anchors.dress(segs, desk)
    refs = [HOST if not a else (str(p) if (p := anchors.audition(a["key"])) else None) for a in desk]
    cloned = clone_all([spoken(sg["text"]) for sg in segs], wavs, work, refs)
    for wav, r in zip(wavs, refs):
        if r and r != HOST and wav.exists():
            quicken(wav)
    for sg, wav, a in zip(segs, wavs, desk):
        sg["anchor"] = a
        speak(spoken(sg["text"]), wav, a["voice"] if a else None, a["pace"] if a else None)
    return {"cloned": cloned, "anchors": sorted({a["name"] for a in desk if a})}


def disclosure(cloned: bool, names: list[str]) -> str:
    """The AI disclosure line for a video's description."""
    out = "The host is an AI model of Matthew Hagan's voice. " if cloned else ""
    if names:
        out += (f"Anchors {', '.join(names)} are fictional AI personas: their faces and voices are AI-generated "
                "and they are not affiliated with any school. ")
    return out


def day_tags(segs: list[dict]) -> list[str]:
    """One to three hashtags from the stories that made the cut, results first: #KentState #MACtion #Drake."""
    where = {tm.key: (tm, lg) for lg in all_leagues() for tm in lg.teams}
    order = [sg for sg in segs if sg.get("kind") == "result"] + [sg for sg in segs if sg.get("kind") != "result"]
    return tags.specific(where[k] for k in (anchors.team_of(sg) for sg in order) if k in where)


def render(t: dict, out: Path) -> Path:
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    work = out / "work"
    work.mkdir(exist_ok=True)
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)
    env.globals.update(LG=t.get("league_label") or LEAGUE.short)  # "The MAC in 60 seconds"
    tpl = env.get_template("midmaxx60_card.html")
    css = textures() + "\n" + font_faces()
    every = [tm for lg in all_leagues() for tm in lg.teams]
    colors = {tm.short: tm.color for tm in every}
    segs = t["segments"]
    wavs = [work / f"seg{i:02d}.wav" for i in range(len(segs))]
    desk = voice_all(segs, wavs, work)
    cloned = desk["cloned"]
    tail = outro.for_day(datetime.fromisoformat(t["date_iso"]).date())
    tail_secs = outro.seconds(tail)
    keep = fit(segs, [wav_seconds(w) + PAD for w in wavs], MAX_SECS - tail_secs)  # the outro shares the 60 seconds
    dropped = [segs[i]["kind"] for i in range(len(segs)) if i not in keep]
    if dropped:
        print(f"midmaxx60: over {MAX_SECS:.0f}s, left out {', '.join(dropped)}")
    segs, wavs = [segs[i] for i in keep], [wavs[i] for i in keep]

    agenda = []
    n_res = sum(1 for s in segs if s["kind"] == "result")
    n_tune = sum(len(s.get("cards", [])) for s in segs if s["kind"] == "tuneups")
    if n_res or n_tune:
        agenda.append(f"{t['results_label']}: {n_res + n_tune} final{'s' if n_res + n_tune != 1 else ''}")
    n_prev = sum(1 for s in segs if s["kind"] == "preview") + sum(len(s.get("cards", [])) for s in segs if s["kind"] == "tuneups_next")
    if n_prev:
        agenda.append(f"{t['slate_label']}: {n_prev} game{'s' if n_prev != 1 else ''}")
    if any(s["kind"] == "standings" for s in segs):
        agenda.append("The unbeaten and the winless")

    # The studio set: each reading anchor at the center desk (one picture per anchor), the room behind the board.
    for seg in segs:
        a = seg.get("anchor") or {}
        if a.get("portrait") and a.get("key"):
            pic = anchors.portrait(a["key"])
            a["desk"] = studio.cached(work / "desk", a["key"], studio.desk_shot, portrait=pic, w=W, h=DESK_H, x=DESK_X, fade_top=170).as_uri()
    sets = {"room": studio.ROOM, "side": studio.SIDE}
    common = dict(date_label=t["date_label"], css=css, colors=colors, agenda=agenda, stripe=t.get("stripe") or [tm.color for tm in TEAMS],
                  desk_h=DESK_H, **{k: (p.as_uri() if p.exists() else None) for k, p in sets.items()})
    clips, srt, events, clock = [], [], [], 0.0
    for i, (seg, wav) in enumerate(zip(segs, wavs)):
        png = work / f"card{i:02d}.png"
        clip = work / f"clip{i:02d}.mp4"
        frames: list[tuple[Path, float | None]] = []
        if seg["kind"] == "result" and seg.get("card"):  # scores count up from zero
            for k in range(1, COUNT_STEPS):
                f = work / f"card{i:02d}-{k:02d}.png"
                h = work / f"card{i:02d}-{k:02d}.html"
                h.write_text(tpl.render(seg=_counted(seg, k / COUNT_STEPS), live_caps=True, **common))
                shoot(h, f)
                frames.append((f, COUNT_SECS / COUNT_STEPS))
        html = work / f"card{i:02d}.html"
        html.write_text(tpl.render(seg=seg, live_caps=True, **common))
        shoot(html, png)
        frames.append((png, None))
        speech = wav_seconds(wav)
        dur = speech + PAD
        imgs = work / f"imgs{i:02d}.txt"
        lines, used = [], 0.0
        for f, d in frames:
            d = d if d is not None else max(dur - used, 0.1)
            used += d
            lines += [f"file '{f.resolve()}'", f"duration {d:.3f}"]
        lines.append(f"file '{frames[-1][0].resolve()}'")  # concat demuxer needs the last image twice
        imgs.write_text("\n".join(lines) + "\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(imgs), "-i", str(wav),
                        "-filter_complex", f"[0:v]fps={FPS},format=yuv420p[v];[1:a]apad=pad_dur={PAD},aresample=44100[a]", "-map", "[v]", "-map", "[a]",
                        "-t", f"{dur:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-tune", "stillimage", "-r", str(FPS),
                        "-c:a", "aac", "-b:a", "128k", "-ac", "2", str(clip)], check=True)
        clips.append(clip)
        srt.append(f"{i + 1}\n{srt_time(clock)} --> {srt_time(clock + speech)}\n{seg['text']}\n")
        events += ass_events(seg["text"], clock, speech, margin_l=ANCHOR_W + 40 if (seg.get("anchor") or {}).get("portrait") else 0)
        clock += dur

    stem = f"midmaxx60-{t['date_iso']}"
    lst = work / "clips.txt"
    lst.write_text("".join(f"file '{c.resolve()}'\n" for c in clips))
    joined = work / "joined.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(joined)], check=True)
    # Burn in the karaoke captions (most Shorts are watched muted) and a gold progress bar that fills as it plays.
    ass = work / "captions.ass"
    ass.write_text(ass_file(events))
    fc = (f"[0:v]ass={ass.name}:fontsdir={FONT_DIR.resolve()},drawbox=x=0:y={BAR_Y}:w=iw:h={BAR_H}:color=black@0.55:t=fill[base];"
          f"[base][1:v]overlay=x='-w+W*t/{clock:.3f}':y={BAR_Y}:eval=frame:shortest=1[v]")
    video = out / f"{stem}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", joined.name, "-f", "lavfi", "-i", f"color=c=0x{GOLD}:s={W}x{BAR_H}:r={FPS}",
                    "-filter_complex", fc, "-map", "[v]", "-map", "0:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", "-c:a", "copy", "-movflags", "+faststart", str(video)], check=True, cwd=work)
    outro.append(video, tail, W, H, FPS)
    (out / f"{stem}.srt").write_text("\n".join(srt))
    (out / f"{stem}.tags").write_text(" ".join(day_tags(segs)) + "\n")
    shutil.copy(work / "card00.png", out / f"{stem}-thumb.png")
    voiced = disclosure(cloned, desk["anchors"])
    (out / f"{stem}.txt").write_text("\n\n".join(t["paragraphs"]) + f"\n\n{voiced}Stats: ESPN. Lines: The Odds API. https://hardwoodbricks.com/midmaxx60.html\n")
    print(f"{video} {clock + tail_secs:.1f}s, {len(clips)} segments + {tail.stem} outro, voice: {'clone' if cloned else 'piper'}")
    return video


def skip_reason(t: dict, data_time: datetime | None, now: datetime, stale_hours: float = STALE_HOURS) -> str | None:
    """Why today's video should not be made, or None when the script is fit to publish."""
    if data_time and now - data_time > timedelta(hours=stale_hours):
        hours = (now - data_time).total_seconds() / 3600
        return f"the data was last updated {hours:.0f} hours ago (limit {stale_hours:g}), so the script would repeat old news"
    if not t.get("results") and not t.get("previews"):
        return "the script has no results and no games coming up, only an intro and outro"
    return None


def check(t: dict, data_time: str, now: datetime | None = None) -> str | None:
    """Skip-and-alert gate for the daily workflow: emails Matthew and returns the reason when the video is skipped."""
    now = now or datetime.now(timezone.utc)
    when = datetime.fromisoformat(data_time.replace("Z", "+00:00")) if data_time else None
    reason = skip_reason(t, when, now)
    if reason:
        alert.send(f"MidMaxx60 skipped for {t.get('date_label') or 'today'}",
                   f"No MidMaxx60 video was made this morning because {reason}.\n\n"
                   "Check the latest Collect run on GitHub Actions. Once data is flowing again, "
                   "run the MidMaxx60 video workflow by hand to publish today's episode.")
    return reason


def all_leagues() -> list:
    from . import leagues
    return list(leagues.ALL.values())  # every edition, MAC first; a new conference joins the Short on its own


SAID = {"Horizon": "Horizon League", "A-10": "Atlantic Ten", "Pac-12": "Pac-Twelve"}  # how an edition's short name is read aloud


def combine(scripts: list[dict]) -> dict:
    """One show from every edition's script: an intro, each edition's results and previews dealt
    round-robin (so the 60-second cut in fit() keeps every conference on screen), then the outro."""
    order = [lg.key for lg in all_leagues()]
    scripts = sorted(scripts, key=lambda t: order.index(t["league"]) if t.get("league") in order else 99)
    lead = scripts[0]

    def tagged(t: dict, kind: str) -> list[dict]:
        out = []
        for sg in t["segments"]:
            if sg["kind"] != kind:
                continue
            text = sg["text"]
            if sg.get("label") and text.startswith(sg["label"] + ": "):
                text = text[len(sg["label"]) + 2:]
            name = t.get("league_short") or t.get("league", "").upper()
            out.append({**sg, "label": f"{sg.get('label', '')} · {name}", "text": f"{SAID.get(name, name)}: {text}"})
        return out

    def deal(lists: list[list[dict]]) -> list[dict]:
        out, i = [], 0
        while any(i < len(x) for x in lists):
            out += [x[i] for x in lists if i < len(x)]
            i += 1
        return out

    def once(segs: list[dict]) -> list[dict]:  # a game between two of our conferences shows up in both scripts
        seen: set = set()
        return [sg for sg in segs if not (sg.get("game_id") in seen or seen.add(sg.get("game_id")))]

    results = once(deal([tagged(t, "result") for t in scripts]))
    previews = once(deal([tagged(t, "preview") for t in scripts]))
    n = len(scripts)
    intro = f"This is MidMaxx60 for {lead['date_label']}. {n} conference{'s' if n != 1 else ''}, sixty seconds."
    if results:
        results[0]["text"] = f"{lead['results_label']}. " + results[0]["text"]
    if previews:
        previews[0]["text"] = f"{lead['slate_label']}. " + previews[0]["text"]
    outro = "That's MidMaxx60. Every line, box score and rating is at Hardwood Bricks dot com."
    # Off the court: one alumni story from a school with a result tonight, when the 60 seconds have room (fit()).
    teams = {tm.key: tm for lg in all_leagues() for tm in lg.teams}
    on_air = [k for k in (anchors.team_of(sg) for sg in results) if k in teams]
    story = [sg for k in alumni.choose(on_air, lead["date_iso"]) if (sg := alumni.segment(k, lead["date_iso"], teams[k].short, teams[k].color))]
    # Anchor Pick'em: the anchor with tonight's desk calls their four (the Den's Beat the Desk ledger), room permitting.
    desk = [sg] if (sg := pickem.segment(lead["date_iso"])) else []
    segs = [{"kind": "intro", "text": intro}, *results, *previews, *desk, *story, {"kind": "outro", "text": outro}]
    return {**{k: lead[k] for k in ("date_label", "date_iso", "results_label", "slate_label")},
            "league_label": "mid-majors", "paragraphs": [sg["text"] for sg in segs], "segments": segs,
            "results": [r for t in scripts for r in t.get("results", [])], "previews": [p for t in scripts for p in t.get("previews", [])],
            "stripe": [tm.color for lg in all_leagues() for tm in lg.teams if lg.key in {t.get("league") for t in scripts}]}


def load_script(path: str) -> dict:
    """The day's script: every edition's midmaxx60.json combined, or one file when --script names it."""
    if path:
        return json.loads(Path(path).read_text())
    from .config import SITE_ROOT
    found = [json.loads(p.read_text()) for p in sorted(SITE_ROOT.glob("**/midmaxx60.json"))]
    if not found:
        raise SystemExit("midmaxx60: no edition script found; run python -m mac.collect site for each edition first")
    return combine(found) if len(found) > 1 else found[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--script", default="", help="one script file; by default every edition's site/**/midmaxx60.json, combined")
    ap.add_argument("--check", action="store_true", help="only decide whether to skip today's video; writes skip=<reason> to $GITHUB_OUTPUT")
    ap.add_argument("--data-time", default="", help="ISO time of the last data commit, for --check")
    a = ap.parse_args()
    if a.check:
        reason = check(load_script(a.script), a.data_time)
        print(f"midmaxx60: skipped, {reason}" if reason else "midmaxx60: script is fresh")
        if reason and os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                f.write("skip=yes\n")
        return
    render(load_script(a.script), Path(a.out))


if __name__ == "__main__":
    main()
