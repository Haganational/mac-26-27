"""Every filed Page 3 can print: known forms, sourced facts, clean copy, and no line shared between schools."""
import json
import re

from mac import page3
from mac.leagues import ALL


def test_filed_pages_can_print():
    keys = {t.key for lg in ALL.values() for t in lg.teams}
    seen = {}
    for path in sorted(page3.DIR.glob("*.json")):
        key = path.stem
        assert key in keys, f"{key}: not a team key"
        page = json.loads(path.read_text())
        assert page3.check(page, key) == [], (key, page3.check(page, key))
        for t in page3.texts(page):
            norm = re.sub(r"[^a-z ]", "", t.lower()).strip()
            if len(norm) > 30:
                assert seen.setdefault(norm, key) == key, f"{key} repeats a line from {seen[norm]}: {t}"


def test_view_wears_the_conference_paper():
    from mac import weekly
    v = page3.view("ohio", weekly.paper("mac"), {"paper": "The Athens Clarion", "name": "Ray Abernathy"})
    assert v and v["blocks"][0]["form"] == "index" and v["stock"]["p"] and v["blocks"][0]["items"][0]["host"]
    assert page3.view("no-such-school") is None
