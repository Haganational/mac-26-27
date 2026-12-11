"""Frames -> one small GIF: shared 48-colour palette, no dither, per-frame durations, loops forever."""
import glob, json, os, sys
from PIL import Image
tmp, out = sys.argv[1:3]
fs = sorted(glob.glob(f"{tmp}/f-*.png"))
durs = json.load(open(f"{tmp}/d.json"))
ims = [Image.open(f).convert("RGB") for f in fs]
w, h = ims[0].size
picks = sorted({0, 4, len(ims) // 3, len(ims) // 2, len(ims) - 4})
m = Image.new("RGB", (w, h * len(picks)))
for j, k in enumerate(picks):
    m.paste(ims[k], (0, h * j))
pal = m.quantize(colors=48, method=Image.Quantize.MEDIANCUT)
q = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in ims]
q[0].save(out, save_all=True, append_images=q[1:], duration=durs, loop=0, optimize=True, disposal=1)
print(out, os.path.getsize(out) // 1024, "KB", len(q), "frames", sum(durs) / 1000, "s")
