"""Promo placard for Up Closer with Brett Busberger. python promos/up-closer/placard.py OUTDIR [EPISODE]"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from mac.lockclip import CREAM, GOLD, MUTED, PAGE, _font

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "templates/static"
INK = (18, 14, 12)
EPISODES = {
    1: dict(word="ONE", photo="staff/matthew-hagan.jpg", focus=(0.35, 0.3), gray=True, name="MATTHEW HAGAN",
            wide_sub="The boss. Real person. Really said all of it.", sq_sub="The boss. Real person.",
            quote=["\u201cMost would say delusion.", "I would say drive.\u201d"], tag="He built the newsroom. Brett asks why."),
    2: dict(word="TWO", photo="staff/darin-paintrags.jpg", focus=(0.5, 0.3), gray=False, name="DARIN PAINTRAGS",
            wide_sub="Metro editor. Real person. Really said all of it.", sq_sub="Metro editor. Real person.",
            quote=["\u201cClaude is a", "dream machine.\u201d"], tag="Stories, numbers and wonder."),
    3: dict(word="THREE", photo="../../anchors/western-michigan.webp", focus=(0.5, 0.3), gray=False, name="PATTY GALLAGHER",
            wide_sub="Western Michigan anchor. AI character.", sq_sub="Western Michigan. AI character.",
            quote=["\u201cThe median, honey.", "Always the median.\u201d"], tag="Range fourteen, 1976 and the closing line.",
            fine="Brett and Patty are fictional AI personas."),
}


def portrait(path, size, focus, gray=False):
    im = Image.open(path).convert("RGB")
    im = ImageOps.fit(im, size, Image.LANCZOS, centering=focus)
    if gray:
        im = ImageOps.grayscale(im).convert("RGB")
    return im


def framed(base, im, xy, label, sub, d):
    x, y = xy
    w, h = im.size
    d.rectangle((x - 8, y - 8, x + w + 7, y + h + 7), fill=GOLD)
    base.paste(im, (x, y))
    f1, f2 = _font("SofiaSansExtraCondensed-SemiBold.ttf", 46), _font("SofiaSans-Regular.ttf", 28)
    d.text((x + w / 2, y + h + 26), label, font=f1, fill=CREAM, anchor="ma")
    d.text((x + w / 2, y + h + 80), sub, font=f2, fill=MUTED, anchor="ma")


def build(W, H, n=1):
    e = EPISODES[n]
    bg = ImageOps.fit(Image.open(ART / "art/tops/set.webp").convert("RGB"), (W, H)).filter(ImageFilter.GaussianBlur(26))
    base = Image.blend(bg, Image.new("RGB", (W, H), INK), 0.78)
    d = ImageDraw.Draw(base)
    wide = W > H
    pw, ph = (430, 540) if wide else (400, 400)
    me = portrait(ART / e["photo"], (pw, ph), e["focus"], gray=e["gray"])
    brett = portrait(ART / "art/tops/brett.webp", (pw, ph), (0.5, 0.35))
    if wide:
        py = 300
        framed(base, me, (120, py), e["name"], e["wide_sub"], d)
        framed(base, brett, (W - 120 - pw, py), "BRETT BUSBERGER", "AI character. Very hydrated.", d)
        cx, ty = W / 2, 96
    else:
        py = 410
        framed(base, me, (90, py), e["name"], e["sq_sub"], d)
        framed(base, brett, (W - 90 - pw, py), "BRETT BUSBERGER", "AI character.", d)
        cx, ty = W / 2, 60
    d.text((cx, ty), f"A LOCK CALL BONUS  ·  EPISODE {e['word']}", font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 44), fill=GOLD, anchor="ma")
    d.text((cx, ty + 56), "Up Closer", font=_font("ZillaSlab-SemiBold.ttf", 150 if wide else 150), fill=CREAM, anchor="ma")
    if wide:
        d.text((cx, 300), "WITH", font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 40), fill=GOLD, anchor="ma")
        d.text((cx, 346), "Brett", font=_font("ZillaSlab-SemiBold.ttf", 110), fill=CREAM, anchor="ma")
        d.text((cx, 462), "Busberger", font=_font("ZillaSlab-SemiBold.ttf", 110), fill=CREAM, anchor="ma")
        d.line((cx - 150, 620, cx + 150, 620), fill=GOLD, width=4)
        q = _font("ZillaSlab-SemiBold.ttf", 46)
        for i, ln in enumerate(e["quote"]):
            d.text((cx, 650 + i * 58), ln, font=q, fill=CREAM, anchor="ma")
        d.text((cx, 800), e["tag"], font=_font("SofiaSans-Regular.ttf", 32), fill=MUTED, anchor="ma")
        d.text((cx, H - 96), PAGE.upper(), font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 44), fill=GOLD, anchor="ma")
    else:
        d.text((cx, ty + 236), "WITH BRETT BUSBERGER", font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 60), fill=GOLD, anchor="ma")
        d.text((cx, H - 100), PAGE.upper(), font=_font("SofiaSansExtraCondensed-SemiBold.ttf", 40), fill=GOLD, anchor="ma")
        d.text((cx, H - 48), e.get("fine", "Brett is a fictional AI persona. The guest is real."), font=_font("SofiaSans-Regular.ttf", 24), fill=MUTED, anchor="ma")
    if wide:
        d.text((cx, H - 44), e.get("fine", "Brett is a fictional AI persona. The guest is real."), font=_font("SofiaSans-Regular.ttf", 24), fill=MUTED, anchor="ma")
    return base


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    build(1920, 1080, n).save(out / f"up-closer-ep{n}-placard-16x9.jpg", quality=92)
    build(1080, 1080, n).save(out / f"up-closer-ep{n}-placard-1x1.jpg", quality=92)
