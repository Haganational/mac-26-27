"""Vertical teaser for Up Closer episode one. python promos/up-closer/reel.py WORKDIR OUT.mp4

WORKDIR holds the episode's part files from the mix (p00.wav cold open, p02.wav Brett's introduction), the cleaned
answers (clean.wav) and their word timings (stt.json). Draws the placard tall, lights whoever is talking, captions it."""
import json, subprocess, sys, wave
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mac.lockclip import CREAM, GOLD, MUTED, PAGE, _font, balanced

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "templates/static"
W, H, FPS = 1080, 1920, 24
INK = (18, 14, 12)
BRETT = ("Hi everybody, I'm Brett Busberger, and this is Up Closer. One guest, one conversation, no picks. Full disclosure: "
         "I'm an AI character, and my guest is very real. He's Matthew Hagan, the man who built Hardwood Bricks, and, well, "
         "built me. Most guests I have to look up. You, I have to thank. So start there. Why does a man in Cleveland build a "
         "newsroom full of people who don't exist?")


def dur(p):
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def chunks(words, n=5):
    """[(start, end, text)] caption chunks from [(start, end, word)]."""
    out = []
    for i in range(0, len(words), n):
        g = words[i:i + n]
        out.append((g[0][0], g[-1][1], " ".join(x[2] for x in g)))
    return out


def main(work: Path, out: Path):
    stt = [x for x in json.loads((work / "stt.json").read_text())["words"] if x["type"] == "word"]
    def real(a, b, at):
        return [(x["start"] - a + at, x["end"] - a + at, x["text"]) for x in stt if a - 0.05 <= x["start"] < b]
    run = lambda a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
    fmt = "aresample=44100,aformat=sample_fmts=s16:channel_layouts=mono"
    run(["-ss", "60.4", "-to", "66.5", "-i", str(work / "clean.wav"), "-af", f"loudnorm=I=-17:TP=-1.5,{fmt},apad=pad_dur=0.3", str(work / "r_drive.wav")])
    run(["-i", str(ROOT / "data/podcast/theme-thump.mp3"), "-t", "3.2", "-af", f"volume=-5dB,afade=t=in:d=0.2,afade=t=out:st=1.7:d=1.5,{fmt}", str(work / "r_sting.wav")])
    run(["-ss", "8.7", "-i", str(ROOT / "data/podcast/theme-thump.mp3"), "-t", "6", "-af", f"volume=-5dB,afade=t=in:d=0.3,afade=t=out:st=3.5:d=2.5,{fmt}", str(work / "r_out.wav")])
    seq = [("matthew", work / "p00.wav"), (None, work / "r_sting.wav"), ("brett", work / "p02.wav"), ("matthew", work / "r_drive.wav"), ("end", work / "r_out.wav")]
    (work / "r_list.txt").write_text("".join(f"file '{p.resolve()}'\n" for _, p in seq))
    run(["-f", "concat", "-safe", "0", "-i", str(work / "r_list.txt"), "-c:a", "pcm_s16le", str(work / "r_audio.wav")])
    spans, caps, t = [], [], 0.0
    for who, p in seq:
        d = dur(p)
        spans.append((t, t + d, who))
        if p.name == "p00.wav":
            caps += chunks(real(449.1, 458.2, t))
        elif p.name == "r_drive.wav":
            caps += chunks(real(60.4, 66.5, t))
        elif who == "brett":
            ws, n, at = BRETT.split(), sum(len(w) + 1 for w in BRETT.split()), t
            timed = []
            for w in ws:
                step = (d - 0.4) * (len(w) + 1) / n
                timed.append((at, at + step, w)); at += step
            caps += chunks(timed)
        t += d
    total = t

    bg = ImageOps.fit(Image.open(ART / "art/tops/set.webp").convert("RGB"), (W, H)).filter(ImageFilter.GaussianBlur(26))
    base = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.78)
    d0 = ImageDraw.Draw(base)
    d0.text((W / 2, 150), "A LOCK CALL BONUS  ·  EPISODE ONE", font=_font("BarlowCondensed-SemiBold.ttf", 46), fill=GOLD, anchor="ma")
    d0.text((W / 2, 210), "Up Closer", font=_font("Newsreader-SemiBold.ttf", 170), fill=CREAM, anchor="ma")
    d0.text((W / 2, 420), "WITH BRETT BUSBERGER", font=_font("BarlowCondensed-SemiBold.ttf", 64), fill=GOLD, anchor="ma")
    d0.text((W / 2, H - 250), PAGE.upper(), font=_font("BarlowCondensed-SemiBold.ttf", 44), fill=GOLD, anchor="ma")
    d0.text((W / 2, H - 190), "Brett is a fictional AI persona. The guest is real.", font=_font("Barlow-Regular.ttf", 28), fill=MUTED, anchor="ma")
    pw, ph, py = 440, 520, 560
    me = ImageOps.grayscale(ImageOps.fit(Image.open(ART / "staff/matthew-hagan.jpg").convert("RGB"), (pw, ph), centering=(0.35, 0.3))).convert("RGB")
    br = ImageOps.fit(Image.open(ART / "art/tops/brett.webp").convert("RGB"), (pw, ph), centering=(0.5, 0.35))
    slots = {"matthew": (70, me, "MATTHEW HAGAN", "Real person."), "brett": (W - 70 - pw, br, "BRETT BUSBERGER", "AI character.")}
    name_f, sub_f, cap_f = _font("BarlowCondensed-SemiBold.ttf", 50), _font("Barlow-Regular.ttf", 30), _font("Newsreader-SemiBold.ttf", 62)

    def frame(who, cap):
        im = base.copy(); d = ImageDraw.Draw(im)
        for key, (x, pic, name, sub) in slots.items():
            on = who in (key, None, "end")
            d.rectangle((x - 10, py - 10, x + pw + 9, py + ph + 9), fill=GOLD if on else (90, 74, 44))
            im.paste(pic if on else ImageEnhance.Brightness(pic).enhance(0.45), (x, py))
            d.text((x + pw / 2, py + ph + 30), name, font=name_f, fill=CREAM if on else MUTED, anchor="ma")
            d.text((x + pw / 2, py + ph + 90), sub, font=sub_f, fill=MUTED, anchor="ma")
        if who == "end":
            for i, ln in enumerate(["The full conversation", "is out now."]):
                d.text((W / 2, 1300 + i * 76), ln, font=cap_f, fill=CREAM, anchor="ma")
        elif cap:
            for i, ln in enumerate(balanced(cap, 26)[:3]):
                d.text((W / 2, 1300 + i * 76), ln, font=cap_f, fill=CREAM, anchor="ma")
        return im

    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-framerate", str(FPS), "-i", "-",
                           "-i", str(work / "r_audio.wav"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    last, raw = None, None
    for f in range(int(total * FPS)):
        t = f / FPS
        who = next((w for a, b, w in spans if a <= t < b), "end")
        cap = next((c for a, b, c in caps if a - 0.05 <= t < b + 0.25), "")
        if (who, cap) != last:
            raw, last = frame(who, cap).tobytes(), (who, cap)
        ff.stdin.write(raw)
    ff.stdin.close(); ff.wait()
    frame("end", "").save(out.with_name(out.stem + "-thumb.jpg"), quality=90)
    frame(None, "").save(out.with_name(out.stem + "-cover.jpg"), quality=90)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
