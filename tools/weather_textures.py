"""Hardwood Bricks weathering textures: frost/efflorescence bloom, scratches and crackle from a corner,
and a ragged frost fringe. Our own procedural art (numpy + Pillow)."""
import numpy as np, sys, math
from PIL import Image, ImageDraw, ImageFilter
out = sys.argv[1] if len(sys.argv) > 1 else "."

def fbm(h, w, rng, octaves=5, base=6):
    acc = np.zeros((h, w)); amp = 1; tot = 0
    for o in range(octaves):
        n = base * 2 ** o
        g = rng.random((n + 1, int(n * w / h) + 2))
        im = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
        acc += amp * np.asarray(im, float) / 255; tot += amp; amp *= .5
    return acc / tot

def corner(seed, W=760, H=520):
    rng = np.random.default_rng(seed)
    S = 2; w, h = W * S, H * S
    yy, xx = np.mgrid[0:H, 0:W]
    n = fbm(H, W, rng, 5, 4)
    # ragged reach: distance from the top-left corner, warped by noise
    d = np.sqrt((xx / W) ** 2 * 1.0 + (yy / H) ** 2 * 1.15) + (n - .5) * .55
    reach = np.clip(1 - d / 1.0, 0, 1) ** 1.25
    core = np.clip(1 - d / .42, 0, 1) ** 1.2
    a = np.zeros((H, W))
    # 1. chalky efflorescence / rime: soft blotches + fine grain
    blot = np.clip((fbm(H, W, rng, 6, 5) - .47) * 4.5, 0, 1)
    grain = rng.random((H, W))
    a += reach * (blot * .45 + (grain > .88) * .30 * (reach > .1)) + core * (.35 + .4 * blot)
    # 2. crackle: Voronoi edges (craquelure), only in the heavier part of the bloom
    pts = rng.random((420, 2)) * [W, H]
    from scipy.spatial import cKDTree
    t = cKDTree(pts); dd, _ = t.query(np.c_[xx.ravel(), yy.ravel()], k=2)
    edge = (dd[:, 1] - dd[:, 0]).reshape(H, W)
    crack = np.clip(1 - edge / 1.2, 0, 1) * (fbm(H, W, rng, 4, 6) > .42)
    a += crack * np.clip(reach * 1.8 - .1, 0, 1) * .8
    # 3. scratches: hairlines, mostly one diagonal family plus strays, drawn at 2x
    sc = Image.new("L", (w, h), 0); dr = ImageDraw.Draw(sc)
    for i in range(700):
        r = rng.random() ** 2.4 * 1.0
        ang = rng.uniform(0, math.pi / 2)
        x0 = r * W * math.cos(ang) * 1.05 * S; y0 = r * H * math.sin(ang) * 1.1 * S
        fam = rng.random()
        th = math.radians(rng.normal(-28, 9) if fam < .6 else rng.normal(52, 12) if fam < .85 else rng.uniform(0, 180))
        L = rng.uniform(4, 55) * (1.15 - r) * S
        pts_ = [(x0, y0)]
        for k in range(4):
            th += rng.normal(0, .06)
            pts_.append((pts_[-1][0] + math.cos(th) * L / 4, pts_[-1][1] + math.sin(th) * L / 4))
        dr.line(pts_, fill=int(rng.uniform(60, 200) * (1.1 - r)), width=1 if rng.random() < .85 else 2)
    sc = np.asarray(sc.filter(ImageFilter.GaussianBlur(.6)).resize((W, H), Image.LANCZOS), float) / 255
    a += sc * np.clip(reach * 2, 0, 1) * .9
    a = np.clip(a, 0, 1) * .85
    # colour: icy cream with a cold blue cast where it is thickest
    t_ = np.clip(a * 1.3, 0, 1)[..., None]
    rgb = (1 - t_) * np.array([238, 230, 214]) + t_ * np.array([236, 243, 247])
    img = np.dstack([rgb, a * 255]).astype(np.uint8)
    return Image.fromarray(img, "RGBA")

def fringe(seed, W=1400, H=34):
    rng = np.random.default_rng(seed)
    x = np.arange(W)
    big = fbm(4, W, rng, 6, 2)[1]
    depth = 2 + big ** 2 * 18 + (rng.random(W) ** 9) * 14  # jagged hanging rime
    depth = np.convolve(depth, np.ones(3) / 3, "same")
    yy = np.arange(H)[:, None]
    body = np.clip((depth[None, :] - yy) / 2.0, 0, 1)
    fall = np.clip(1 - yy / (depth[None, :] + 1), 0, 1) ** .7
    a = body * (.35 + .55 * fall)
    a *= .75 + .25 * rng.random((H, W))
    # crystals just below the edge
    sp = (rng.random((H, W)) > .985) * np.clip(1 - (yy - depth[None, :]) / 8, 0, 1) * (yy > depth[None, :])
    a = np.clip(a + sp * .6, 0, 1)
    tt = np.clip(fall, 0, 1)[..., None]
    rgb = (1 - tt) * np.array([214, 226, 232]) + tt * np.array([246, 249, 250])
    return Image.fromarray(np.dstack([rgb, a * 245]).astype(np.uint8), "RGBA")

if __name__ == "__main__":
  tl = corner(11); tr = corner(23).transpose(Image.FLIP_LEFT_RIGHT); br = corner(37).transpose(Image.ROTATE_180)
  for name, im in (("wx-tl", tl), ("wx-tr", tr), ("wx-br", br), ("wx-fringe", fringe(5))):
      im.save(f"{out}/{name}.webp", "WEBP", quality=72, method=6)
