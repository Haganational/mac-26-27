import json

from mac import weekly
from mac.config import LEAGUES


def test_every_conference_has_a_complete_issue():
    for key in LEAGUES:
        issue = weekly.latest(key)
        assert issue, key
        assert issue["lead"]["headline"] and issue["lead"]["body"]
        assert issue["notes"]
        col = issue["column"]
        assert col.get("dispatch") or (col.get("title") and col.get("body"))


def test_issues_sort_and_latest(tmp_path):
    d = tmp_path / "mac"
    d.mkdir()
    for n in (0, 1):
        (d / f"{n:03d}.json").write_text(json.dumps({"edition": n}))
    assert [f.stem for f in weekly.issues("mac", tmp_path)] == ["000", "001"]
    assert weekly.latest("mac", tmp_path)["edition"] == 1
    assert weekly.latest("asun", tmp_path) is None


def test_inline_escapes_and_bolds():
    assert weekly._inline("**A 70, B 60.** x < y") == "<b>A 70, B 60.</b> x &lt; y"


def test_chart_orders_by_rating_and_skips_unrated():
    st = [{"key": "a", "team": "A", "w": 1, "l": 2}, {"key": "b", "team": "B", "w": 3, "l": 0}, {"key": "c", "team": "C", "w": 0, "l": 0}]
    ch = weekly.chart(st, {"a": {"adj_em": -4.0}, "b": {"adj_em": 8.04}})
    assert [(r["team"], r["rec"], r["em"], r["pos"]) for r in ch["rows"]] == [("B", "3-0", 8.0, True), ("A", "1-2", -4.0, False)]
    assert ch["rows"][0]["x"] == ch["zero"]
    assert weekly.chart([], {})["rows"] == []


def test_context_uses_a_dispatch_as_the_column():
    issue = {"edition": 0, "date": "2026-11-12", "lead": {"headline": "H", "body": ["p"]},
             "column": {"dispatch": "s1"}, "notes": [{"headline": "N", "body": "b"}]}
    ctx = weekly.context(issue, {}, [{"slug": "s1", "title": "T", "author": "", "html": "<p>x</p>"}])
    assert ctx["column"]["title"] == "T" and ctx["column"]["byline"] == "Matthew Hagan"
    assert ctx["column"]["href"] == "notes/s1.html"
    assert ctx["dateline"] == "Thursday, November 12, 2026" and ctx["number"] == "000"
    look = weekly.context({**issue, "column": {"title": "Picks", "body": ["**A.** yes"]}}, {}, [])
    assert look["column"]["html"] == "<p><b>A.</b> yes</p>"


def test_rotation_covers_every_conference_once():
    keys = [k for day in weekly.ROTATION.values() for k in day]
    assert sorted(keys) == sorted(LEAGUES) and len(keys) == len(set(keys))
    from datetime import date
    assert weekly.due(date(2026, 11, 30)) == weekly.ROTATION["Mon"]


def test_check_wants_the_next_edition_and_a_full_issue(tmp_path):
    (tmp_path / "mac").mkdir()
    (tmp_path / "mac" / "000.json").write_text(json.dumps({"edition": 0}))
    good = {"edition": 1, "date": "2026-11-30",
            "lead": {"kicker": "k", "headline": "h", "deck": "d", "body": ["a", "b", "c"]},
            "column": {"label": "By the Numbers", "title": "t", "byline": "Hardwood Bricks staff", "body": ["x"]},
            "notes": [{"headline": "n", "body": "b"}] * 4}
    assert weekly.check(good, "mac", tmp_path) == []
    bad = {**good, "edition": 0, "notes": [], "column": {**good["column"], "byline": "Matthew Hagan"}}
    assert len(weekly.check(bad, "mac", tmp_path)) == 3


def test_check_skips_the_issue_own_file(tmp_path):
    (tmp_path / "mac").mkdir()
    (tmp_path / "mac" / "000.json").write_text(json.dumps({"edition": 0}))
    f = tmp_path / "mac" / "001.json"
    f.write_text(json.dumps({"edition": 1}))
    assert "edition should be 2" in weekly.check({"edition": 1}, "mac", tmp_path)
    assert not any("edition" in p for p in weekly.check({"edition": 1}, "mac", tmp_path, path=f))


def test_papers_layout_is_stable_and_photo_prefers_the_lead_school():
    a, b = weekly.paper("mac"), weekly.paper("mac")
    assert a["sidebar"] == b["sidebar"] and a["tone"] in weekly.TONES
    lay = weekly._layout("nosuch", {})
    assert lay == weekly._layout("nosuch", {}) and lay["sidebar"] in ("left", "right")

    class T:
        def __init__(self, key, short):
            self.key, self.short = key, short
    teams = [T("ohio", "Ohio"), T("toledo", "Toledo")]
    bd = {"ohio": {"file": "ohio.jpg"}, "toledo": {"file": "toledo.jpg"}}
    assert weekly.photo({"edition": 0, "lead": {"headline": "Toledo wins"}}, teams, bd)["file"] == "toledo.jpg"
    assert weekly.photo({"edition": 1, "lead": {"headline": "x"}}, teams, bd)["file"] == "toledo.jpg"
    assert weekly.photo({"edition": 1}, [T("akron", "Akron")], bd) is None


