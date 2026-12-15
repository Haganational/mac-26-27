"""Aged-marquee patina (Dec 14 2026, Matthew: "Can we age and texture our marquees?"). Our own procedural art:
an all-over tile (grime mottle, hairline scratches, tiny paint chips), rust-and-grime corner blooms and rain streaks
that run down from the top bulb row. Writes RGBA webp to templates/static/art/ (or the folder given)."""
import math, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
sys.path.insert(0, __import__("os").path.dirname(__file__))
from weather_textures import fbm

GRIME = np.array([38, 27, 17]); RUST = np.array([118, 58, 24]); CHIP = np.array([233, 222, 198])

def rgba(layers, H, W):
    """layers: list of (colour, alpha array); composited 'over' in order."""
    rgb = np.zeros((H, W, 3)); a = np.zeros((H, W))
    for col, al in layers:
        al = np.clip(al, 0, 1)[..., None]
        rgb = rgb * (1 - al) * a[..., None] + col * al
        a2 = a + al[..., 0] * (1 - a)
        rgb = np.where(a2[..., None] > 0, rgb / np.maximum(a2[..., None], 1e-6), 0)
        a = a2
    return Image.fromarray(np.dstack([np.clip(rgb, 0, 255), a * 255]).astype(np.uint8), "RGBA")

def periodic(H, W, rng, base):
    """fbm that tiles: blend a field with its shifted copies."""
    n = fbm(H, W, rng, 5, base)
    wx = np.sin(np.linspace(0, math.pi, W))[None, :]; wy = np.sin(np.linspace(0, math.pi, H))[:, None]
    n2 = np.roll(n, W // 2, 1); n3 = np.roll(n, H // 2, 0); n4 = np.roll(n2, H // 2, 0)
    return (n * wx * wy + n2 * (1 - wx) * wy + n3 * wx * (1 - wy) + n4 * (1 - wx) * (1 - wy))

def scratches(H, W, rng, count, maxlen, wrap=True):
    S = 3; im = Image.new("L", (W * S, H * S)); d = ImageDraw.Draw(im)
    for _ in range(count):
        x, y = rng.uniform(0, W * S), rng.uniform(0, H * S)
        th = math.radians(rng.normal(-12, 20) if rng.random() < .7 else rng.uniform(0, 180))
        L = rng.uniform(4, maxlen) * S
        for dx in ((0, -W * S, W * S) if wrap else (0,)):
            for dy in ((0, -H * S, H * S) if wrap else (0,)):
                d.line([(x + dx, y + dy), (x + dx + math.cos(th) * L, y + dy + math.sin(th) * L)], fill=int(rng.uniform(80, 255)), width=1)
    return np.asarray(im.resize((W, H), Image.LANCZOS), float) / 255

def tile(seed=3, N=420):
    rng = np.random.default_rng(seed)
    mott = periodic(N, N, rng, 3)
    grime = np.clip((mott - .5) * 2.2, 0, 1) * .22
    spk = (rng.random((N, N)) > .992) * rng.uniform(.2, .55, (N, N))
    chips = np.clip((periodic(N, N, rng, 28) - .80) * 14, 0, 1) * .35
    sc = scratches(N, N, rng, 110, 30) * .28
    return rgba([(GRIME, grime + spk * .6), (CHIP, chips), (CHIP, sc)], N, N)

def corner(seed, N=380):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:N, 0:N] / N
    n = fbm(N, N, rng, 5, 3)
    d = np.sqrt(xx ** 2 + yy ** 2) + (n - .5) * .5
    reach = np.clip(1 - d / .9, 0, 1) ** 1.4
    blot = np.clip((fbm(N, N, rng, 6, 6) - .42) * 3, 0, 1)
    rust = reach * (.2 + .35 * blot)
    grime = np.clip(reach * 1.4 - .2, 0, 1) * .45
    chips = np.clip((fbm(N, N, rng, 4, 26) - .62) * 10, 0, 1) * np.clip(reach * 2 - .4, 0, 1) * .62
    sc = scratches(N, N, rng, 160, 22, wrap=False) * np.clip(reach * 2.2, 0, 1) * .45
    return rgba([(GRIME, grime), (RUST, rust * .75), (CHIP, chips), (CHIP, sc)], N, N)

def streaks(seed=9, W=600, H=300):
    rng = np.random.default_rng(seed)
    yy = np.arange(H)[:, None] / H
    a = np.zeros((H, W)); col = np.zeros((H, W))
    for _ in range(26):
        x = rng.uniform(0, W); w = rng.uniform(.8, 3.5); L = rng.uniform(.2, .9); s = rng.uniform(.12, .42)
        xs = np.arange(W)[None, :]
        dx = np.minimum(np.abs(xs - x), W - np.abs(xs - x))
        prof = np.exp(-(dx / w) ** 2)
        fade = np.clip(1 - yy / L, 0, 1) ** 1.3 * (0.8 + 0.2 * np.sin(yy * rng.uniform(20, 60)))
        a = np.maximum(a, prof * fade * s)
    a *= .65 + .35 * fbm(H, W, rng, 4, 4)
    return rgba([(RUST * .55 + GRIME * .45, a)], H, W)

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "templates/static/art"
    q = dict(quality=62, method=6)
    tile().save(f"{out}/patina-tile.webp", "WEBP", **q)
    c = corner(41); c.save(f"{out}/patina-tl.webp", "WEBP", **q)
    corner(53).transpose(Image.FLIP_LEFT_RIGHT).save(f"{out}/patina-tr.webp", "WEBP", **q)
    corner(67).transpose(Image.FLIP_TOP_BOTTOM).save(f"{out}/patina-bl.webp", "WEBP", **q)
    corner(79).transpose(Image.ROTATE_180).save(f"{out}/patina-br.webp", "WEBP", **q)
    streaks().save(f"{out}/patina-streaks.webp", "WEBP", **q)
