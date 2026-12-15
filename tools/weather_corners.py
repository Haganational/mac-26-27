import numpy as np, math
from PIL import Image, ImageDraw, ImageFilter
from weather_textures import fbm

def ridged(H, W, rng, base):
    n = fbm(H, W, rng, 5, base)
    return np.clip(1 - np.abs(n - .5) / .02, 0, 1)  # thin meandering lines where noise crosses .5

def corner(seed, W=640, H=440):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W]
    n = fbm(H, W, rng, 5, 3)
    d = np.sqrt((xx / W) ** 2 + (yy / H) ** 2 * 1.1) + (n - .5) * .6
    reach = np.clip(1 - d / 1.0, 0, 1) ** 1.5
    a = np.zeros((H, W))
    # rime: clustered fine crystals, thicker toward the corner
    blot = np.clip((fbm(H, W, rng, 6, 5) - .45) * 3.5, 0, 1)
    grain = rng.random((H, W))
    a += (grain > 1 - .16 * reach ** 2.5 * (0.3 + blot)) * rng.uniform(.15, .55, (H, W))
    a += reach ** 2.2 * blot * .32  # a breath of chalk, not a smear
    # crackle: two scales of meandering hairline cracks, only in the bloom
    cr = np.maximum(ridged(H, W, rng, 3) * .9, ridged(H, W, rng, 7) * .55)
    a += cr * np.clip(reach * 1.9 - .2, 0, 1) * .55
    # scratches: lots of tiny hairlines, drawn at 3x and shrunk
    S = 3; sc = Image.new("L", (W * S, H * S), 0); dr = ImageDraw.Draw(sc)
    for i in range(2600):
        r = rng.random() ** 2.0
        ang = rng.uniform(-.05, math.pi / 2 + .05)
        x0 = r * W * math.cos(ang) * 1.1 * S; y0 = r * H * math.sin(ang) * 1.1 * S
        th = math.radians(rng.normal(-32, 14) if rng.random() < .55 else rng.uniform(0, 180))
        L = rng.uniform(3, 26) * (1.2 - r) * S
        x1 = x0 + math.cos(th) * L; y1 = y0 + math.sin(th) * L
        dr.line([(x0, y0), (x1, y1)], fill=int(rng.uniform(90, 255) * (1.05 - r)), width=1)
    sc = np.asarray(sc.resize((W, H), Image.LANCZOS), float) / 255
    a += sc * 1.6 * np.clip(reach * 2.2, 0, 1)
    a = np.clip(a * np.clip(reach * 3, 0, 1), 0, 1) * .9
    t_ = np.clip(a * 1.4, 0, 1)[..., None]
    rgb = (1 - t_) * np.array([236, 228, 214]) + t_ * np.array([238, 245, 250])
    return Image.fromarray(np.dstack([rgb, a * 255]).astype(np.uint8), "RGBA")

if __name__ == "__main__":
    import sys; out = sys.argv[1]
    corner(11).save(f"{out}/wx-tl.webp", "WEBP", quality=60, method=6)
    corner(23).transpose(Image.FLIP_LEFT_RIGHT).save(f"{out}/wx-tr.webp", "WEBP", quality=60, method=6)
    corner(37).transpose(Image.ROTATE_180).save(f"{out}/wx-br.webp", "WEBP", quality=60, method=6)