def test_extra_pages_load_by_edition(tmp_path):
    d = tmp_path / "summit" / "buried"
    d.mkdir(parents=True)
    (d / "002.json").write_text(json.dumps({"title": "T", "body": ["One *two*", "Three"]}))
    b = weekly.extra_page("buried", 2, "summit", tmp_path)
    assert (b["title"], b["byline"], b["kicker"], b["page"]) == ("T", "Matthew Hagan", "Buried Copy", "Page 2")
    assert b["paras"] == ["One <i>two</i>", "Three"]
    assert weekly.extra_page("buried", 1, "summit", tmp_path) is None
    (d / "003.json").write_text(json.dumps({"title": "P", "images": [{"file": "a.jpg", "caption": "C"}, {"caption": "no file"}]}))
    assert weekly.extra_page("buried", 3, "summit", tmp_path)["images"] == [{"src": "static/weekly/a.jpg", "caption": "C", "credit": "", "fit": ""}]
    n = tmp_path / "summit" / "nuisance"
    n.mkdir()
    (n / "002.json").write_text(json.dumps({"items": [{"headline": "H", "body": "B"}]}))
    x = weekly.extra_page("nuisance", 2, "summit", tmp_path)
    assert x["kicker"] == "Nuisance Notes" and x["page"] == "Back cover" and x["entries"] == [{"headline": "H", "html": "B"}]


def test_reprint_points_back_to_first_appearance(tmp_path):
    d = tmp_path / "summit" / "buried"
    d.mkdir(parents=True)
    (d / "002.json").write_text(json.dumps({"title": "Nextel", "body": ["x"]}))
    (d / "005.json").write_text(json.dumps({"reprint": 2}))
    (d / "006.json").write_text(json.dumps({"reprint": 9}))
    first = weekly.extra_page("buried", 2, "summit", tmp_path)
    again = weekly.extra_page("buried", 5, "summit", tmp_path)
    assert (first["first"], first["reprint"], first["href"]) == (2, False, "weekly/002-page-2.html")
    assert (again["first"], again["reprint"], again["href"], again["title"]) == (2, True, "weekly/002-page-2.html", "Nextel")
    assert weekly.extra_page("buried", 6, "summit", tmp_path) is None
    assert [x["first"] for x in weekly.archive("summit", tmp_path)] == [2]


def test_lead_art_picks_named_team_and_holds_stale_art():
    from types import SimpleNamespace as T
    from mac import weekly
    man = {"bigsouth": {"high-point": {"team_key": "high-point", "team": "High Point", "asset": "bigsouth/bigsouth-high-point.webp",
                                       "alt": "alt", "stat": "Wins at home", "value": "9", "supporting": "9-0 at home.",
                                       "snapshot": "2026-12-19T21:00:00-05:00"},
                        "radford": {"team_key": "radford", "team": "Radford", "asset": "bigsouth/bigsouth-radford.webp",
                                    "alt": "alt", "snapshot": "2026-12-19T21:00:00-05:00"}}}
    teams = [T(key="radford", short="Radford"), T(key="high-point", short="High Point")]
    issue = {"date": "2026-12-20", "lead": {"kicker": "", "headline": "High Point loses, Radford next", "deck": ""}}
    assert weekly.lead_art(issue, "bigsouth", teams, man)["team_key"] == "high-point"  # first named, not first row
    assert weekly.lead_art({**issue, "art": "radford"}, "bigsouth", teams, man)["team_key"] == "radford"
    assert weekly.lead_art({**issue, "art": ""}, "bigsouth", teams, man) is None
    assert weekly.lead_art({**issue, "date": "2026-12-18"}, "bigsouth", teams, man) is None  # art newer than the issue
    assert weekly.lead_art({**issue, "date": "2026-12-30"}, "bigsouth", teams, man) is None  # art too old


def test_every_team_has_art():
    import json
    man = json.loads((weekly_mod().ART_DIR / "manifest.json").read_text())
    assert sum(len(v) for v in man.values()) == 286
    for conf, rows in man.items():
        for key, r in rows.items():
            assert (weekly_mod().ART_DIR / r["asset"]).exists(), r["asset"]


def weekly_mod():
    from mac import weekly
    return weekly


def test_teamart_caption_fits_bluesky():
    from mac import teamart
    c = {"team": "UT Martin", "paper": "The Riverboat Gazette", "league_short": "OVC", "url": "https://hardwoodbricks.com/ovc/weekly.html",
         "row": {"headline": "A long way from home", "stat": "True road wins", "value": "3", "supporting": "x" * 400}}
    caps = teamart.captions(c)
    assert len(caps["bluesky"]) <= 300 and caps["bluesky"].endswith("ovc/weekly.html")
    assert "link in bio" in caps["instagram"]
