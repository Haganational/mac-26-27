"""Vertical teasers for Up Closer. python promos/up-closer/reel.py WORKDIR OUTDIR [EPISODE]

WORKDIR holds an episode's mix: ep.json (the cut list), its part files p00.wav, p01.wav..., the cleaned guest
recording (clean.wav) and its word timings (stt.json). Each reel in REELS is a run of pieces: ("part", i) plays
part file i, ("guest", a, b) plays the guest from a to b seconds, ("sting",) and ("end",) are the theme.
Draws the placard tall, lights whoever is talking, and captions it."""
import json, subprocess, sys, wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mac.lockclip import CREAM, GOLD, MUTED, PAGE, _font, balanced

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "templates/static"
W, H, FPS = 1080, 1920, 24
INK = (18, 14, 12)
EPISODES = {
    2: (dict(photo="staff/darin-paintrags.jpg", focus=(0.5, 0.3), gray=False, name="DARIN PAINTRAGS", sub="Real person.", word="TWO",
             fine="Brett is a fictional AI persona. The guest is real."), {
        "up-closer-ep2-reel-1-dream-machine": [("part", 0), ("sting",), ("part", 2), ("guest", 897.9, 900.95), ("end",)],
        "up-closer-ep2-reel-2-the-walk": [("part", 27), ("guest", 1413.85, 1446.0), ("end",)],
    }),
    # Episode 3 is fully synthetic: ("say", a, b, who) plays clean.wav (the voice track) from a to b, lighting who.
    3: (dict(photo="../../anchors/western-michigan.webp", focus=(0.5, 0.3), gray=False, name="PATTY GALLAGHER", sub="AI character.",
             word="THREE", fine="Brett and Patty are fictional AI personas."), {
        "up-closer-ep3-reel-1-the-median": [("say", 100.6, 114.15, "guest"), ("say", 114.15, 115.3, "brett"), ("say", 115.3, 130.6, "guest"),
                                            ("say", 130.6, 133.5, "brett"), ("say", 133.5, 134.8, "guest"), ("end",)],
        "up-closer-ep3-reel-2-good-posture": [("say", 265.9, 268.5, "brett"), ("say", 268.5, 295.5, "guest"), ("say", 295.5, 300.0, "brett"),
                                              ("say", 300.0, 309.5, "guest"), ("end",)],
    }),
}
GUEST, REELS = EPISODES[2]


def dur(p):
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def chunks(words, n=5):
    """[(start, end, text)] caption chunks from [(start, end, word)]."""
    return [(g[0][0], g[-1][1], " ".join(x[2] for x in g)) for g in (words[i:i + n] for i in range(0, len(words), n))]


def even(text, at, d):
    """Spread a line's words over d seconds by length (Brett's lines have no word timings)."""
    ws = text.replace("[laughs] ", "").replace("[chuckles] ", "").replace("[warm] ", "").split()
    n, out = sum(len(w) + 1 for w in ws), []
    for w in ws:
        step = (d - 0.4) * (len(w) + 1) / n
        out.append((at, at + step, w)); at += step
    return out


