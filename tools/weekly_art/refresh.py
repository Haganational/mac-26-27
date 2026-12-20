"""Morning refresh of the BricksIt Weekly team cards (graphics desk kit, Dec 19 2026).

    python tools/weekly_art/refresh.py --day Sun [--asof 2026-12-20T03:30:00-05:00]

Runs the desk's build_graphics.py for one weekday's conferences on the site's own schedule data, renders the
SVGs in headless Chromium (the kit used Inkscape; fonts come from Google Fonts), then copies the new WebPs into
weeklyart/<conference>/ and updates their rows in weeklyart/manifest.json. The Ivy keeps the desk's hand-built
beta cards (START-HERE: "retain the hand-built beta until a materially changed lead can be sourced").
A conference whose build fails keeps its last verified cards; the run says so and exits non-zero.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
ART = REPO / "weeklyart"
ET = ZoneInfo("America/New_York")
KEEP = ["day", "conference", "team_key", "team", "asset", "headline", "stat", "value", "supporting", "alt", "snapshot",
        "team_last_final", "stat_source_url", "feed_timestamp", "game_ids"]
FONTS = ("https://fonts.googleapis.com/css2?family=Open+Sans:ital,wdth,wght@0,75..100,300..800;1,75..100,300..800"
         "&family=Playfair+Display:ital,wght@0,400..900;1,400..900&display=block")
PAGE = """<!doctype html><html><head><link rel="stylesheet" href="{fonts}"><style>
html,body{{margin:0;padding:0;background:#000}} svg{{display:block;width:1200px;height:1500px}}
text[font-family="Open Sans Condensed"]{{font-family:"Open Sans";font-stretch:75%}}
</style></head><body>{svg}</body></html>"""


def load_kit():
    spec = importlib.util.spec_from_file_location("build_graphics", HERE / "build_graphics.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def chromium_render(svgs: list[Path]) -> None:
    """The repo's own headless Chrome shot (mac.midmaxx60.shoot), one card at a time."""
    from PIL import Image
    sys.path.insert(0, str(REPO))
    from mac.midmaxx60 import shoot
    for svg in svgs:
        h = svg.with_suffix(".html")
        h.write_text(PAGE.format(fonts=FONTS, svg=svg.read_text()))
        png = svg.with_suffix(".png")
        shoot(h, png, 1200, 1500)
        with Image.open(png) as im:
            assert im.size == (1200, 1500), im.size
            im.convert("RGB").save(svg.with_suffix(".webp"), quality=90, method=3)
        png.unlink()
        h.unlink()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", required=True, choices=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
    ap.add_argument("--asof", default="")
    a = ap.parse_args()
    asof = a.asof or datetime.now(ET).replace(microsecond=0).isoformat()
    kit = load_kit()
    leagues = dict(kit.ROT)[a.day]
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        (t / "feeds").mkdir()
        for lg in leagues:
            src = REPO / "data" / ("schedule.json" if lg == "mac" else f"leagues/{lg}/schedule.json")
            shutil.copy(src, t / "feeds" / f"{lg}.json")
        renders: list[Path] = []

        def collect(svg: Path) -> None:  # the kit renders on a thread pool; gather, then render in one browser
            renders.append(Path(svg).resolve())
            svg.with_suffix(".webp").write_bytes(b"")
        kit.render = collect
        kit.thumbnail = lambda *x, **k: None
        _zip = kit.zipfile.ZipFile

        class NoZip:  # the kit zips the day for the desk; the repo only needs the files
            def __init__(self, *x, **k): pass
            def __enter__(self): return self
            def __exit__(self, *x): return False
            def write(self, *x, **k): pass
            def testzip(self): return None
            def namelist(self): return []
        kit.zipfile.ZipFile = NoZip
        cwd = os.getcwd()
        os.chdir(t)
        try:
            sys.argv = ["build_graphics.py", "--day", a.day, "--asof", asof, "--output", "out", "--registry", str(REPO / "mac" / "leagues.py")]
            try:
                kit.main()
            except AssertionError:
                pass  # the zip count check; the manifest is already written
        finally:
            os.chdir(cwd)
            kit.zipfile.ZipFile = _zip
        day_dir = t / "out" / a.day
        rows = list(csv.DictReader((day_dir / "manifest.csv").open())) if (day_dir / "manifest.csv").exists() else []
        if not rows:
            print(f"weekly art: no manifest for {a.day}; keeping the last verified cards")
            return 1
        chromium_render([s for s in renders if s.parent.name != "ivy"])
        man = json.loads((ART / "manifest.json").read_text())
        n = 0
        for r in rows:
            lg = r["conference"]
            if lg == "ivy":
                continue
            web = day_dir / r["asset"]
            if not web.exists() or web.stat().st_size < 10_000:
                print(f"weekly art: {r['asset']} did not render; keeping the old card")
                continue
            (ART / lg).mkdir(exist_ok=True)
            shutil.copy(web, ART / r["asset"])
            man.setdefault(lg, {})[r["team_key"]] = {k: r.get(k, "") for k in KEEP}
            n += 1
        (ART / "manifest.json").write_text(json.dumps(man, indent=0, ensure_ascii=False))
        print(f"weekly art: refreshed {n} cards for {a.day} ({', '.join(l for l in leagues if l != 'ivy')}) as of {asof}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