def build(work: Path, out: Path, pieces):
    ep = json.loads((work / "ep.json").read_text()) if (work / "ep.json").exists() else []
    stt = [x for x in json.loads((work / "stt.json").read_text())["words"] if x["type"] == "word"]
    real = lambda a, b, at: [(x["start"] - a + at, x["end"] - a + at, x["text"]) for x in stt if a - 0.05 <= x["start"] < b]
    run = lambda a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
    fmt = "aresample=44100,aformat=sample_fmts=s16:channel_layouts=mono"
    theme = str(ROOT / "data/podcast/theme-thump.mp3")
    seq = []
    for k, pc in enumerate(pieces):
        if pc[0] == "part":
            s = ep[pc[1]]
            seq.append(("brett" if "b" in s else "guest", work / f"p{pc[1]:02d}.wav", s))
        elif pc[0] == "guest":
            f = work / f"r{k}.wav"
            run(["-ss", str(pc[1]), "-to", str(pc[2]), "-i", str(work / "clean.wav"), "-af",
                 f"afade=t=in:d=0.05,areverse,afade=t=in:d=0.3,areverse,loudnorm=I=-17:TP=-1.5,{fmt},apad=pad_dur=0.3", str(f)])
            seq.append(("guest", f, {"m": [pc[1], pc[2]]}))
        elif pc[0] == "say":
            f = work / f"r{k}.wav"
            run(["-ss", str(pc[1]), "-to", str(pc[2]), "-i", str(work / "clean.wav"), "-af",
                 f"afade=t=in:d=0.03,areverse,afade=t=in:d=0.05,areverse,loudnorm=I=-17:TP=-1.5,{fmt}", str(f)])
            seq.append((pc[3], f, {"m": [pc[1], pc[2]]}))
        elif pc[0] == "sting":
            f = work / "r_sting.wav"
            run(["-i", theme, "-t", "3.2", "-af", f"volume=-5dB,afade=t=in:d=0.2,afade=t=out:st=1.7:d=1.5,{fmt}", str(f)])
            seq.append((None, f, {}))
        else:
            f = work / "r_out.wav"
            run(["-ss", "8.7", "-i", theme, "-t", "6", "-af", f"volume=-5dB,afade=t=in:d=0.3,afade=t=out:st=3.5:d=2.5,{fmt}", str(f)])
            seq.append(("end", f, {}))
    (work / "r_list.txt").write_text("".join(f"file '{p.resolve()}'\n" for _, p, _ in seq))
    audio = work / "r_audio.wav"
    run(["-f", "concat", "-safe", "0", "-i", str(work / "r_list.txt"), "-c:a", "pcm_s16le", str(audio)])
    spans, caps, t = [], [], 0.0
    for who, p, s in seq:
        d = dur(p)
        spans.append((t, t + d, who))
        if "m" in s:
            caps += chunks(real(s["m"][0], s["m"][1], t))
        elif "b" in s:
            caps += chunks(even(s["b"], t, d))
        t += d
    total = t

    bg = ImageOps.fit(Image.open(ART / "art/tops/set.webp").convert("RGB"), (W, H)).filter(ImageFilter.GaussianBlur(26))
    base = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.78)
    d0 = ImageDraw.Draw(base)
    d0.text((W / 2, 150), f"A LOCK CALL BONUS  ·  EPISODE {GUEST['word']}", font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 46), fill=GOLD, anchor="ma")
    d0.text((W / 2, 210), "Up Closer", font=_font("ZillaSlab-SemiBold.ttf", 170), fill=CREAM, anchor="ma")
    d0.text((W / 2, 420), "WITH BRETT BUSBERGER", font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 64), fill=GOLD, anchor="ma")
    d0.text((W / 2, H - 250), PAGE.upper(), font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 44), fill=GOLD, anchor="ma")
    d0.text((W / 2, H - 190), GUEST["fine"], font=_font("SofiaSans-Regular.ttf", 28), fill=MUTED, anchor="ma")
    pw, ph, py = 440, 520, 560
    g = ImageOps.fit(Image.open(ART / GUEST["photo"]).convert("RGB"), (pw, ph), centering=GUEST["focus"])
    if GUEST["gray"]:
        g = ImageOps.grayscale(g).convert("RGB")
    br = ImageOps.fit(Image.open(ART / "art/tops/brett.webp").convert("RGB"), (pw, ph), centering=(0.5, 0.35))
    slots = {"guest": (70, g, GUEST["name"], GUEST["sub"]), "brett": (W - 70 - pw, br, "BRETT BUSBERGER", "AI character.")}
    name_f, sub_f, cap_f = _font("SofiaSansExtraCondensed-SemiBold.ttf", 50), _font("SofiaSans-Regular.ttf", 30), _font("ZillaSlab-SemiBold.ttf", 62)

    def frame(who, cap):
        im = base.copy(); d = ImageDraw.Draw(im)
        for key, (x, pic, name, sub) in slots.items():
            on = who in (key, None, "end")
            d.rectangle((x - 10, py - 10, x + pw + 9, py + ph + 9), fill=GOLD if on else (90, 74, 44))
            im.paste(pic if on else ImageEnhance.Brightness(pic).enhance(0.45), (x, py))
            d.text((x + pw / 2, py + ph + 30), name, font=name_f, fill=CREAM if on else MUTED, anchor="ma")
            d.text((x + pw / 2, py + ph + 90), sub, font=sub_f, fill=MUTED, anchor="ma")
        lines = ["The full conversation", "is out now."] if who == "end" else (balanced(cap, 26)[:3] if cap else [])
        for i, ln in enumerate(lines):
            d.text((W / 2, 1300 + i * 76), ln, font=cap_f, fill=CREAM, anchor="ma")
        return im

    cover = frame(None, "")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", str(FPS), "-i", "-",
                           "-i", str(audio), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    last, raw = None, None
    for f in range(int(total * FPS)):
        t = f / FPS
        if t < 0.5:  # cover frame first, so first-frame previews show the placard
            key, im = ("cover",), cover
        else:
            who = next((w for a, b, w in spans if a <= t < b), "end")
            cap = next((c for a, b, c in caps if a - 0.05 <= t < b + 0.25), "")
            key, im = (who, cap), None
        if key != last:
            raw, last = (im or frame(*key)).tobytes(), key
        ff.stdin.write(raw)
    ff.stdin.close(); ff.wait()
    cover.save(out.with_name(out.stem + "-thumb.jpg"), quality=90)


if __name__ == "__main__":
    work, outdir = Path(sys.argv[1]), Path(sys.argv[2])
    GUEST, REELS = EPISODES[int(sys.argv[3]) if len(sys.argv) > 3 else 2]
    outdir.mkdir(parents=True, exist_ok=True)
    for name, pieces in REELS.items():
        build(work, outdir / f"{name}.mp4", pieces)
